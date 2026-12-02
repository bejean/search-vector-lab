"""Modèles d'embedding du laboratoire, servis par TEI hors des moteurs.

bge-m3 et le cross-encoder : services locaux tei-m3 et tei-rerank, ou serveurs distants (TEI_M3_URL, TEI_RERANK_URL).

E5 attend un préfixe (« query: » pour une requête, « passage: » pour un document) ; bge-m3 n'en attend pas.
Les vecteurs sont normalisés (norme 1) : cosinus et produit scalaire donnent alors le même classement.
"""
import os

import requests

MODELES = {
    "e5": {"nom": "intfloat/multilingual-e5-small", "url": "http://tei:80", "dims": 384,
           "requete": "query: ", "document": "passage: ", "suffixe": ""},
    "m3": {"nom": "BAAI/bge-m3", "url": os.environ.get("TEI_M3_URL", "http://tei-m3:80"), "dims": 1024,
           "requete": "", "document": "", "suffixe": "-m3"},
}
RERANK = os.environ.get("TEI_RERANK_URL", "http://tei-rerank:80") + "/rerank"


def modele(nom):
    if nom not in MODELES:
        raise SystemExit(f"Modèle inconnu : {nom} (choix : {', '.join(MODELES)})")
    return MODELES[nom]


def embeddings(nom, textes, document=False):
    m = modele(nom)
    prefixe = m["document"] if document else m["requete"]
    vecteurs = []
    for i in range(0, len(textes), 32):  # 32 : taille de lot maximale par défaut de TEI
        r = requests.post(f"{m['url']}/embed", json={"inputs": [prefixe + t for t in textes[i:i + 32]],
                                                     "normalize": True, "truncate": True}, timeout=600)
        r.raise_for_status()
        vecteurs += r.json()
    return vecteurs


def fichier_vecteurs(entree, nom):
    """donnees/wikipedia-fr.jsonl → donnees/wikipedia-fr-vecteurs.jsonl (E5) ou -vecteurs-m3.jsonl (bge-m3)."""
    return entree.removesuffix(".jsonl") + "-vecteurs" + modele(nom)["suffixe"] + ".jsonl"
