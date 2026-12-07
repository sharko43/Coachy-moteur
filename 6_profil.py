"""6. Profil : FTP de travail, poids, zones de puissance et de FC, VO2max, jours habituels.

Entree : base/donnees/puissance.json (script 4), base/donnees/jours.json (script 3),
         calcul/sorties_toutes.json (script 2), donnees_brutes/<dernier dossier>/{zones_fc,vo2max}.json
Sortie : base/athlete/profil.json

Reglages propres a l'athlete : base/athlete/reglages.json (ftp_depart, fc_seuil, poids_declare, age, categorie,
discipline) ; sans ce fichier : FTP de Garmin (ou 95 % du record 20 min), seuil de FC des zones Garmin.
FTP_TRAVAIL : FTP de depart (la page la remplace par la FTP adoptee, base/athlete/ftp.json). Zones de puissance de
Coggan en % de FTP ; zones de FC = celles de Garmin pour le velo (sinon zones par defaut de Garmin).
POIDS_DECLARE : poids donne au coach ; utilise s'il est plus recent que la derniere pesee Garmin.
"""
import collections
import datetime as dt
import json
from pathlib import Path

ICI = Path(__file__).resolve().parent
BRUT = sorted((ICI / "donnees_brutes").iterdir())[-1]
F_REGLAGES = ICI / "base/athlete/reglages.json"
REGLAGES = json.loads(F_REGLAGES.read_text()) if F_REGLAGES.exists() else {}
POIDS_DECLARE = REGLAGES.get("poids_declare")
if isinstance(POIDS_DECLARE, (int, float)):  # simple nombre (ancien format du questionnaire) : sans date, compte comme le plus ancien
    POIDS_DECLARE = {"date": "0000-00-00", "kg": POIDS_DECLARE}
AGE = REGLAGES.get("age")
CATEGORIE = REGLAGES.get("categorie")
ZONES_P = [  # (zone, nom, % FTP bas, % FTP haut) ; une zone commence 1 W au-dessus de % bas
    ("Z1", "Récupération", 0, 55),
    ("Z2", "Endurance", 55, 75),
    ("Z3", "Tempo", 75, 90),
    ("SST", "Sweet spot", 88, 94),
    ("Z4", "Seuil", 90, 105),
    ("Z5", "PMA", 105, 120),
    ("Z6", "Anaérobie", 120, 150),
    ("Z7", "Sprint", 150, None),
]

puissance = json.loads((ICI / "base/donnees/puissance.json").read_text())
jours = json.loads((ICI / "base/donnees/jours.json").read_text())["jours"]
sorties = [s for s in json.loads((ICI / "calcul/sorties_toutes.json").read_text()) if s["velo"]]
fin = dt.date.fromisoformat(jours[-1]["date"])
un_an = (fin - dt.timedelta(days=365)).isoformat()

zones_garmin = {z["sport"]: z for z in json.loads((BRUT / "zones_fc.json").read_text()) or []}
zones_fc_garmin = zones_garmin.get("CYCLING") or zones_garmin.get("DEFAULT")
FC_SEUIL = REGLAGES.get("fc_seuil") or (zones_fc_garmin or {}).get("lactateThresholdHeartRateUsed")
if REGLAGES.get("ftp_depart"):
    FTP_TRAVAIL_DATE, FTP_TRAVAIL = REGLAGES["ftp_depart"]
elif puissance["ftp_garmin"]:
    FTP_TRAVAIL_DATE, FTP_TRAVAIL = puissance["ftp_garmin"][-1]["date"], puissance["ftp_garmin"][-1]["ftp"]
else:
    FTP_TRAVAIL_DATE, FTP_TRAVAIL = fin.isoformat(), puissance["ftp_20min"]

pesees = puissance["poids"][-1:] + ([POIDS_DECLARE] if POIDS_DECLARE else [])
poids = max(pesees, key=lambda p: p["date"]) if pesees else {"date": None, "kg": None}
bornes = [zones_fc_garmin[f"zone{i}Floor"] for i in range(1, 6)] + [zones_fc_garmin["maxHeartRateUsed"]] if zones_fc_garmin else None
vo2 = [(v["cycling"]["calendarDate"], v["cycling"]["vo2MaxPreciseValue"])
       for tranche in json.loads((BRUT / "vo2max.json").read_text()) if tranche for v in tranche if v.get("cycling")]
vo2 = vo2 or [(None, None)]
fc_repos = [j["fc_repos"] for j in jours[-28:] if j["fc_repos"]]
jours_velo = collections.Counter(dt.date.fromisoformat(s["date"]).weekday() for s in sorties
                                 if s["date"] > un_an and s["duree_min"] >= 25)

profil = {
    "sport": "Vélo",
    "discipline": REGLAGES.get("discipline"),
    "categorie": CATEGORIE,
    "age": AGE,
    "ftp": FTP_TRAVAIL,
    "ftp_date": FTP_TRAVAIL_DATE,
    "ftp_garmin": puissance["ftp_garmin"][-1]["ftp"] if puissance["ftp_garmin"] else None,
    "ftp_20min": puissance["ftp_20min"],
    "cp_w": puissance["cp_w"],
    "wprime_kj": puissance["wprime_kj"],
    "record_1h": puissance["saison"][puissance["durees"].index(3600)]["w"],
    "poids_kg": poids["kg"],
    "poids_date": poids["date"],
    "wkg": round(FTP_TRAVAIL / poids["kg"], 2) if FTP_TRAVAIL and poids["kg"] else None,
    "fc_max": max([s["fc_max"] or 0 for s in sorties if s["date"] > un_an] or [0]) or None,
    "fc_seuil": FC_SEUIL,
    "fc_repos": round(sum(fc_repos) / len(fc_repos)) if fc_repos else None,
    "vo2max": vo2[-1][1],
    "vo2max_date": vo2[-1][0],
    "vo2max_hist": [{"date": d, "v": v} for d, v in vo2 if d],
    "zones_puissance": [{"z": z, "nom": n, "min": round(FTP_TRAVAIL * a / 100) + 1 if a else 0,
                         "max": round(FTP_TRAVAIL * b / 100) if b else None, "pct": [a, b]}
                        for z, n, a, b in ZONES_P] if FTP_TRAVAIL else [],
    "zones_fc": [{"z": f"Z{i + 1}", "min": bornes[i], "max": bornes[i + 1] - 1} for i in range(5)] if bornes else [],
    "jours_velo": [jours_velo.get(i, 0) for i in range(7)],
}
(ICI / "base/athlete/profil.json").write_text(json.dumps(profil, ensure_ascii=False))
print({k: v for k, v in profil.items() if k not in ("zones_puissance", "zones_fc")})
print("zones P :", [(z["z"], z["min"], z["max"]) for z in profil["zones_puissance"]])
print("zones FC:", [(z["z"], z["min"], z["max"]) for z in profil["zones_fc"]])
