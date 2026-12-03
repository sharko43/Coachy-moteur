"""5. Saison : volumes par mois et par semaine, bilan de la saison.

Entree : calcul/sorties_toutes.json (script 2), base/donnees/jours.json (script 3)
Sortie : base/donnees/saison.json

mois     : depuis la premiere sortie (velo seulement)
semaines : toutes les semaines depuis la premiere sortie (lundi -> dimanche), avec le temps passe dans chaque zone
           de puissance (Z1 a Z7, zones Garmin) et de FC (Z1 a Z5)
bilan    : annee BILAN (base/athlete/reglages.json : bilan ; sinon l'annee en cours)
"""
import datetime as dt
import json
from pathlib import Path

ICI = Path(__file__).resolve().parent
F_REGLAGES = ICI / "base/athlete/reglages.json"
REGLAGES = json.loads(F_REGLAGES.read_text()) if F_REGLAGES.exists() else {}

sorties = [s for s in json.loads((ICI / "calcul/sorties_toutes.json").read_text()) if s["velo"]]
jours = json.loads((ICI / "base/donnees/jours.json").read_text())["jours"]
fin = dt.date.fromisoformat(jours[-1]["date"])
BILAN = REGLAGES.get("bilan") or str(fin.year)


def cumul(liste):
    return {
        "heures": round(sum(s["duree_min"] for s in liste) / 60, 1),
        "km": round(sum(s["km"] or 0 for s in liste)),
        "dplus": round(sum(s["dplus"] or 0 for s in liste)),
        "tss": round(sum(s["tss"] or 0 for s in liste)),
        "sorties": len(liste),
    }


# 1. Mois
mois = []
for m in sorted({s["date"][:7] for s in sorties}):
    mois.append({"mois": m, **cumul([s for s in sorties if s["date"][:7] == m])})

# 2. Semaines (toutes, depuis la premiere sortie)
semaines = []
lundi = fin - dt.timedelta(days=fin.weekday())
premier = dt.date.fromisoformat(min(s["date"] for s in sorties)) if sorties else lundi
nb = (lundi - (premier - dt.timedelta(days=premier.weekday()))).days // 7
for k in range(nb, -1, -1):
    l = lundi - dt.timedelta(weeks=k)
    liste = [s for s in sorties if l.isoformat() <= s["date"] <= (l + dt.timedelta(days=6)).isoformat()]
    semaines.append({
        "lundi": l.isoformat(), **cumul(liste),
        "z_p": [sum((s["z_p"] or [0] * 7)[i] for s in liste) for i in range(7)],
        "z_fc": [sum((s["z_fc"] or [0] * 5)[i] for s in liste) for i in range(5)],
    })

# 3. Bilan de l'annee
annee = [s for s in sorties if s["date"][:4] == BILAN]
pic = max((j for j in jours if j["date"][:4] == BILAN), key=lambda j: j["ctl"])
semaines_annee = {}
for s in annee:
    d = dt.date.fromisoformat(s["date"])
    cle = (d - dt.timedelta(days=d.weekday())).isoformat()
    semaines_annee[cle] = semaines_annee.get(cle, 0) + s["duree_min"] / 60
bilan = {
    "annee": BILAN,
    **cumul(annee),
    "courses_probables": sum(1 for s in annee if s["course_probable"]),
    "ctl_pic": pic["ctl"],
    "ctl_pic_date": pic["date"],
    "ctl_aujourdhui": jours[-1]["ctl"],
    "plus_longue": max(annee, key=lambda s: s["duree_min"])["id"] if annee else None,
    "plus_grosse_semaine_h": round(max(semaines_annee.values()), 1) if annee else None,
    "plus_grosse_semaine": max(semaines_annee, key=semaines_annee.get) if annee else None,
    "heures_par_semaine": round(sum(s["duree_min"] for s in annee) / 60 / (fin.timetuple().tm_yday / 7), 1),
}
(ICI / "base/donnees/saison.json").write_text(json.dumps({"mois": mois, "semaines": semaines, "bilan": bilan}))

print("bilan :", bilan)
print("8 dernieres semaines (h / TSS) :", [(w["lundi"][5:], w["heures"], w["tss"]) for w in semaines[-8:]])
