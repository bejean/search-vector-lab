"""Crée une collection Solr ou un index Elasticsearch / OpenSearch pour le parcours 2.

Champs : titre, texte (analyse standard ou française), theme, url, vecteur (dimension du modèle),
rerank_texte (titre. texte, stocké seulement : le texte soumis au cross-encoder, identique dans les trois moteurs).
Solr reçoit aussi le handler /hybrid (Combined Query).

Usage : docker compose run --rm outils python outils/creer_index.py <solr|elasticsearch|opensearch|tous> <index>
        [--modele e5|m3] [--analyse standard|fr]
Exemple : creer_index.py tous wikipedia-m3-fr --modele m3 --analyse fr
"""
import sys

import requests

from modeles import modele

SOLR, ES, OS = "http://solr:8983", "http://elasticsearch:9200", "http://opensearch:9200"


def verifier(r):
    if r.status_code >= 400:
        sys.exit(f"{r.request.method} {r.url} : {r.status_code} {r.text[:500]}")
    return r


def solr(index, dims, analyse):
    texte = "text_fr" if analyse == "fr" else "text_general"
    verifier(requests.post(f"{SOLR}/api/collections", json={
        "name": index, "numShards": 1, "replicationFactor": 1}, timeout=120))
    verifier(requests.post(f"{SOLR}/solr/{index}/schema", json={
        "add-field-type": {"name": f"knn_vector_{dims}", "class": "solr.DenseVectorField",
                           "vectorDimension": dims, "similarityFunction": "cosine",
                           "knnAlgorithm": "hnsw", "hnswM": 16, "hnswEfConstruction": 100},
        "add-field": [
            {"name": "vecteur", "type": f"knn_vector_{dims}", "indexed": True, "stored": True},
            {"name": "titre", "type": texte, "multiValued": False},
            {"name": "texte", "type": texte, "multiValued": False},
            {"name": "theme", "type": "string"},
            {"name": "url", "type": "string", "indexed": False},
            {"name": "rerank_texte", "type": "string", "indexed": False, "docValues": False}]}, timeout=60))
    verifier(requests.post(f"{SOLR}/solr/{index}/config", json={
        "add-searchcomponent": {"name": "combined_query", "class": "solr.CombinedQueryComponent"},
        "add-requesthandler": {"name": "/hybrid", "class": "solr.CombinedQuerySearchHandler"}}, timeout=60))


def proprietes(analyse):
    texte = {"type": "text", "analyzer": "french"} if analyse == "fr" else {"type": "text"}
    return {"titre": texte, "texte": texte, "theme": {"type": "keyword"},
            "url": {"type": "keyword", "index": False}, "rerank_texte": {"type": "text", "index": False}}


def elasticsearch(index, dims, analyse):
    props = proprietes(analyse)
    props["vecteur"] = {"type": "dense_vector", "dims": dims, "similarity": "cosine"}
    verifier(requests.put(f"{ES}/{index}", json={"mappings": {"properties": props}}, timeout=60))


def opensearch(index, dims, analyse):
    props = proprietes(analyse)
    props["vecteur"] = {"type": "knn_vector", "dimension": dims, "space_type": "cosinesimil",
                        "method": {"name": "hnsw", "parameters": {"m": 16, "ef_construction": 100}}}
    verifier(requests.put(f"{OS}/{index}", json={"settings": {"index.knn": True},
                                                 "mappings": {"properties": props}}, timeout=60))


def main():
    args = sys.argv[1:]
    options = {"--modele": "e5", "--analyse": "standard"}
    for opt in options:
        if opt in args:
            i = args.index(opt)
            options[opt] = args[i + 1]
            del args[i:i + 2]
    if len(args) != 2 or args[0] not in ("solr", "elasticsearch", "opensearch", "tous") \
            or options["--analyse"] not in ("standard", "fr"):
        sys.exit(__doc__)
    moteurs = ("solr", "elasticsearch", "opensearch") if args[0] == "tous" else (args[0],)
    dims = modele(options["--modele"])["dims"]
    for m in moteurs:
        globals()[m](args[1], dims, options["--analyse"])
        print(f"{m} : {args[1]} créé ({dims} dimensions, analyse {options['--analyse']})")


if __name__ == "__main__":
    main()
