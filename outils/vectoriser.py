"""Calcule l'embedding de chaque article du jeu de données avec TEI.

Modèle : e5 (multilingual-e5-small, 384 dimensions, défaut) ou m3 (bge-m3, 1024 dimensions) ; voir outils/modeles.py.
Entrée : donnees/wikipedia-fr.jsonl par défaut ; sortie : le même nom suffixé de « -vecteurs » (E5)
ou « -vecteurs-m3 » (bge-m3), avec le champ « vecteur ».

Usage : docker compose run --rm outils python outils/vectoriser.py [donnees/<fichier>.jsonl] [--modele e5|m3]
"""
import json
import sys

from modeles import embeddings, fichier_vecteurs

LOT = 32


def main():
    args = sys.argv[1:]
    nom = "e5"
    if "--modele" in args:
        i = args.index("--modele")
        nom = args[i + 1]
        del args[i:i + 2]
    entree = args[0] if args else "donnees/wikipedia-fr.jsonl"
    sortie = fichier_vecteurs(entree, nom)
    with open(entree, encoding="utf-8") as f:
        docs = [json.loads(ligne) for ligne in f]
    with open(sortie, "w", encoding="utf-8") as f:
        for i in range(0, len(docs), LOT):
            lot = docs[i:i + LOT]
            vecteurs = embeddings(nom, [f"{d['titre']}. {d['texte']}" for d in lot], document=True)
            for doc, vecteur in zip(lot, vecteurs):
                f.write(json.dumps({**doc, "vecteur": vecteur}, ensure_ascii=False) + "\n")
            print(f"{min(i + LOT, len(docs))}/{len(docs)}", end="\r", flush=True)
    print(f"\n{len(docs)} vecteurs de {len(vecteurs[0])} dimensions dans {sortie}")


if __name__ == "__main__":
    main()
