"""Mesure la qualité de plusieurs configurations de recherche sur les trois moteurs (parcours 2).

Jugements : donnees/jugements-wikipedia.jsonl, une requête par ligne, avec la note de pertinence de chaque
document jugé (2 : très pertinent, 1 : pertinent, 0 : non pertinent ; un document non jugé compte pour 0).
Métriques, moyennées sur les requêtes : nDCG@10 (gain 2^note − 1), rappel@10 et rappel@50
(part des documents de note ≥ 1 retrouvés).

Usage : docker compose run --rm outils python outils/evaluer.py [configuration…] [--moteurs solr,elasticsearch,opensearch]
        docker compose run --rm outils python outils/evaluer.py --liste      (configurations disponibles)
        docker compose run --rm outils python outils/evaluer.py --pool       (complète le fichier de jugements avec
                                                                             les top 20 non jugés de toutes les configurations)
Les index sont ceux du parcours 2 (outils/creer_index.py), remplis avec le grand jeu donnees/wikipedia-fr-grand.jsonl :
wikipedia-grand (analyse standard, E5), wikipedia-grand-fr (analyse française, E5),
wikipedia-grand-m3-fr (analyse française, bge-m3).
"""
import json
import math
import sys

import requests

from modeles import RERANK, embeddings

JUGEMENTS = "donnees/jugements-wikipedia.jsonl"
CORPUS = "donnees/wikipedia-fr-grand.jsonl"
SOLR, ES, OS = "http://solr:8983/solr", "http://elasticsearch:9200", "http://opensearch:9200"
PROFONDEUR = 50

# Une configuration : jambe(s), index, modèle de la requête vectorielle, champs lexicaux, réglage du kNN,
# fusion (rrf ou lineaire), fenêtre, constante RRF, poids (lexical, vectoriel), fenêtre de rerank.
BASE = {"index": "wikipedia-grand", "modele": "e5", "champs": ["titre", "texte"], "knn": "defaut",
        "fusion": None, "fenetre": 50, "k_rrf": 60, "poids": (0.5, 0.5), "rerank": None}
CONFIGURATIONS = {
    "bm25":                {"jambe": "lex"},
    "bm25-fr":             {"jambe": "lex", "index": "wikipedia-grand-fr"},
    "bm25-fr-titre3":      {"jambe": "lex", "index": "wikipedia-grand-fr", "champs": ["titre^3", "texte"]},
    "knn-e5":              {"jambe": "vec", "index": "wikipedia-grand-fr"},
    "knn-e5-sans-perte":   {"jambe": "vec", "index": "wikipedia-grand-fr", "knn": "sans-perte"},
    "knn-m3":              {"jambe": "vec", "index": "wikipedia-grand-m3-fr", "modele": "m3"},
    "knn-m3-sans-perte":   {"jambe": "vec", "index": "wikipedia-grand-m3-fr", "modele": "m3", "knn": "sans-perte"},
    "rrf-base":            {"jambe": "hyb", "fusion": "rrf"},
    "rrf-fr-e5":           {"jambe": "hyb", "fusion": "rrf", "index": "wikipedia-grand-fr", "knn": "sans-perte"},
    "rrf-fr-m3":           {"jambe": "hyb", "fusion": "rrf", "index": "wikipedia-grand-m3-fr", "modele": "m3",
                            "knn": "sans-perte"},
    "rrf-fr-m3-k20":       {"jambe": "hyb", "fusion": "rrf", "index": "wikipedia-grand-m3-fr", "modele": "m3",
                            "knn": "sans-perte", "k_rrf": 20},
    "rrf-fr-m3-f10":       {"jambe": "hyb", "fusion": "rrf", "index": "wikipedia-grand-m3-fr", "modele": "m3",
                            "knn": "sans-perte", "fenetre": 10},
    "rrf-fr-m3-f100":      {"jambe": "hyb", "fusion": "rrf", "index": "wikipedia-grand-m3-fr", "modele": "m3",
                            "knn": "sans-perte", "fenetre": 100},
    "lin-fr-m3-30-70":     {"jambe": "hyb", "fusion": "lineaire", "index": "wikipedia-grand-m3-fr", "modele": "m3",
                            "knn": "sans-perte", "poids": (0.3, 0.7)},
    "lin-fr-m3-50-50":     {"jambe": "hyb", "fusion": "lineaire", "index": "wikipedia-grand-m3-fr", "modele": "m3",
                            "knn": "sans-perte", "poids": (0.5, 0.5)},
    "lin-fr-m3-70-30":     {"jambe": "hyb", "fusion": "lineaire", "index": "wikipedia-grand-m3-fr", "modele": "m3",
                            "knn": "sans-perte", "poids": (0.7, 0.3)},
    "rrf-fr-m3-rerank":    {"jambe": "hyb", "fusion": "rrf", "index": "wikipedia-grand-m3-fr", "modele": "m3",
                            "knn": "sans-perte", "rerank": 50},
    "rrf-fr-m3-rerank20":  {"jambe": "hyb", "fusion": "rrf", "index": "wikipedia-grand-m3-fr", "modele": "m3",
                            "knn": "sans-perte", "rerank": 20},
    "lin-fr-m3-rerank":    {"jambe": "hyb", "fusion": "lineaire", "index": "wikipedia-grand-m3-fr", "modele": "m3",
                            "knn": "sans-perte", "poids": (0.5, 0.5), "rerank": 50},
}


def config(nom):
    return {**BASE, **CONFIGURATIONS[nom]}


def poster(url, corps):
    r = requests.post(url, json=corps, timeout=300)
    if r.status_code >= 400:
        raise RuntimeError(f"{url} : {r.status_code} {r.text[:300]}")
    return r.json()


def ids_es(reponse):
    return [h["_id"] for h in reponse["hits"]["hits"]]


# ---------- Solr ----------

def solr_lexical(q, c):
    return {"edismax": {"query": q, "qf": " ".join(c["champs"])}}


def solr_knn(v, k, c):
    knn = {"f": "vecteur", "topK": k, "query": str(v)}
    if c["knn"] == "sans-perte":
        knn["efSearchScaleFactor"] = 4
    return {"knn": knn}


def solr(q, v, c, n):
    base = f"{SOLR}/{c['index']}"
    if c["jambe"] in ("lex", "vec"):
        requete = solr_lexical(q, c) if c["jambe"] == "lex" else solr_knn(v, n, c)
        return [d["id"] for d in poster(f"{base}/select", {"query": requete, "limit": n, "fields": ["id"]})
                ["response"]["docs"]]
    if c["fusion"] != "rrf":
        return None  # Solr 10.1 ne propose que RRF
    profondeur = max(n, c["rerank"] or 0)
    docs = poster(f"{base}/hybrid", {
        "queries": {"lexical": solr_lexical(q, c), "vectoriel": solr_knn(v, c["fenetre"], c)},
        "limit": profondeur, "fields": ["id", "rerank_texte"],
        "params": {"combiner": True, "combiner.query": ["lexical", "vectoriel"], "combiner.algorithm": "rrf",
                   "combiner.rrf.k": str(c["k_rrf"]), "shards.rows": str(max(c["fenetre"], profondeur))}}
    )["response"]["docs"]
    if c["rerank"]:  # pas de cross-encoder dans Solr : rerank par l'application
        docs = docs[:c["rerank"]]
        r = requests.post(RERANK, json={"query": q, "texts": [d["rerank_texte"] for d in docs],
                                        "truncate": True}, timeout=300)
        r.raise_for_status()
        docs = [docs[x["index"]] for x in r.json()]
    return [d["id"] for d in docs][:n]


# ---------- Elasticsearch et OpenSearch ----------

def lexical(q, c):
    return {"multi_match": {"query": q, "fields": c["champs"]}}


def es_knn(v, k, c):
    knn = {"field": "vecteur", "query_vector": v, "k": k, "num_candidates": max(100, k)}
    if c["knn"] == "sans-perte":
        knn["num_candidates"] = max(200, 4 * k)
        knn["rescore_vector"] = {"oversample": 10}
    return knn


def elasticsearch(q, v, c, n):
    url = f"{ES}/{c['index']}/_search"
    if c["jambe"] == "lex":
        return ids_es(poster(url, {"size": n, "_source": False, "query": lexical(q, c)}))
    if c["jambe"] == "vec":
        return ids_es(poster(url, {"size": n, "_source": False, "knn": es_knn(v, n, c)}))
    jambes = [{"standard": {"query": lexical(q, c)}}, {"knn": es_knn(v, c["fenetre"], c)}]
    if c["fusion"] == "rrf":
        retriever = {"rrf": {"retrievers": jambes, "rank_window_size": max(c["fenetre"], n),
                             "rank_constant": c["k_rrf"]}}
    else:
        retriever = {"linear": {"retrievers": [{"retriever": j, "weight": p, "normalizer": "minmax"}
                                               for j, p in zip(jambes, c["poids"])],
                                "rank_window_size": max(c["fenetre"], n)}}
    if c["rerank"]:
        retriever = {"text_similarity_reranker": {"retriever": retriever, "field": "rerank_texte",
                                                  "inference_id": "rerank-tei", "inference_text": q,
                                                  "rank_window_size": c["rerank"]}}
        n = min(n, c["rerank"])  # Elasticsearch refuse une size supérieure à la fenêtre de rerank
    return ids_es(poster(url, {"size": n, "_source": False, "retriever": retriever}))


def os_knn(v, k, c):
    knn = {"vector": v, "k": k}
    if c["knn"] == "sans-perte":
        knn["method_parameters"] = {"ef_search": max(200, 4 * k)}
    return {"knn": {"vecteur": knn}}


def opensearch(q, v, c, n):
    url = f"{OS}/{c['index']}/_search"
    if c["jambe"] == "lex":
        return ids_es(poster(url, {"size": n, "_source": False, "query": lexical(q, c)}))
    if c["jambe"] == "vec":
        return ids_es(poster(url, {"size": n, "_source": False, "query": os_knn(v, n, c)}))
    fusion = {"window_size": max(c["fenetre"], n)}
    if c["fusion"] == "rrf":
        fusion["combination"] = {"technique": "rrf", "rank_constant": c["k_rrf"]}
        hybride = {"fusion": fusion}
    else:
        fusion["normalization"] = {"technique": "min_max"}
        fusion["combination"] = {"technique": "arithmetic_mean"}
        hybride = {"fusion": fusion, "weights": list(c["poids"])}
    hybride["queries"] = [lexical(q, c), os_knn(v, c["fenetre"], c)]
    if c["rerank"]:  # le processeur rerank reclasse les hits rendus : on en demande la fenêtre de rerank.
        # Il lit rerank_texte dans le _source des hits : sans lui, il note des textes vides, sans erreur.
        reponse = poster(f"{url}?search_pipeline=rerank", {"size": c["rerank"], "_source": ["rerank_texte"],
                                                           "query": {"hybrid": hybride},
                                                           "ext": {"rerank": {"query_context": {"query_text": q}}}})
        return ids_es(reponse)[:n]
    return ids_es(poster(url, {"size": n, "_source": False, "query": {"hybrid": hybride}}))


MOTEURS = {"solr": solr, "elasticsearch": elasticsearch, "opensearch": opensearch}


# ---------- métriques ----------

def ndcg(classement, notes, k=10):
    dcg = sum((2 ** notes.get(d, 0) - 1) / math.log2(i + 2) for i, d in enumerate(classement[:k]))
    ideal = sorted(notes.values(), reverse=True)[:k]
    idcg = sum((2 ** n - 1) / math.log2(i + 2) for i, n in enumerate(ideal))
    return dcg / idcg if idcg else 0.0


def rappel(classement, notes, k):
    pertinents = {d for d, n in notes.items() if n >= 1}
    return len(pertinents & set(classement[:k])) / len(pertinents) if pertinents else 0.0


def charger():
    with open(JUGEMENTS, encoding="utf-8") as f:
        return [json.loads(ligne) for ligne in f]


def vecteurs(requetes):
    return {m: dict(zip([r["requete"] for r in requetes], embeddings(m, [r["requete"] for r in requetes])))
            for m in ("e5", "m3")}


def evaluer(noms, moteurs):
    requetes = charger()
    vec = vecteurs(requetes)
    print(f"{len(requetes)} requêtes ; nDCG@10 / rappel@10 / rappel@50\n")
    print(f"{'configuration':<20}" + "".join(f"{m:>24}" for m in moteurs))
    for nom in noms:
        c = config(nom)
        ligne = f"{nom:<20}"
        for m in moteurs:
            scores = []
            for r in requetes:
                notes = {d["id"]: d["note"] for d in r["documents"] if d["note"] is not None}
                classement = MOTEURS[m](r["requete"], vec[c["modele"]][r["requete"]], c, PROFONDEUR)
                if classement is None:
                    break
                scores.append((ndcg(classement, notes), rappel(classement, notes, 10), rappel(classement, notes, 50)))
            if not scores:
                ligne += f"{'—':>24}"
                continue
            moy = [sum(s[i] for s in scores) / len(scores) for i in range(3)]
            ligne += f"{moy[0]:>10.3f} {moy[1]:>6.2f} {moy[2]:>6.2f}"
        print(ligne, flush=True)


def pool(profondeur=20):
    """Ajoute à chaque requête les documents de ses top 20 encore non jugés (note à null), avec leur titre."""
    requetes = charger()
    vec = vecteurs(requetes)
    titres = {}
    with open(CORPUS, encoding="utf-8") as f:
        for ligne in f:
            d = json.loads(ligne)
            titres[d["id"]] = d["titre"]
    for r in requetes:
        connus = {d["id"] for d in r["documents"]}
        for nom in CONFIGURATIONS:
            c = config(nom)
            for m, f in MOTEURS.items():
                for d in (f(r["requete"], vec[c["modele"]][r["requete"]], c, profondeur) or [])[:profondeur]:
                    if d not in connus:
                        connus.add(d)
                        r["documents"].append({"id": d, "titre": titres[d], "note": None})
    with open(JUGEMENTS, "w", encoding="utf-8") as f:
        for r in requetes:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{sum(d['note'] is None for r in requetes for d in r['documents'])} documents à juger")


def main():
    args = sys.argv[1:]
    moteurs = list(MOTEURS)
    if "--moteurs" in args:
        i = args.index("--moteurs")
        moteurs = args[i + 1].split(",")
        del args[i:i + 2]
    if "--liste" in args:
        for nom in CONFIGURATIONS:
            print(nom, {k: v for k, v in CONFIGURATIONS[nom].items()})
        return
    if "--pool" in args:
        pool()
        return
    inconnues = [a for a in args if a not in CONFIGURATIONS]
    if inconnues:
        sys.exit(f"Configurations inconnues : {', '.join(inconnues)} (voir --liste)")
    evaluer(args or list(CONFIGURATIONS), moteurs)


if __name__ == "__main__":
    main()
