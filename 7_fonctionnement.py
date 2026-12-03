"""7. Fonctionnement : comment il récupère et s'organise.

Entree : calcul/sorties_toutes.json (script 2), base/donnees/jours.json (script 3),
         donnees_brutes/<dernier dossier>/sommeil.json
Sortie : base/donnees/fonctionnement.json

1. Recuperation : VFC et FC du sommeil des 3 nuits apres une sortie, comparees a la moyenne des 7 nuits d'avant.
   (Garmin date une nuit du jour du reveil : la nuit qui suit une sortie le jour J porte la date J+1.)
   Pour la nuit J+k, on ecarte l'evenement si une autre sortie >= 80 TSS a lieu entre J+1 et J+k-1.
2. Rythme : sorties velo (>= 25 min) des 12 derniers mois par jour de la semaine, duree et heure de depart.
3. Coupures : periodes de 7 jours et plus sans velo, avec les autres sports pratiques pendant.
4. Intensite : temps par zone de puissance sur 26 semaines (sorties avec capteur).
5. Monotonie et contrainte (Foster 1998), calculees sur le TSS : 12 dernieres semaines.
   monotonie = moyenne / ecart-type du TSS quotidien de la semaine ; contrainte = TSS de la semaine x monotonie.
6. Sommeil et VFC par jour de la semaine (12 mois).
7. VFC, FC du sommeil et forme (CTL) par mois, et leur correlation.
"""
import datetime as dt
import json
import statistics as st
from pathlib import Path

ICI = Path(__file__).resolve().parent
BRUT = sorted((ICI / "donnees_brutes").iterdir())[-1]

sorties = json.loads((ICI / "calcul/sorties_toutes.json").read_text())
jours = json.loads((ICI / "base/donnees/jours.json").read_text())["jours"]
fc_nuit = {s["calendarDate"]: s.get("avgHeartRate") for t in json.loads((BRUT / "sommeil.json").read_text()) if t for s in t}
J = {j["date"]: j for j in jours}
fin = dt.date.fromisoformat(jours[-1]["date"])
un_an = (fin - dt.timedelta(days=365)).isoformat()
velo = [s for s in sorties if s["velo"]]
tss_jour = {}
for s in velo:
    tss_jour[s["date"]] = tss_jour.get(s["date"], 0) + (s["tss"] or 0)


def d(date, n):
    return (dt.date.fromisoformat(date) + dt.timedelta(days=n)).isoformat()


def moy(v):
    v = [x for x in v if x is not None]
    return round(st.mean(v), 1) if v else None


# 1. Recuperation
recup = []
for nom, bas, haut in [("< 80", 1, 80), ("80 à 150", 80, 150), ("> 150", 150, 10 ** 6)]:
    ecarts_vfc, ecarts_fc = [[], [], []], [[], [], []]
    for date, t in tss_jour.items():
        if not bas <= t < haut or date < jours[0]["date"]:
            continue
        ref_vfc = moy([J.get(d(date, -i), {}).get("vfc") for i in range(7)])
        ref_fc = moy([fc_nuit.get(d(date, -i)) for i in range(7)])
        for k in (1, 2, 3):
            if any(tss_jour.get(d(date, i), 0) >= 80 for i in range(1, k)):
                continue
            v, f = J.get(d(date, k), {}).get("vfc"), fc_nuit.get(d(date, k))
            if v and ref_vfc:
                ecarts_vfc[k - 1].append(v - ref_vfc)
            if f and ref_fc:
                ecarts_fc[k - 1].append(f - ref_fc)
    recup.append({"tss": nom, "n": [len(e) for e in ecarts_vfc],
                  "vfc": [moy(e) for e in ecarts_vfc], "fc": [moy(e) for e in ecarts_fc]})

# 2. Rythme de la semaine
an = [s for s in velo if s["date"] > un_an and s["duree_min"] >= 25]
rythme = []
for wd in range(7):
    L = [s for s in an if dt.date.fromisoformat(s["date"]).weekday() == wd]
    h = [int(s["heure"][:2]) for s in L]
    rythme.append({
        "jour": wd, "sorties": len(L),
        "duree_med": round(st.median(s["duree_min"] for s in L)) if L else None,
        "heure_med": round(st.median(h)) if h else None,
        "creneaux": [sum(1 for x in h if x < 12), sum(1 for x in h if 12 <= x < 14),
                     sum(1 for x in h if 14 <= x < 18), sum(1 for x in h if x >= 18)],
    })

# 3. Coupures de 7 jours et plus sans velo
dates = sorted({s["date"] for s in velo if s["date"] > un_an})
coupures = []
for a, b in zip(dates, dates[1:] + [fin.isoformat()]):
    n = (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days - 1
    if n >= 7:
        du, au = d(a, 1), d(b, -1)
        autres = sorted({s["sport"] for s in sorties if not s["velo"] and du <= s["date"] <= au})
        coupures.append({"du": du, "au": au, "jours": n, "autres_sports": autres})

# 4. Intensite (26 semaines, sorties avec capteur)
debut26 = (fin - dt.timedelta(weeks=26)).isoformat()
zp = [sum((s["z_p"] or [0] * 7)[i] for s in velo if s["date"] > debut26) for i in range(7)]
tot = sum(zp) or 1
intensite = {"z_p_min": zp, "bas_pct": round((zp[0] + zp[1]) / tot * 100),
             "moyen_pct": round((zp[2] + zp[3]) / tot * 100), "haut_pct": round(sum(zp[4:]) / tot * 100)}

# 5. Monotonie et contrainte (12 semaines)
monotonie = []
lundi = fin - dt.timedelta(days=fin.weekday())
for k in range(11, -1, -1):
    l = lundi - dt.timedelta(weeks=k)
    t = [tss_jour.get((l + dt.timedelta(days=i)).isoformat(), 0) for i in range(7)]
    sd = st.pstdev(t)
    m = round(st.mean(t) / sd, 2) if sd > 0 else None
    monotonie.append({"lundi": l.isoformat(), "tss": sum(t), "monotonie": m,
                      "contrainte": round(sum(t) * m) if m else None})

# 6. Sommeil et VFC par jour de la semaine (jour du reveil)
par_jour = []
for wd in range(7):
    L = [j for j in jours if dt.date.fromisoformat(j["date"]).weekday() == wd]
    par_jour.append({"jour": wd, "sommeil_min": moy([j["sommeil_min"] for j in L]), "vfc": moy([j["vfc"] for j in L])})

# 7. Par mois : VFC, FC du sommeil, CTL
mois = []
for m in sorted({j["date"][:7] for j in jours}):
    L = [j for j in jours if j["date"][:7] == m]
    mois.append({"mois": m, "vfc": moy([j["vfc"] for j in L]), "fc_nuit": moy([fc_nuit.get(j["date"]) for j in L]),
                 "ctl": moy([j["ctl"] for j in L])})
pts = [(x["ctl"], x["vfc"]) for x in mois if x["vfc"] and x["ctl"]]
corr = round(st.correlation([a for a, _ in pts], [b for _, b in pts]), 2) if len(pts) > 3 else None

sortie = {"recuperation": recup, "rythme": rythme, "coupures": coupures, "intensite": intensite,
          "monotonie": monotonie, "par_jour": par_jour, "mois": mois, "correlation_ctl_vfc": corr}
(ICI / "base/donnees/fonctionnement.json").write_text(json.dumps(sortie, ensure_ascii=False))

print("recuperation (ecart VFC ms aux nuits J+1, J+2, J+3) :")
for r in recup:
    print(f"   TSS {r['tss']:9s} n={r['n']}  VFC {r['vfc']}  FC nuit {r['fc']}")
print("rythme (lun -> dim) :", [(r["sorties"], r["duree_med"], r["heure_med"]) for r in rythme])
print("coupures :", [(c["du"], c["jours"], c["autres_sports"]) for c in coupures])
print("intensite 26 sem. : bas", intensite["bas_pct"], "% / moyen", intensite["moyen_pct"], "% / haut", intensite["haut_pct"], "%")
print("monotonie 12 sem. :", [m["monotonie"] for m in monotonie])
print("sommeil par jour (lun -> dim) :", [p["sommeil_min"] for p in par_jour])
print("correlation CTL / VFC par mois :", corr)
