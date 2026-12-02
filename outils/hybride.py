"""Lance la même recherche hybride RRF sur les trois moteurs et explique chaque score.

Usage : docker compose run --rm outils python outils/hybride.py "fromage à pâte molle" [k] [fenêtre] [index]
Index : wikipedia par défaut (parcours 1) ; tout index aux vecteurs E5 (ex : wikipedia-grand, parcours 2).

Pour chaque moteur, la requête hybride native (Solr : /hybrid, Elasticsearch : retriever rrf,
OpenSearch : requête hybrid en mode fusion) combine une jambe lexicale (BM25 sur titre et texte)
et une jambe vectorielle (kNN). Chaque document affiché porte son rang dans les deux jambes,
calculées à part sur la même fenêtre, et le score RRF attendu : somme de 1 / (60 + rang).
Fenêtre de fusion (défaut 50) : rank_window_size (Elasticsearch), fusion.window_size (OpenSearch),
shards.rows (Solr) ; le k de la jambe vectorielle vaut la fenêtre.
"""
import sys

import requests

K_RRF = 60


def vecteur(texte):
    r = requests.post("http://tei:80/embed", json={"inputs": f"query: {texte}", "normalize": True}, timeout=60)
    r.raise_for_status()
    return r.json()[0]


def poster(url, corps):
    r = requests.post(url, json=corps, timeout=60)
    r.raise_for_status()
    return r.json()


def titres_es(url, corps):
    return [(h["_source"]["titre"], h["_score"]) for h in poster(url, corps)["hits"]["hits"]]


INDEX = "wikipedia"


def solr(q, v, k, fenetre):
    base = f"http://solr:8983/solr/{INDEX}"
    lexical = {"edismax": {"query": q, "qf": "titre texte"}}
    vectoriel = {"knn": {"f": "vecteur", "topK": fenetre, "query": str(v)}}
    jambes = [[d["titre"] for d in poster(f"{base}/select", {"query": j, "limit": fenetre, "fields": ["titre"]})
               ["response"]["docs"]] for j in (lexical, vectoriel)]
    hybride = poster(f"{base}/hybrid", {
        "queries": {"lexical": lexical, "vectoriel": vectoriel}, "limit": k, "fields": ["id", "titre", "score"],
        "params": {"combiner": True, "combiner.query": ["lexical", "vectoriel"], "combiner.algorithm": "rrf",
                   "combiner.rrf.k": str(K_RRF), "shards.rows": str(fenetre)}})
    return jambes, [(d["titre"], d["score"]) for d in hybride["response"]["docs"]]


def elasticsearch(q, v, k, fenetre):
    url = f"http://elasticsearch:9200/{INDEX}/_search"
    lexical = {"multi_match": {"query": q, "fields": ["titre", "texte"]}}
    knn = {"field": "vecteur", "query_vector": v, "k": fenetre, "num_candidates": max(100, fenetre)}
    jambes = [[t for t, _ in titres_es(url, {"size": fenetre, "_source": ["titre"], "query": lexical})],
              [t for t, _ in titres_es(url, {"size": fenetre, "_source": ["titre"], "knn": knn})]]
    hybride = titres_es(url, {"size": k, "_source": ["titre"], "retriever": {"rrf": {
        "retrievers": [{"standard": {"query": lexical}}, {"knn": knn}],
        "rank_window_size": fenetre, "rank_constant": K_RRF}}})
    return jambes, hybride


def opensearch(q, v, k, fenetre):
    url = f"http://opensearch:9200/{INDEX}/_search"
    lexical = {"multi_match": {"query": q, "fields": ["titre", "texte"]}}
    knn = {"knn": {"vecteur": {"vector": v, "k": fenetre}}}
    jambes = [[t for t, _ in titres_es(url, {"size": fenetre, "_source": ["titre"], "query": j})]
              for j in (lexical, knn)]
    hybride = titres_es(url, {"size": k, "_source": ["titre"], "query": {"hybrid": {
        "fusion": {"window_size": fenetre, "combination": {"technique": "rrf", "rank_constant": K_RRF}},
        "queries": [lexical, knn]}}})
    return jambes, hybride


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    q = sys.argv[1]
    k = int(sys.argv[2]) if len(sys.argv) > 2 else 10
    fenetre = int(sys.argv[3]) if len(sys.argv) > 3 else 50
    global INDEX
    INDEX = sys.argv[4] if len(sys.argv) > 4 else INDEX
    v = vecteur(q)
    print(f"Requête « {q} », k = {k}, fenêtre = {fenetre} ; rangs : lexical / vectoriel (– : hors fenêtre)")
    for nom, f in (("Solr", solr), ("Elasticsearch", elasticsearch), ("OpenSearch", opensearch)):
        (lexical, vectoriel), resultats = f(q, v, k, fenetre)
        print(f"\n== {nom}")
        print(f"{'':>3} {'score':>8} {'attendu':>8} {'lex':>4} {'vec':>4}  titre")
        for rang, (titre, score) in enumerate(resultats, 1):
            rangs = [j.index(titre) + 1 if titre in j else None for j in (lexical, vectoriel)]
            attendu = sum(1 / (K_RRF + r) for r in rangs if r)
            lex, vec = (str(r) if r else "–" for r in rangs)
            print(f"{rang:>2}. {score:8.5f} {attendu:8.5f} {lex:>4} {vec:>4}  {titre}")


if __name__ == "__main__":
    main()
