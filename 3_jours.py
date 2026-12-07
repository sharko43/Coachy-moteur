"""3. Jours : sante de chaque nuit + charge (TSS, forme CTL, fatigue ATL, fraicheur TSB).

Entree : donnees_brutes/<dernier dossier>/{sommeil,vfc,resume_jours,body_battery}.json
         calcul/sorties_toutes.json (script 2)
Sortie : base/donnees/jours.json (365 derniers jours)
         base/donnees/charge.json (TSS, CTL, ATL, TSB de tout l'historique, pour les longues periodes)

Charge (TSS du script 2), modele classique ; la natation compte dans la fatigue (ATL) mais pas dans la forme
(CTL) : peu de transfert vers le velo (Millet et al. 2002) :
  CTL(j) = CTL(j-1) + (TSS(j) - CTL(j-1)) / 42     forme, valeur du soir (velo + course a pied)
  ATL(j) = ATL(j-1) + (TSS(j) - ATL(j-1)) / 7      fatigue, valeur du soir (tous les sports qui ont un TSS)
  TSB(j) = CTL(j-1) - ATL(j-1)                     fraicheur du matin
Calcule depuis la donnee la plus ancienne pour que la CTL soit stabilisee.

Alertes du matin (une par critere) :
  vfc     : moyenne VFC des 7 dernieres nuits sous le bas de sa zone normale (comme le statut Garmin ;
            la moyenne 7 j est plus fiable qu'une nuit isolee : Plews, guide AIS)
  fc      : FC repos >= moyenne des 28 jours precedents + 4 bpm
  sommeil : 3 nuits de suite < 6 h 30, ou moyenne des 7 dernieres nuits < 6 h 30 (une nuit courte isolee
            ne change pas la performance du lendemain : Fullagar et al. 2015)
  La TSB n'est pas une alerte : descriptive, elle ne predit pas la fatigue a elle seule.
  statut = vert (0 alerte), orange (1), rouge (2 et plus)
"""
import datetime as dt
import json
import statistics as st
from pathlib import Path

ICI = Path(__file__).resolve().parent
BRUT = sorted((ICI / "donnees_brutes").iterdir())[-1]
FIN = dt.date.fromisoformat(BRUT.name)


def charger(nom):
    return json.loads((BRUT / f"{nom}.json").read_text())


# 1. Sante, indexee par date
sommeil = {s["calendarDate"]: s for tranche in charger("sommeil") if tranche for s in tranche}
vfc = {v["calendarDate"]: v for tranche in charger("vfc") if tranche for v in tranche.get("hrvSummaries") or []}
resume = {r["calendarDate"]: r for tranche in charger("resume_jours") if tranche for r in tranche.get("data") or []}
# heure "HH:MM" d'un horodatage Garmin "Local" (millisecondes de l'heure locale)
def hh(ms):
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime("%H:%M") if ms else None


# Body Battery : derniere valeur mesuree de chaque jour et son heure (heure locale de l'ordinateur)
bb_derniere = {}
for tranche in charger("body_battery"):
    for x in tranche or []:
        points = [p for p in (x.get("bodyBatteryValuesArray") or []) if p[1] is not None]
        if points:
            bb_derniere[x["date"]] = (points[-1][1], dt.datetime.fromtimestamp(points[-1][0] / 1000).strftime("%H:%M"))

# 2. TSS par jour (tous les sports qui ont un TSS : velo, course a pied, natation)
tss, tss_forme = {}, {}
for s in json.loads((ICI / "calcul/sorties_toutes.json").read_text()):
    if s["tss"]:
        tss[s["date"]] = tss.get(s["date"], 0) + s["tss"]
        if s["sport"] != "natation":
            tss_forme[s["date"]] = tss_forme.get(s["date"], 0) + s["tss"]

# 3. Boucle sur les jours
jours = []
ctl = atl = 0.0
# debut : la donnee la plus ancienne, sortie velo ou sante (sommeil, VFC, resume du jour) ; 365 jours gardes au plus
dates = [k for k in (*tss, *sommeil, *vfc, *resume) if k]
d = dt.date.fromisoformat(min(dates)) if dates else FIN - dt.timedelta(days=364)
while d <= FIN:
    k = d.isoformat()
    tsb = ctl - atl
    t = tss.get(k, 0)
    ctl += (tss_forme.get(k, 0) - ctl) / 42
    atl += (t - atl) / 7

    s, v, r = sommeil.get(k, {}), vfc.get(k, {}), resume.get(k, {})
    duree = (s.get("sleepTimeSeconds") or 0) / 60
    base = v.get("baseline") or {}
    fc_repos = (r.get("heartRate") or {}).get("restingValue")
    bb = r.get("bodyBattery") or {}
    nuit = [e.get("bodyBatteryImpact") for e in bb.get("activityEvents") or [] if e.get("eventType") == "SLEEP"]
    jours.append({
        "date": k,
        "tss": t,
        "ctl": round(ctl, 1),
        "atl": round(atl, 1),
        "tsb": round(tsb, 1),
        "sommeil_min": round(duree) if duree else None,
        "sommeil_score": ((s.get("sleepScores") or {}).get("overall") or {}).get("value") if duree else None,
        "profond_min": round(s["deepSleepSeconds"] / 60) if duree and s.get("deepSleepSeconds") is not None else None,
        "paradoxal_min": round(s["remSleepSeconds"] / 60) if duree and s.get("remSleepSeconds") is not None else None,
        "besoin_min": (s.get("sleepNeed") or {}).get("actual") if duree else None,
        "coucher": hh(s.get("sleepStartTimestampLocal")) if duree else None,
        "reveil": hh(s.get("sleepEndTimestampLocal")) if duree else None,
        "vfc": v.get("lastNightAvg"),
        "vfc_7j": v.get("weeklyAvg"),
        "vfc_bas": base.get("balancedLow"),
        "vfc_haut": base.get("balancedUpper"),
        "vfc_statut": v.get("status"),
        "fc_repos": fc_repos if fc_repos and 35 <= fc_repos <= 80 else None,
        "bb_max": bb.get("maxValue"),
        "bb_min": bb.get("minValue"),
        "bb_derniere": bb_derniere.get(k, (None, None))[0],
        "bb_heure": bb_derniere.get(k, (None, None))[1],
        "bb_nuit": sum(x for x in nuit if x) if any(nuit) else None,
        "stress": (r.get("stress") or {}).get("avgLevel"),
    })
    d += dt.timedelta(days=1)

# 4. Alertes et statut du matin
for i, j in enumerate(jours):
    avant = [x["fc_repos"] for x in jours[max(0, i - 28):i] if x["fc_repos"]]
    j["fc_repos_28j"] = round(st.mean(avant), 1) if len(avant) >= 7 else None
    alertes = []
    if j["vfc_7j"] and j["vfc_bas"] and j["vfc_7j"] < j["vfc_bas"]:
        alertes.append("vfc")
    if j["fc_repos"] and j["fc_repos_28j"] and j["fc_repos"] >= j["fc_repos_28j"] + 4:
        alertes.append("fc")
    nuits = [x["sommeil_min"] for x in jours[max(0, i - 6):i + 1] if x["sommeil_min"]]
    trois = [x["sommeil_min"] for x in jours[max(0, i - 2):i + 1]]
    if (len(trois) == 3 and all(x and x < 390 for x in trois)) or (len(nuits) >= 5 and st.mean(nuits) < 390):
        alertes.append("sommeil")
    j["alertes"] = alertes
    j["statut"] = ["vert", "orange"][len(alertes)] if len(alertes) < 2 else "rouge"

charge = [{"date": j["date"], "tss": j["tss"], "ctl": j["ctl"], "atl": j["atl"], "tsb": j["tsb"]} for j in jours]
(ICI / "base/donnees/charge.json").write_text(json.dumps({"jours": charge}))

jours = jours[-365:]
(ICI / "base/donnees/jours.json").write_text(json.dumps({"jours": jours}))

a = jours[-1]
pic = max((j for j in jours if j["date"][:4] == a["date"][:4]), key=lambda j: j["ctl"])
print(f"{len(jours)} jours ({jours[0]['date']} -> {a['date']})")
print(f"ce matin : CTL {a['ctl']}  ATL {a['atl']}  TSB {a['tsb']}  | VFC {a['vfc']} (zone {a['vfc_bas']}-{a['vfc_haut']})"
      f"  FC repos {a['fc_repos']} (28 j : {a['fc_repos_28j']})  sommeil {a['sommeil_min']} min  -> {a['statut']} {a['alertes']}")
print(f"pic de CTL {a['date'][:4]} : {pic['ctl']} le {pic['date']}")
print("statuts 30 j :", "".join({"vert": "V", "orange": "o", "rouge": "R"}[j["statut"]] for j in jours[-30:]))
