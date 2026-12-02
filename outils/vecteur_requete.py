"""Affiche le vecteur d'une requête, à coller dans une requête kNN.

Modèle : e5 (préfixe « query: », défaut) ou m3 (bge-m3) ; voir outils/modeles.py.
Usage : docker compose run --rm outils python outils/vecteur_requete.py "fromage à pâte molle" [--lignes] [--modele e5|m3]
Avec --lignes, un nombre par ligne : collé dans la console Dev Tools de Dashboards, le tableau
se replie alors avec la flèche de la marge (la console de Kibana ne replie pas : y passer par une variable).
"""
import json
import sys

from modeles import embeddings

args = sys.argv[1:]
lignes = "--lignes" in args
args = [a for a in args if a != "--lignes"]
nom = "e5"
if "--modele" in args:
    i = args.index("--modele")
    nom = args[i + 1]
    del args[i:i + 2]
if len(args) != 1:
    sys.exit(__doc__)
print(json.dumps([round(x, 6) for x in embeddings(nom, [args[0]])[0]], indent=2 if lignes else None))
