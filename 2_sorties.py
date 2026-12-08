"""2. Sorties : une ligne par activite, avec les metriques du coach.

Entree : donnees_brutes/<dernier dossier>/sorties.json
Sorties: calcul/sorties_toutes.json (tout l'historique, sert aux scripts 3 a 6)
         base/donnees/sorties.json (365 derniers jours, pour la page)
         base/meta/synchro.json

TSS d'une sortie velo :
  - avec capteur de puissance : TSS = h * (NP / FTP)^2 * 100 ; FTP = FTP de travail en vigueur ce jour-la
    (FTP_TRAVAIL_DEBUT puis chaque FTP adoptee dans la page, base/athlete/ftp.json) ; avant la premiere :
    FTP de Garmin ce jour-la (au moins FTP_MIN, si la FTP de Garmin a longtemps ete trop basse) ;
  - sans puissance, avec FC   : temps passe dans chaque zone de FC de Garmin (hrTimeInZone) ; pour chaque zone,
    IF = (FC du milieu de la zone - FC_REPOS) / (FC_SEUIL - FC_REPOS) ; TSS = somme h_zone * IF^2 * 100 ;
    temps sous la zone 1 a IF 0.4. Plus juste que la FC moyenne : la charge croit plus vite que l'intensite
    (hrTSS, TrainingPeaks ; TRIMP de Banister). Sans temps par zone : IF sur la FC moyenne ;
    FC_SEUIL a ajuster sur les sorties ayant puissance ET FC (TSS total estime = mesure) ;
  - sans rien                 : IF = 0.65.
Course a pied et natation comptent aussi dans la charge (le coach reste un coach velo) :
  course a pied : TSS sur la FC, meme methode avec les zones de course de Garmin si elles existent (sans FC : IF = 0.65) ;
  natation : IF = 0.65 sur la duree (FC du poignet peu fiable dans l'eau).
Les autres sports ne comptent pas dans la charge (TSS vide).

Course probable : velo, 45 min a 5 h, et (IF >= 0.85 et FCmoy >= FC_COURSE[0]) ou (pas de puissance et
FCmoy >= FC_COURSE[1]).

Reglages propres a l'athlete : base/athlete/reglages.json (ftp_depart, ftp_min, fc_repos, fc_seuil, fc_course) ;
sans ce fichier : pas de FTP de travail (FTP de Garmin), FC de repos et de seuil des zones de FC Garmin.
"""
import datetime as dt
import json
import unicodedata
from pathlib import Path

ICI = Path(__file__).resolve().parent
BRUT = sorted((ICI / "donnees_brutes").iterdir())[-1]
F_REGLAGES = ICI / "base/athlete/reglages.json"
REGLAGES = json.loads(F_REGLAGES.read_text()) if F_REGLAGES.exists() else {}
ZONES_GARMIN = {z["sport"]: z for z in json.loads((BRUT / "zones_fc.json").read_text()) or []}
ZG = ZONES_GARMIN.get("CYCLING") or ZONES_GARMIN.get("DEFAULT") or {}


def historique_ftp():
    """FTP de travail successives [(date, W)], triees : debut + adoptions faites dans la page."""
    h = [tuple(REGLAGES["ftp_depart"])] if REGLAGES.get("ftp_depart") else []  # premiere FTP de travail
    f = ICI / "base/athlete/ftp.json"
    if f.exists():
        x = json.loads(f.read_text())
        h += [(e["date"], e["ftp"]) for e in x.get("historique") or [x] if e.get("date") and e.get("ftp")]
    return sorted(set(h))


FTP_HIST = historique_ftp()
FTP_MIN = REGLAGES.get("ftp_min", 0)
FC_REPOS = REGLAGES.get("fc_repos") or ZG.get("restingHeartRateUsed") or 50
FC_SEUIL = REGLAGES.get("fc_seuil") or ZG.get("lactateThresholdHeartRateUsed") or 170
FC_COURSE = REGLAGES.get("fc_course") or [FC_SEUIL - 11, FC_SEUIL - 6]


def if_fc(fc):
    return min(max((fc - FC_REPOS) / (FC_SEUIL - FC_REPOS), 0.3), 1.2)


def tss_fc(a, h, fc, sport):
    """TSS sur la FC : par zone si Garmin donne le temps par zone (zones de course pour la course a pied)."""
    Z = (ZONES_GARMIN.get("RUNNING") if sport == "course_a_pied" else None) or ZG
    t = [(a.get(f"hrTimeInZone_{i}") or 0) / 3600 for i in range(1, 6)]
    bas = [Z.get(f"zone{i}Floor") for i in range(1, 6)] + [Z.get("maxHeartRateUsed")]
    if sum(t) < 0.5 * h or not all(bas):
        return h * if_fc(fc) ** 2 * 100
    tss = sum(ti * if_fc((bas[i] + bas[i + 1]) / 2) ** 2 * 100 for i, ti in enumerate(t))
    return tss + max(0, h - sum(t)) * 0.4 ** 2 * 100
DUREES = [1, 2, 5, 10, 20, 30, 60, 120, 300, 600, 1200, 1800, 3600, 7200, 18000]
SPORT = {
    "road_biking": "route", "mountain_biking": "vtt", "indoor_cycling": "home_trainer",
    "virtual_ride": "home_trainer", "gravel_cycling": "gravel", "cyclocross": "cyclocross",
    "running": "course_a_pied", "street_running": "course_a_pied", "trail_running": "course_a_pied",
    "hiking": "rando", "strength_training": "muscu", "lap_swimming": "natation",
    "resort_skiing": "ski", "rowing_v2": "aviron", "cycling": "route",
}


def sport_de(type_garmin):
    """Sport d'apres le type Garmin : table exacte, sinon mots du type. Une montre (Forerunner...) enregistre
    souvent le velo en « cycling » generique ; « motorcycling » n'est pas du velo."""
    if type_garmin in SPORT:
        return SPORT[type_garmin]
    k = (type_garmin or "").lower()
    if "motor" not in k and any(m in k for m in ("cycl", "biking", "bike", "ride")):
        if "indoor" in k or "virtual" in k:
            return "home_trainer"
        if "mountain" in k or "mtb" in k:
            return "vtt"
        if "gravel" in k:
            return "gravel"
        return "route"
    for mots, sp in ((("run",), "course_a_pied"), (("swim",), "natation"), (("hik",), "rando"), (("ski",), "ski"),
                     (("row",), "aviron"), (("strength",), "muscu")):
        if any(m in k for m in mots):
            return sp
    return "autre"
VELO = {"route", "vtt", "home_trainer", "gravel", "cyclocross"}
CHARGE_AUTRES = {"course_a_pied", "natation"}  # comptent dans la charge, pas dans le coaching velo


def entier(x):
    return round(x) if x else None


toutes = []
for a in json.loads((BRUT / "sorties.json").read_text()):
    sport = sport_de(a["activityType"]["typeKey"])
    if "kine" in unicodedata.normalize("NFD", a.get("activityName") or "").encode("ascii", "ignore").decode().lower():
        sport = "muscu"  # profil d'activite « Kiné » de la montre, quel que soit son type Garmin
    velo = sport in VELO
    h = a["duration"] / 3600
    km = (a.get("distance") or 0) / 1000
    fc = a.get("averageHR") if (a.get("averageHR") or 0) > 90 else None
    np_ = a.get("normPower") if velo else None
    if_garmin = a.get("intensityFactor") if velo else None

    # Puissance (velo seulement : en course a pied, c'est une puissance de course)
    ftp = if_ = tss = None
    source = None
    ftp_tss = None
    if np_ and if_garmin:
        ftp = max(round(np_ / if_garmin), FTP_MIN)  # FTP de Garmin ce jour-la
        ftp_tss = next((w for d, w in reversed(FTP_HIST) if d <= a["startTimeLocal"][:10]), ftp)
        if_ = np_ / ftp_tss
        tss = h * if_ ** 2 * 100
        source = "puissance"
    elif (velo or sport == "course_a_pied") and fc:
        tss = tss_fc(a, h, fc, sport)
        source = "fc"
    elif velo or sport in CHARGE_AUTRES:
        tss = h * 0.65 ** 2 * 100
        source = "duree"

    p_moy = a.get("avgPower") if np_ else None
    dplus = entier(a.get("elevationGain"))
    if not dplus and km > 10:
        dplus = None  # 0 m sur 10 km et plus = altitude non enregistree
    course = velo and 45 <= h * 60 <= 300 and (
        (if_ is not None and if_ >= 0.85 and (fc or 0) >= FC_COURSE[0]) or (np_ is None and (fc or 0) >= FC_COURSE[1]))

    toutes.append({
        "id": str(a["activityId"]),
        "date": a["startTimeLocal"][:10],
        "heure": a["startTimeLocal"][11:16],
        "nom": a.get("activityName") or "",
        "sport": sport,
        "velo": velo,
        "duree_min": round(h * 60),
        "duree_tot_min": round(a["elapsedDuration"] / 60) if a.get("elapsedDuration") else None,  # pauses comprises (sudation)
        "km": round(km, 1) if km else None,
        "dplus": dplus,
        "p_moy": entier(p_moy),
        "np": entier(np_),
        "p_max": entier(a.get("maxPower")) if np_ else None,
        "ftp": ftp,
        "ftp_tss": ftp_tss,
        "if": round(if_, 2) if if_ else None,
        "tss": entier(tss),
        "tss_source": source,
        "kj": entier(p_moy * a["duration"] / 1000) if p_moy else None,
        "vi": round(np_ / p_moy, 2) if np_ and p_moy else None,
        "ef": round(np_ / fc, 2) if np_ and fc else None,
        "fc_moy": entier(fc),
        "fc_max": entier(a.get("maxHR")) if fc else None,
        "cadence": entier(a.get("averageBikingCadenceInRevPerMinute")) if velo else None,
        "te_aero": a.get("aerobicTrainingEffect"),
        "te_ana": round(a["anaerobicTrainingEffect"], 1) if a.get("anaerobicTrainingEffect") is not None else None,
        "z_p": [round((a.get(f"powerTimeInZone_{i}") or 0) / 60) for i in range(1, 8)] if np_ else None,
        "z_fc": [round((a.get(f"hrTimeInZone_{i}") or 0) / 60) for i in range(1, 6)] if fc else None,
        "meilleures": [entier(a.get(f"maxAvgPower_{d}")) for d in DUREES] if np_ else None,
        "course_probable": course,
    })

(ICI / "calcul").mkdir(exist_ok=True)
(ICI / "page").mkdir(exist_ok=True)
(ICI / "calcul/sorties_toutes.json").write_text(json.dumps(toutes, ensure_ascii=False))

limite = (dt.date.fromisoformat(BRUT.name) - dt.timedelta(days=365)).isoformat()
recentes = sorted((s for s in toutes if s["date"] > limite), key=lambda s: (s["date"], s["heure"]), reverse=True)
(ICI / "base/donnees/sorties.json").write_text(json.dumps({"durees": DUREES, "items": recentes}, ensure_ascii=False))
(ICI / "base/meta/synchro.json").write_text(json.dumps({
    "donnees_du": BRUT.name,
    "calcule_le": dt.datetime.now().isoformat(timespec="minutes"),
    "derniere_sortie": recentes[0]["date"] if recentes else None,
}))

velo = [s for s in recentes if s["velo"]]
print(f"{len(toutes)} activites ; 365 j : {len(recentes)} dont {len(velo)} a velo")
print("TSS par source (365 j) :", {k: sum(1 for s in velo if s["tss_source"] == k) for k in ("puissance", "fc", "duree")})
print("courses probables :", [f"{s['date']} {s['nom'][:22]}" for s in velo if s["course_probable"]])
