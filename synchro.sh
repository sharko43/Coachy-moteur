#!/bin/bash
# Synchro : recupere les donnees Garmin puis recalcule tout (scripts 1 a 7, dans l'ordre).
# Les JSON de la page sont ecrits dans base/<collection>/<doc>.json.
set -e
cd "$(dirname "$0")"
mkdir -p calcul base/donnees base/athlete base/meta   # depot neuf : dossiers de sortie
for s in 1_recuperer_garmin 2_sorties 3_jours 4_puissance 5_saison 6_profil 7_fonctionnement; do
    echo "== $s"
    python3 "$s.py"
done
