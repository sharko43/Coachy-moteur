"""4. Puissance : courbe de puissance, records, puissance critique (CP, W'), FTP.

Entree : calcul/sorties_toutes.json (script 2), donnees_brutes/<dernier dossier>/poids.json
Sortie : base/donnees/puissance.json

Courbe = meilleure puissance moyenne sur chaque duree (1 s a 5 h), sorties velo avec capteur.
  saison : depuis DEBUT_SAISON (base/athlete/reglages.json : debut_saison ; sinon 365 derniers jours) ;
  six_sem : 42 derniers jours.
CP et W' : modele a 2 parametres P(t) = CP + W'/t, ajuste (moindres carres) sur les records
  saison de 2, 5, 10 et 20 min.
FTP 20 min = 0,95 x record 20 min.
"""
import datetime as dt
import json
from pathlib import Path

ICI = Path(__file__).resolve().parent
BRUT = sorted((ICI / "donnees_brutes").iterdir())[-1]
FIN = dt.date.fromisoformat(BRUT.name)
F_REGLAGES = ICI / "base/athlete/reglages.json"
REGLAGES = json.loads(F_REGLAGES.read_text()) if F_REGLAGES.exists() else {}
DEBUT_SAISON = REGLAGES.get("debut_saison") or (FIN - dt.timedelta(days=365)).isoformat()
DUREES = [1, 2, 5, 10, 20, 30, 60, 120, 300, 600, 1200, 1800, 3600, 7200, 18000]
MOIS = {"5s": 5, "1min": 60, "5min": 300, "20min": 1200, "1h": 3600}

sorties = [s for s in json.loads((ICI / "calcul/sorties_toutes.json").read_text()) if s["velo"] and s["meilleures"]]


def courbe(liste):
    """Record sur chaque duree : {w, date, id} (None si aucune sortie assez longue)."""
    res = []
    for i, d in enumerate(DUREES):
        cand = [(s["meilleures"][i], s["date"], s["id"]) for s in liste if s["meilleures"][i]]
        w, date, id_ = max(cand) if cand else (None, None, None)
        res.append({"d": d, "w": w, "date": date, "id": id_})
    return res


saison = courbe([s for s in sorties if s["date"] >= DEBUT_SAISON])
six_sem = courbe([s for s in sorties if s["date"] > (FIN - dt.timedelta(days=42)).isoformat()])

# CP et W' : regression lineaire de P sur 1/t
pts = [(1 / c["d"], c["w"]) for c in saison if c["d"] in (120, 300, 600, 1200) and c["w"]]
cp = wprime = None
if len(pts) >= 2:  # sans capteur de puissance : pas de CP
    mx = sum(x for x, _ in pts) / len(pts)
    my = sum(y for _, y in pts) / len(pts)
    wprime = sum((x - mx) * (y - my) for x, y in pts) / sum((x - mx) ** 2 for x, _ in pts)
    cp = my - wprime * mx

# Records du mois
par_mois = {}
for s in sorties:
    m = par_mois.setdefault(s["date"][:7], {"mois": s["date"][:7]})
    for nom, d in MOIS.items():
        w = s["meilleures"][DUREES.index(d)]
        if w and w > (m.get(nom) or 0):
            m[nom] = w

# FTP reglee dans Garmin : chaque changement (sorties sans FTP, ex. .fit importe de MyWhoosh : ignorees)
ftp_hist = []
for s in sorted(sorties, key=lambda s: s["date"]):
    if s["ftp"] is None:
        continue
    if not ftp_hist or s["ftp"] != ftp_hist[-1]["ftp"]:
        ftp_hist.append({"date": s["date"], "ftp": s["ftp"]})

# Poids : toutes les pesees
poids = sorted({(p["summaryDate"], p["latestWeight"]["weight"] / 1000)
                for tranche in json.loads((BRUT / "poids.json").read_text()) if tranche
                for p in tranche.get("dailyWeightSummaries") or []})

r20 = saison[DUREES.index(1200)]["w"]
sortie = {
    "durees": DUREES,
    "saison": saison,
    "six_sem": six_sem,
    "cp_w": round(cp) if cp else None,
    "wprime_kj": round(wprime / 1000, 1) if wprime else None,
    "ftp_20min": round(0.95 * r20) if r20 else None,
    "ftp_garmin": ftp_hist,
    "par_mois": sorted(par_mois.values(), key=lambda m: m["mois"]),
    "poids": [{"date": d, "kg": kg} for d, kg in poids],
}
(ICI / "base/donnees/puissance.json").write_text(json.dumps(sortie))

print("record saison :", {c["d"]: (c["w"], c["date"]) for c in saison})
print("6 semaines    :", {c["d"]: c["w"] for c in six_sem})
print(f"CP {sortie['cp_w']} W ; W' {sortie['wprime_kj']} kJ ; FTP 20 min {sortie['ftp_20min']} W ;"
      f" FTP Garmin {ftp_hist[-1] if ftp_hist else None}")
print("poids :", poids)
