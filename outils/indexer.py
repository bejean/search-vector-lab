"""Envoie les articles vectorisés dans un moteur : solr, elasticsearch ou opensearch.

La collection ou l'index doit exister avec son champ vectoriel « vecteur » (étape 3 du parcours).
Par défaut : entrée donnees/wikipedia-fr-vecteurs.jsonl, collection ou index « wikipedia ».

Avec --texte-rerank, chaque document reçoit aussi « rerank_texte » (« titre. texte ») : le texte soumis au
cross-encoder du parcours 2, à indexer dans les index créés par outils/creer_index.py.

Usage : docker compose run --rm outils python outils/indexer.py <solr|elasticsearch|opensearch> [entrée] [index] [--texte-rerank]
"""
import json
import sys

import requests

TEXTE_RERANK = "--texte-rerank" in sys.argv
ARGS = [a for a in sys.argv if a != "--texte-rerank"]
ENTREE = ARGS[2] if len(ARGS) > 2 else "donnees/wikipedia-fr-vecteurs.jsonl"
INDEX = ARGS[3] if len(ARGS) > 3 else "wikipedia"
LOT = 200
URL = {
    "solr": f"http://solr:8983/solr/{INDEX}",
    "elasticsearch": f"http://elasticsearch:9200/{INDEX}",
    "opensearch": f"http://opensearch:9200/{INDEX}",
}


def envoyer_solr(docs):
    r = requests.post(f"{URL['solr']}/update", json=docs, timeout=300)
    r.raise_for_status()


def envoyer_bulk(moteur, docs):
    lignes = []
    for d in docs:
        lignes.append(json.dumps({"index": {"_id": d["id"]}}))
        lignes.append(json.dumps({k: v for k, v in d.items() if k != "id"}, ensure_ascii=False))
    r = requests.post(f"{URL[moteur]}/_bulk", data=("\n".join(lignes) + "\n").encode(),
                      headers={"Content-Type": "application/x-ndjson"}, timeout=300)
    r.raise_for_status()
    if r.json().get("errors"):
        erreur = next(i for i in r.json()["items"] if "error" in i["index"])
        sys.exit(f"Erreur d'indexation : {json.dumps(erreur['index']['error'], ensure_ascii=False)}")


def main():
    moteur = ARGS[1] if len(ARGS) > 1 else ""
    if moteur not in URL:
        sys.exit(__doc__)
    with open(ENTREE, encoding="utf-8") as f:
        docs = [json.loads(ligne) for ligne in f]
    if TEXTE_RERANK:
        for d in docs:
            d["rerank_texte"] = f"{d['titre']}. {d['texte']}"
    for i in range(0, len(docs), LOT):
        lot = docs[i:i + LOT]
        envoyer_solr(lot) if moteur == "solr" else envoyer_bulk(moteur, lot)
        print(f"{min(i + LOT, len(docs))}/{len(docs)}", end="\r", flush=True)
    if moteur == "solr":
        requests.get(f"{URL['solr']}/update", params={"commit": "true"}, timeout=300).raise_for_status()
    else:
        requests.post(f"{URL[moteur]}/_refresh", timeout=300).raise_for_status()
    print(f"\n{len(docs)} documents indexés dans {moteur}")


if __name__ == "__main__":
    main()
