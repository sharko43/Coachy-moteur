# Coachy : moteur

Scripts de synchro de Coachy (https://coach-3qq.pages.dev). Code seulement : aucune donnée.

Chaque dépôt créé depuis https://github.com/sharko43/Coachy-modele récupère ces scripts à chaque synchro
(workflow `synchro.yml`), les lance dans l'ordre puis commite les JSON dans son propre dossier `base/`.

| Script | Rôle |
|---|---|
| `1_recuperer_garmin.py` | Garmin Connect (Personal API, secret `GARMIN_CLE_API`) → `donnees_brutes/` |
| `2_sorties.py` | une ligne par activité, TSS → `calcul/`, `base/donnees/sorties.json` |
| `3_jours.py` | santé de chaque nuit, forme (CTL), fatigue (ATL), fraîcheur (TSB) |
| `4_puissance.py` | courbe de puissance, records, CP, W' |
| `5_saison.py` | volumes par mois et par semaine, bilan de l'année |
| `6_profil.py` | FTP, poids, zones de puissance et de FC, VO2max |
| `7_fonctionnement.py` | récupération, rythme, coupures, intensité, monotonie |
| `synchro.sh` | lance 1 → 7 |

Réglages facultatifs de l'athlète : `base/athlete/reglages.json` (FTP de départ, FC de repos et de seuil, âge,
catégorie, dates de début). Sans ce fichier : valeurs de Garmin.
