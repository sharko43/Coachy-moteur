"""1. Recupere tout son historique Garmin (Personal API), en JSON brut.

Sorties : toutes, depuis la premiere.
Sante   : depuis DEBUT_SANTE (base/athlete/reglages.json : debut_sante ; sinon les 365 derniers jours).
Cle     : ~/.config/coach_garmin/cle_api (lue, jamais affichee)
Sortie  : donnees_brutes/<date du jour>/<nom>.json
"""
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

HOTE = "https://personal.connectapi.garmin.com"
FICHIER_CLE = Path.home() / ".config/coach_garmin/cle_api"
PAS = 28  # jours par requete (Garmin limite a 28-31 jours selon le type)

aujourdhui = dt.date.today()
ICI = Path(__file__).resolve().parent
F_REGLAGES = ICI / "base/athlete/reglages.json"
REGLAGES = json.loads(F_REGLAGES.read_text()) if F_REGLAGES.exists() else {}
DEBUT_SANTE = dt.date.fromisoformat(REGLAGES.get("debut_sante") or (aujourdhui - dt.timedelta(days=365)).isoformat())
dossier = ICI / "donnees_brutes" / aujourdhui.isoformat()
dossier.mkdir(parents=True, exist_ok=True)


def appel(methode, chemin, autorisation):
    req = urllib.request.Request(HOTE + chemin, method=methode, headers={
        "Authorization": autorisation, "Accept": "*/*", "User-Agent": "coach-perso/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def lire(chemin):
    """GET -> JSON ; None si pas de donnees ou erreur."""
    try:
        corps = appel("GET", chemin, "Bearer " + jeton)
    except urllib.error.HTTPError as e:
        print(f"   HTTP {e.code} sur {chemin.split('?')[0]}")
        return None
    return json.loads(corps) if corps else None


def ecrire(nom, contenu):
    (dossier / f"{nom}.json").write_text(json.dumps(contenu))


# 1. Jeton d'acces (valable 24 h) ; Garmin le renvoie en texte brut
cle = (os.environ.get("GARMIN_CLE_API") or FICHIER_CLE.read_text()).strip()  # GitHub Actions : secret
try:
    jeton = appel("POST", "/personalapitoken-service/personal-api/personal-api-key/token", "ApiKey " + cle).decode().strip()
except urllib.error.HTTPError as e:
    sys.exit(f"jeton : refuse (HTTP {e.code})")
print("jeton : OK")

# 2. Toutes les sorties, par pages de 99, de la plus ancienne a la plus recente
sorties = []
while True:
    page = lire(f"/activitylist-service/activities/search/activities?start={len(sorties)}&limit=99&sortOrder=asc") or []
    sorties += page
    if len(page) < 99:
        break
ecrire("sorties", sorties)
print(f"sorties       {len(sorties)}" + (f"  ({sorties[0]['startTimeLocal'][:10]} -> {sorties[-1]['startTimeLocal'][:10]})" if sorties else ""))

# 3. Sante, par tranches de PAS jours ; on garde la liste des reponses brutes
tranches = []
d = DEBUT_SANTE
while d <= aujourdhui:
    f = min(d + dt.timedelta(days=PAS - 1), aujourdhui)
    tranches.append((d, f))
    d = f + dt.timedelta(days=1)

SANTE = {
    "vfc": "/hrv-service/hrv/daily/{d}/{f}",
    "sommeil": "/sleep-service/sleep/dailySleepSummariesByDate?startDate={d}&endDate={f}",
    "body_battery": "/wellness-service/wellness/bodyBattery/reports/daily?startDate={d}&endDate={f}",
    "resume_jours": "/usersummary-service/v2/dailysummaries?startDate={d}&endDate={f}",
    "vo2max": "/metrics-service/metrics/maxmet/daily/{d}/{f}",
    "poids": "/weight-service/weight/range/{d}/{f}",
}
for nom, modele in SANTE.items():
    ecrire(nom, [lire(modele.format(d=d, f=f)) for d, f in tranches])
    print(f"{nom:13s} {len(tranches)} tranches ({DEBUT_SANTE} -> {aujourdhui})")

# 4. Zones de FC (une seule requete)
ecrire("zones_fc", lire("/biometric-service/heartRateZones/v2"))
print("zones_fc      OK")
print("ecrit dans", dossier)
