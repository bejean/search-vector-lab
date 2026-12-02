"""Branche Elasticsearch et OpenSearch sur le cross-encoder bge-reranker-v2-m3 servi par TEI
(service local tei-rerank, ou serveur distant TEI_RERANK_URL).

- Elasticsearch : endpoint d'inférence « rerank-tei » (service hugging_face), utilisé par le retriever
  text_similarity_reranker (licence Enterprise : activer l'essai avant).
- OpenSearch : réglages ml-commons, connecteur vers TEI, modèle distant déployé, et search pipeline « rerank »
  (processeur de réponse rerank sur le champ rerank_texte).
- Solr n'a pas de cross-encoder : outils/evaluer.py appelle TEI lui-même.

Usage : docker compose run --rm outils python outils/configurer_rerank.py
"""
import json
import os
import re
import sys
import time
from urllib.parse import urlparse

import requests

ES, OS = "http://elasticsearch:9200", "http://opensearch:9200"
# hôte:port du cross-encoder, joignable depuis les moteurs : service local tei-rerank ou serveur distant
TEI_RERANK = urlparse(os.environ.get("TEI_RERANK_URL", "http://tei-rerank:80")).netloc

# Connecteur repris d'es-labs (opensearch/connectors/bge-reranker-v2-m3.json) : le pré-traitement met la requête
# et les textes au format de l'API /rerank de TEI ; le post-traitement remet les scores (rendus triés par TEI)
# dans l'ordre des documents attendu par OpenSearch. ml-commons échappe lui-même les textes avant le script.
CONNECTEUR = {
    "name": "bge-reranker-v2-m3 (TEI /rerank)",
    "description": "Cross-encoder servi par TEI (service tei-rerank du laboratoire)",
    "version": 1,
    "protocol": "http",
    "credential": {"inutilise": "aucun"},
    "client_config": {"read_timeout": 300, "connection_timeout": 30},
    "parameters": {"endpoint": TEI_RERANK},
    "actions": [{
        "action_type": "predict",
        "method": "POST",
        "url": "http://${parameters.endpoint}/rerank",
        "headers": {"Content-Type": "application/json"},
        "pre_process_function": (
            "def docs = params.text_docs; def b = new StringBuilder('['); "
            "for (int i = 0; i < docs.length; i++) { b.append('\"').append(docs[i]).append('\"'); "
            "if (i < docs.length - 1) { b.append(','); } } b.append(']'); "
            "return '{\"parameters\": {\"query\": \"' + params.query_text + '\", \"texts\": ' + b.toString() + '}}';"),
        "request_body": "{ \"query\": \"${parameters.query}\", \"texts\": ${parameters.texts}, \"truncate\": true }",
        "post_process_function": (
            "def out = params.result; def scores = new Double[out.length]; "
            "for (int i = 0; i < out.length; i++) { int idx = new BigDecimal(out[i].index.toString()).intValue(); "
            "scores[idx] = out[i].score; } def b = new StringBuilder('['); "
            "for (int i = 0; i < scores.length; i++) { b.append('{\"name\": \"similarity\", \"data_type\": \"FLOAT32\", "
            "\"shape\": [1], \"data\": [').append(scores[i]).append(']}'); if (i < scores.length - 1) { b.append(','); } } "
            "b.append(']'); return b.toString();"),
    }],
}


def appel(methode, url, corps=None):
    r = requests.request(methode, url, json=corps, timeout=300)
    if r.status_code >= 400:
        sys.exit(f"{methode} {url} : {r.status_code} {r.text[:500]}")
    return r.json()


def elasticsearch():
    if requests.get(f"{ES}/_inference/rerank/rerank-tei", timeout=60).status_code == 200:
        print("Elasticsearch : endpoint rerank-tei déjà créé")
        return
    appel("PUT", f"{ES}/_inference/rerank/rerank-tei", {
        "service": "hugging_face",
        "service_settings": {"api_key": "inutilise-par-tei", "url": f"http://{TEI_RERANK}/rerank"},
        "task_settings": {"return_documents": False}})
    print("Elasticsearch : endpoint rerank-tei créé")


def opensearch():
    appel("PUT", f"{OS}/_cluster/settings", {"persistent": {
        "plugins.ml_commons.only_run_on_ml_node": False,
        "plugins.ml_commons.connector.private_ip_enabled": True,
        "plugins.ml_commons.trusted_connector_endpoints_regex": [f"^http://{re.escape(TEI_RERANK)}/.*$"]}})
    trouves = appel("POST", f"{OS}/_plugins/_ml/models/_search",
                    {"query": {"term": {"name.keyword": "bge-reranker-v2-m3"}}, "size": 1})["hits"]["hits"]
    if trouves:
        modele = trouves[0]["_id"]
        print(f"OpenSearch : modèle déjà enregistré ({modele})")
    else:
        connecteur = appel("POST", f"{OS}/_plugins/_ml/connectors/_create", CONNECTEUR)["connector_id"]
        modele = appel("POST", f"{OS}/_plugins/_ml/models/_register?deploy=true", {
            "name": "bge-reranker-v2-m3", "function_name": "remote", "connector_id": connecteur})["model_id"]
        for _ in range(30):  # déploiement asynchrone
            if appel("GET", f"{OS}/_plugins/_ml/models/{modele}").get("model_state") == "DEPLOYED":
                break
            time.sleep(1)
        else:
            sys.exit(f"OpenSearch : modèle {modele} non déployé après 30 s")
        print(f"OpenSearch : modèle bge-reranker-v2-m3 déployé ({modele})")
    appel("PUT", f"{OS}/_search/pipeline/rerank", {"response_processors": [{"rerank": {
        "ml_opensearch": {"model_id": modele}, "context": {"document_fields": ["rerank_texte"]}}}]})
    print("OpenSearch : search pipeline « rerank » créée")
    print(json.dumps({"model_id": modele}))


if __name__ == "__main__":
    elasticsearch()
    opensearch()
