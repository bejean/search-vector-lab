# Parcours 2 : la meilleure recherche hybride possible avec Solr, Elasticsearch et OpenSearch

Versions : Solr 10.1.0, Elasticsearch et Kibana 9.5.7, OpenSearch et OpenSearch Dashboards 3.10.0, Text Embeddings Inference (TEI) 1.9.4. Modèles : `intfloat/multilingual-e5-small` et `BAAI/bge-m3` pour les embeddings, `BAAI/bge-reranker-v2-m3` pour le rerank.

## Objectif final

Ce parcours a deux buts :

1. **Obtenir, sur chacun des trois moteurs, la meilleure recherche hybride possible**, sans compromis sur la qualité des résultats : chaque réglage est retenu parce qu'une mesure le justifie.
2. **Produire un article** de blog à partir de ce qu'on a fait, mesuré et capturé.

### L'article visé

- **Titre** : « Recherche hybride avec Solr, Elasticsearch et OpenSearch : obtenir les meilleurs résultats ».
- **Publication** : blog d'[Eolya](https://www.eolya.fr/), daté du 24 novembre 2026, aux versions ci-dessus. C'est le deuxième article de la série ; il suppose les bases du [parcours 1](01-recherche-vectorielle.md).
- **Lecteurs** : architectes, développeurs et administrateurs qui exploitent ou choisissent un moteur de recherche.
- **Promesse** : mettre en œuvre la meilleure recherche hybride possible sur les trois moteurs, mesurer ce que chaque levier apporte, et connaître les pièges qui dégradent la qualité sans erreur visible.
- **Plan** : celui des étapes du parcours.
  1. Le laboratoire.
  2. La mesure.
  3. Le point de départ, et pourquoi l'hybride.
  4. Soigner la jambe lexicale.
  5. Une jambe vectorielle sans perte.
  6. Le modèle d'embedding.
  7. La fusion.
  8. Le rerank par cross-encoder.
  9. Les pièges.
  10. Avis du praticien et tableau de synthèse.
- **Étude comparative** : plusieurs pièges viennent d'une étude comparative plus large des trois moteurs, menée par l'auteur sur un autre corpus et non publiée (mêmes versions de Solr et d'OpenSearch, Elasticsearch 9.4.1). Ce parcours reproduit chacun de ceux que l'article cite, Elasticsearch en 9.5.7.
- **Hors périmètre** : LTR et late interaction (article 5), découpage en passages, quantification détaillée.
- **Matière de l'article** : les notes de `notes/02-recherche-hybride.md`, les captures de `captures/`, les tableaux de `make evaluer`, les requêtes de ce parcours et le bilan de l'étape 10. Le texte renvoie à ce dépôt, au tag `article-02`.

## Mode d'emploi

Le parcours se suit dans l'ordre ; compter une demi-journée. Chaque étape donne :
- **Objectif** : ce qu'on apprend ;
- **À faire** : commandes ou requêtes à lancer ;
- **À observer** : ce qu'il faut regarder ; les chiffres « chez moi » sont ceux de la préparation du parcours ;
- **Pourquoi** : l'explication ;
- 📸 les copies d'écran à prendre, enregistrées dans `captures/` sous le nom indiqué, fenêtre du navigateur à 1600 × 1000 comme au parcours 1 ;
- **Mes notes** : la section du fichier de notes où consigner ce qu'on a vu (`make notes PARCOURS=02` crée le fichier).

Les requêtes Elasticsearch se lancent dans la console de Kibana, celles d'OpenSearch dans la console de Dashboards, celles de Solr dans le terminal. Les vecteurs de requête se préparent avec `make vecteur` (`MODELE=m3` pour bge-m3) et se placent, comme au parcours 1, dans la variable `vecteur` de la console de Kibana ou à la place de `[ …coller le vecteur… ]` dans Dashboards.

---

## Étape 1 : le laboratoire

**Objectif** : repartir d'un laboratoire propre, aux versions du 24 novembre 2026, avec trois index et le rerank.

**À faire**

Le lecteur de l'article se place sur le tag `article-02` (`git checkout article-02`).

1. **Le corpus** : le grand jeu `donnees/wikipedia-fr-grand.jsonl`, 3 700 introductions d'articles de Wikipédia sur les six thèmes du parcours 1 (dont ses 909 articles), versionné dans le dépôt. `make wikipedia-grand` le reconstruit (environ une heure et demie, débit limité par Wikipédia ; le résultat diffère, Wikipédia évoluant, et les jugements de l'étape 2 ne s'appliquent qu'au jeu versionné).
2. **Où tournent les modèles** : E5-small tourne toujours dans le laboratoire (service `tei`). bge-m3 et le cross-encoder tournent soit dans le laboratoire (services `tei-m3` et `tei-rerank`, démarrés par `make up` ; compter une vingtaine de Go de mémoire pour les deux sur CPU, et près d'une heure pour vectoriser le jeu avec bge-m3), soit sur un serveur TEI distant, beaucoup plus rapide sur GPU : renseigner `TEI_M3_URL` et `TEI_RERANK_URL` dans `.env` (voir `env.sample`).
3. **Ports** : si une autre stack occupe les ports par défaut (par exemple une autre installation des moteurs), copier `env.sample` en `.env` avant `make up`, et remplacer les ports dans les commandes de ce parcours (Solr 18983, Elasticsearch 19200, Kibana 15601, OpenSearch 19201, Dashboards 15602).
4. Démarrer et créer les index :
```bash
make reset                  # repartir de zéro
make up
make status
make outils
make creer-index INDEX=wikipedia-grand                               # analyse standard, E5 : le point de départ
make creer-index INDEX=wikipedia-grand-fr ANALYSE=fr                 # analyse française, E5
make creer-index INDEX=wikipedia-grand-m3-fr MODELE=m3 ANALYSE=fr    # analyse française, bge-m3
make vectoriser FICHIER=donnees/wikipedia-fr-grand.jsonl             # E5 → donnees/wikipedia-fr-grand-vecteurs.jsonl
make vectoriser FICHIER=donnees/wikipedia-fr-grand.jsonl MODELE=m3   # bge-m3 → donnees/wikipedia-fr-grand-vecteurs-m3.jsonl
make indexer-tous INDEX=wikipedia-grand FICHIER=donnees/wikipedia-fr-grand-vecteurs.jsonl TEXTE_RERANK=1
make indexer-tous INDEX=wikipedia-grand-fr FICHIER=donnees/wikipedia-fr-grand-vecteurs.jsonl TEXTE_RERANK=1
make indexer-tous INDEX=wikipedia-grand-m3-fr FICHIER=donnees/wikipedia-fr-grand-vecteurs-m3.jsonl TEXTE_RERANK=1
```
5. Activer l'essai de licence d'Elasticsearch (Kibana : `POST _license/start_trial?acknowledge=true`), puis brancher le rerank :
```bash
make rerank
```

**À observer**
- `make status` : tous les services répondent, y compris les deux serveurs TEI de bge-m3 et du rerank.
- `outils/creer_index.py` crée chaque collection Solr avec sa propre copie de la configuration (`<index>.AUTOCREATED`). Créer plusieurs collections avec `"config": "_default"` les ferait partager le même schéma : la deuxième échouerait sur un type de champ déjà déclaré.
- Chaque document reçoit un champ `rerank_texte` (« titre. texte ») : le texte soumis au cross-encoder, identique dans les trois moteurs.

**Mes notes** : section « Étape 1 ».

---

## Étape 2 : la mesure

**Objectif** : savoir dire qu'un réglage est meilleur qu'un autre.

**À faire**
- Ouvrir `donnees/jugements-wikipedia.jsonl` : 50 requêtes et, pour chacune, les documents jugés avec leur note (2 : très pertinent ; 1 : pertinent ; 0 : non pertinent). Les requêtes sont de trois types : des noms propres et des codes (15 requêtes, comme « AOC Banon », « Kepler-90 i »), des reformulations (21, comme « petit gâteau en forme de coquillage »), des requêtes mixtes (14, comme « fromage à pâte molle », « cépage du Piémont »). Environ 4 000 documents sont jugés.
- Relire les jugements et corriger ce qui ne convient pas. Ils ont été proposés par un modèle de langage, à partir du titre et du début de chaque document ; ma relecture fait foi.
- Lancer une première mesure :
```bash
make evaluer CONFIGS="bm25"
make evaluer CONFIGS="--liste"     # toutes les configurations mesurables
```

**À observer**
- Trois chiffres par moteur : **nDCG@10** (qualité du top 10, en tenant compte de l'ordre et des notes), **rappel@10** et **rappel@50** (part des documents pertinents retrouvés dans les 10 et les 50 premiers).
- Comment les documents ont été choisis pour être jugés : la méthode du *pooling*. Pour chaque requête, les 20 premiers résultats de toutes les configurations, sur les trois moteurs, ont été réunis puis jugés (`make pool-jugements` ajoute ceux qui manquent après un nouveau réglage). Un document jamais remonté n'est pas jugé et compte pour non pertinent.

**Les deux mesures, en bref**
- **Rappel@k** : la part des documents pertinents (note 1 ou 2) que le moteur a placés dans ses k premiers résultats. Avec 4 documents pertinents dont 3 dans le top 10, le rappel@10 vaut 0,75. Il ne tient compte ni de l'ordre, ni du degré de pertinence. Le rappel@50 dit si les bons documents sont au moins parmi les candidats, ce qui compte avant un rerank.
- **nDCG@10** (*normalized Discounted Cumulative Gain*) : chaque document du top 10 rapporte un gain selon sa note (2^note − 1 : 3 pour un document très pertinent, 1 pour un pertinent), divisé par log2(rang + 1) : un même document rapporte moins en 5e position qu'en 1re. La somme est rapportée à celle du classement idéal (les meilleurs documents connus, dans le bon ordre) : 1 est le classement parfait, 0 aucun document pertinent dans le top 10. C'est la mesure qui ressemble le plus à ce que voit l'utilisateur : la première page, et son ordre.
- Pour aller plus loin : K. Järvelin et J. Kekäläinen, « Cumulated gain-based evaluation of IR techniques », *ACM Transactions on Information Systems*, 2002 ([doi:10.1145/582415.582418](https://doi.org/10.1145/582415.582418)), l'article qui a introduit le DCG ; [Discounted cumulative gain](https://en.wikipedia.org/wiki/Discounted_cumulative_gain) et [Précision et rappel](https://fr.wikipedia.org/wiki/Pr%C3%A9cision_et_rappel) (Wikipédia).

**Pourquoi** : sans mesure, « meilleur » n'est qu'une impression tirée de deux ou trois requêtes. Le nDCG@10 récompense un document très pertinent en tête plus qu'en fin de page. Le jeu reste modeste (3 700 documents, 50 requêtes) : un écart de quelques millièmes n'est pas significatif ; on retient les tendances nettes et la méthode. Sur un premier jeu de 909 documents et 28 requêtes, les leviers se classaient dans le même ordre, avec des scores plus élevés ; le grand jeu, avec quatre fois plus de documents voisins (autres fromages, autres exoplanètes), est plus difficile et fait apparaître des effets que le petit masquait (étapes 5 et 7).

📸 `02-jugements.png`
- **Où** : l'éditeur de texte.
- **Visible** : une ligne de `donnees/jugements-wikipedia.jsonl`, par exemple celle de « petit gâteau en forme de coquillage », avec quelques documents et leurs notes.
- **Montre** : à quoi ressemble un jugement.

**Mes notes** : section « Étape 2 ».

---

## Étape 3 : le point de départ, et pourquoi l'hybride

**Objectif** : mesurer chaque jambe seule, puis l'hybride RRF du parcours 1 « tel quel ».

**À faire**
```bash
make evaluer CONFIGS="bm25 knn-e5 rrf-base"
make hybride Q="AOC Banon" INDEX=wikipedia-grand
make hybride Q="gâteau des rois mangé à l'Épiphanie" INDEX=wikipedia-grand
make hybride Q="Pérail" INDEX=wikipedia-grand
```
`make hybride` lance la même recherche RRF sur un index des trois moteurs (ajouter `INDEX=wikipedia-grand` à chaque commande ; défaut : `wikipedia`, l'index du parcours 1) et affiche, pour chaque document, son rang dans la jambe lexicale (`lex`), dans la jambe vectorielle (`vec`), le score rendu et le score RRF attendu.

**À observer** (chez moi, nDCG@10)

| | Solr | Elasticsearch | OpenSearch |
|---|---|---|---|
| BM25 seul (`bm25`) | 0,732 | 0,745 | 0,745 |
| kNN E5 seul (`knn-e5`, index `wikipedia-grand-fr`) | 0,621 | 0,667 | 0,658 |
| Hybride RRF de départ (`rrf-base`) | 0,741 | 0,748 | 0,747 |

- L'hybride « tel quel » ne bat BM25 que de peu (0,748 contre 0,745 pour Elasticsearch) : avec un modèle léger et des réglages par défaut, la jambe vectorielle est nettement plus faible que la jambe lexicale, et la fusion n'en tire presque rien. Son rappel@50, en revanche, passe de 0,77 à 0,87 : elle rassemble plus de bons candidats. Les étapes suivantes renforcent chaque jambe.
- « AOC Banon » : BM25 trouve le Banon, puis d'autres fromages ; le kNN trouve le Banon en 2e position, puis des documents sans rapport (un mot d'une autre langue, des exoplanètes, un tableau). « gâteau des rois mangé à l'Épiphanie » : les deux jambes s'accordent (Gâteau des rois, Galette des rois), et le RRF récompense cet accord. « Pérail » : un seul document contient le mot ; le kNN rend quand même k documents, et la fusion les garde, car elle ne voit que des rangs.
- La colonne `attendu` est égale à la colonne `score` dans les trois moteurs : chacun applique bien le RRF, `1 / (60 + rang)` sommé sur les deux jambes.
- Solr ne classe pas comme Elasticsearch et OpenSearch : sa jambe lexicale diffère (analyse `text_general`, requête `edismax`), les jambes vectorielles sont identiques.

**Pourquoi** : la recherche lexicale est précise sur les mots rares, les noms propres et les codes ; la recherche vectorielle comprend les reformulations, mais rend toujours k voisins, pertinents ou non. RRF additionne les inverses des rangs : il récompense l'accord entre les deux listes, sans avoir à comparer des scores BM25 (sans borne) et des similarités cosinus (entre 0 et 1).

📸 `03-depart.png`
- **Où** : le terminal, après `clear`.
- **Visible** : `make evaluer CONFIGS="bm25 knn-e5 rrf-base"` et son tableau.
- **Montre** : le point de départ chiffré.

📸 `03-rrf-calcul.png`
- **Où** : le terminal.
- **Visible** : `make hybride Q="AOC Banon" INDEX=wikipedia-grand` et le bloc Elasticsearch (colonnes `score`, `attendu`, `lex`, `vec`).
- **Montre** : un document fort dans une seule jambe, et le calcul RRF.

**Mes notes** : section « Étape 3 ».

---

## Étape 4 : soigner la jambe lexicale

**Objectif** : donner à BM25 une analyse adaptée au français, et vérifier l'effet des poids de champs.

**À faire**
```bash
make evaluer CONFIGS="bm25 bm25-fr bm25-fr-titre3"
```
Comparer les analyses (Kibana, puis la même chose dans Dashboards) :
```
POST wikipedia-grand/_analyze
{ "field": "texte", "text": "Les châteaux de la Loire" }

POST wikipedia-grand-fr/_analyze
{ "field": "texte", "text": "Les châteaux de la Loire" }
```
Solr :
```bash
curl -s "localhost:8983/solr/wikipedia-grand-fr/analysis/field?analysis.fieldname=texte&analysis.fieldvalue=Les%20ch%C3%A2teaux%20de%20la%20Loire&wt=json" | grep -o '"text":"[^"]*"' | tail -4
```

**À observer** (chez moi, nDCG@10 Solr / Elasticsearch / OpenSearch)
- Analyse française (`bm25-fr`) : 0,764 / 0,774 / 0,774, contre 0,732 / 0,745 / 0,745. Le rappel@50 passe de 0,77 à 0,86 ou 0,87.
- Le titre trois fois plus fort (`bm25-fr-titre3`, `titre^3`) **dégrade** fortement la qualité : 0,533 / 0,535 / 0,535. L'intuition « le titre compte plus » est fausse sur ce jeu : les titres sont courts et les requêtes descriptives trouvent leur réponse dans le texte.
- `_analyze` : l'analyseur standard rend `les`, `châteaux`, `de`, `la`, `loire` ; l'analyseur `french` d'Elasticsearch et d'OpenSearch, comme le type `text_fr` de Solr, rend `chateau`, `loir` : mots vides retirés, accents et pluriels ramenés à une racine. Le radical n'est pas un mot (« loir ») : il suffit qu'il soit le même à l'indexation et à la requête.
- Synonymes : non retenus ici, faute de requête du jeu qui en aurait besoin ; un dictionnaire de synonymes se justifie par des requêtes réelles qui échouent, pas par principe.

**Pourquoi** : sans analyse de la langue, « château » ne trouve pas « châteaux » et les mots vides pèsent dans le score. Les poids de champs se règlent à la mesure : un poids posé « au jugé » peut faire perdre plus qu'il ne rapporte.

📸 `04-lexical.png`
- **Où** : le terminal.
- **Visible** : `make evaluer CONFIGS="bm25 bm25-fr bm25-fr-titre3"` et son tableau.
- **Montre** : le gain de l'analyse française, et la perte d'un poids posé au jugé.

📸 `04-analyse.png`
- **Où** : la console de Kibana.
- **Visible** : les deux `_analyze` et leurs jetons.
- **Montre** : ce que change l'analyseur `french`.

**Mes notes** : section « Étape 4 ».

---

## Étape 5 : une jambe vectorielle sans perte

**Objectif** : s'assurer que la recherche approchée (HNSW) ne perd pas de voisins.

**À faire**
```bash
make evaluer CONFIGS="knn-e5 knn-e5-sans-perte knn-m3 knn-m3-sans-perte"
make comparer Q="les violons fabriqués à Crémone"     # rappel face au calcul exact (parcours 1, index wikipedia)
```
Les réglages « sans perte » de `outils/evaluer.py` :
- Solr : `efSearchScaleFactor` à 4 dans la requête `knn` (quatre fois plus de candidats explorés dans le graphe) ;
- Elasticsearch : `num_candidates` à 200 au moins et `"rescore_vector": { "oversample": 10 }` (dix fois plus de candidats recalculés avec les vecteurs complets après la quantification BBQ) ;
- OpenSearch : `"method_parameters": { "ef_search": 200 }`.

**À observer**
- Avec E5, Solr passe de 0,621 à 0,658 (rappel@50 de 0,74 à 0,77) et rejoint presque Elasticsearch et OpenSearch (0,667 et 0,668), dont les réglages par défaut perdaient déjà peu. Avec bge-m3, aucune différence (0,724 partout).
- Sur le jeu de 909 documents, l'écart de Solr n'était que de 0,004 : la perte des réglages par défaut grandit avec l'index.
- `make comparer` montre, requête par requête, les voisins manqués avec les réglages par défaut (parcours 1, étape 5).

**Pourquoi** : chaque moteur a son propre compromis rappel / temps de réponse par défaut. Sur un gros index, la perte de rappel grandit ; la règle est de mesurer le rappel du kNN face au calcul exact sur un échantillon, puis de régler le paramètre propre à chaque moteur.

**Mes notes** : section « Étape 5 ».

---

## Étape 6 : le modèle d'embedding

**Objectif** : mesurer ce qu'apporte un modèle plus fort, et ce qu'il coûte.

**À faire**
```bash
make evaluer CONFIGS="knn-e5-sans-perte knn-m3-sans-perte rrf-fr-e5 rrf-fr-m3"
curl -s "localhost:9200/_cat/indices/wikipedia-grand*?v&h=index,docs.count,store.size"
```

**À observer** (chez moi, nDCG@10)
- kNN seul : 0,658 à 0,668 avec E5-small, 0,724 avec bge-m3.
- Hybride RRF (analyse française) : 0,764 à 0,777 avec E5, 0,791 à 0,805 avec bge-m3.
- Coût : 1 024 dimensions au lieu de 384 (2,7 fois plus de mémoire pour les vecteurs ; index Elasticsearch d'environ 18 Mo au lieu de 8 à 9 Mo), un modèle de plus de 2 Go au lieu de 470 Mo ; vectoriser les 3 700 documents prend près d'une heure sur CPU, moins d'une minute sur un GPU (E5-small, lui, demande une quarantaine de minutes sur CPU).

**Pourquoi** : bge-m3 est multilingue et accepte des textes longs (8 192 tokens contre 512 pour E5) ; il gagne en finesse, au prix de la mémoire et du temps de calcul. Pour comparer deux modèles, il faut réindexer : c'est l'objet de l'article 6 (changer de modèle sans interruption).

**Mes notes** : section « Étape 6 ».

---

## Étape 7 : la fusion

**Objectif** : choisir la fusion par la mesure, et l'écrire dans chaque moteur.

**À faire**
```bash
make evaluer CONFIGS="rrf-fr-m3 rrf-fr-m3-k20 rrf-fr-m3-f10 rrf-fr-m3-f100 lin-fr-m3-30-70 lin-fr-m3-50-50 lin-fr-m3-70-30"
```
Puis écrire la meilleure fusion de chaque moteur (vecteur de « fromage à pâte molle » avec `make -s vecteur Q="fromage à pâte molle" MODELE=m3 > /tmp/v.json`).

*Solr* : la Combined Query, RRF seulement.
```bash
curl -s localhost:8983/solr/wikipedia-grand-m3-fr/hybrid -H 'Content-Type: application/json' -d '{
  "queries": {
    "lexical":   {"edismax": {"query": "fromage à pâte molle", "qf": "titre texte"}},
    "vectoriel": {"knn": {"f": "vecteur", "topK": 50, "efSearchScaleFactor": 4, "query": "'"$(cat /tmp/v.json)"'"}}},
  "limit": 10, "fields": ["id", "titre", "score"],
  "params": {"combiner": true, "combiner.query": ["lexical", "vectoriel"],
             "combiner.algorithm": "rrf", "combiner.rrf.k": "60", "shards.rows": "50"}}'
```

*Elasticsearch* : le retriever `linear`, ou `rrf`.
```
POST wikipedia-grand-m3-fr/_search?filter_path=hits.hits._score,hits.hits._source
{
  "size": 10, "_source": ["titre"],
  "retriever": { "linear": {
    "retrievers": [
      { "retriever": { "standard": { "query": { "multi_match": { "query": "fromage à pâte molle", "fields": ["titre", "texte"] } } } },
        "weight": 0.5, "normalizer": "minmax" },
      { "retriever": { "knn": { "field": "vecteur", "query_vector": "${vecteur}", "k": 50, "num_candidates": 200,
                                "rescore_vector": { "oversample": 10 } } },
        "weight": 0.5, "normalizer": "minmax" }
    ],
    "rank_window_size": 50 } }
}
```
Pour le RRF : `"rrf": { "retrievers": [ …les deux retrievers… ], "rank_window_size": 50, "rank_constant": 60 }`.

*OpenSearch* : la requête `hybrid` en mode fusion (nouveau en 3.10), sans pipeline.
```
POST wikipedia-grand-m3-fr/_search?filter_path=hits.hits._score,hits.hits._source
{
  "size": 10, "_source": ["titre"],
  "query": { "hybrid": {
    "weights": [0.5, 0.5],
    "fusion": { "window_size": 50,
                "normalization": { "technique": "min_max" },
                "combination": { "technique": "arithmetic_mean" } },
    "queries": [
      { "multi_match": { "query": "fromage à pâte molle", "fields": ["titre", "texte"] } },
      { "knn": { "vecteur": { "vector": [ …coller le vecteur… ], "k": 50, "method_parameters": { "ef_search": 200 } } } }
    ] } }
}
```
Pour le RRF : `"fusion": { "window_size": 50, "combination": { "technique": "rrf", "rank_constant": 60 } }`. La forme plus ancienne, une search pipeline avec le processeur `score-ranker-processor` et `pagination_depth` dans la requête, donne les mêmes scores qu'Elasticsearch.

**À observer** (chez moi, nDCG@10 Solr / Elasticsearch / OpenSearch)

| Fusion | nDCG@10 | rappel@50 |
|---|---|---|
| RRF, fenêtre 50, k = 60 (`rrf-fr-m3`) | 0,791 / 0,797 / 0,805 | 0,92 |
| RRF, k = 20 | 0,796 / 0,803 / 0,806 | 0,92 |
| RRF, fenêtre 10 | 0,785 / 0,788 / 0,797 | 0,88 à 0,89 |
| RRF, fenêtre 100 | 0,789 / 0,794 / 0,802 | 0,90 à 0,91 |
| Linéaire min-max, 0,3 / 0,7 | — / 0,776 / 0,776 | 0,91 |
| Linéaire min-max, 0,5 / 0,5 | — / **0,816** / **0,816** | 0,92 |
| Linéaire min-max, 0,7 / 0,3 | — / 0,809 / 0,809 | 0,91 |

(les poids sont ceux de la jambe lexicale, puis de la jambe vectorielle)

- La meilleure fusion est **linéaire, à poids égaux** : 0,816, contre 0,797 à 0,805 pour le RRF. Elasticsearch et OpenSearch donnent exactement les mêmes scores avec la même normalisation.
- Solr 10.1 ne propose que le RRF (`combiner.algorithm=linear` : `Unknown Combining algorithm: linear`).
- Le RRF gagne un peu avec une constante plus faible (k = 20), qui donne plus de poids aux premiers rangs. Une fenêtre de 10 perd au nDCG@10 et au rappel@50 : elle écarte des documents classés loin dans une seule jambe.
- À réglage égal, les trois moteurs ne classent pas tout à fait pareil en RRF (0,791 à 0,805). Solr a une jambe lexicale un peu différente (requête `edismax` et analyse `text_fr`, contre `multi_match` et analyseur `french` pour les deux autres). Entre Elasticsearch et OpenSearch, les deux jambes classent les documents dans le même ordre (la combinaison linéaire donne d'ailleurs les mêmes scores) : l'écart vient des ex æquo BM25, que la requête `hybrid` d'OpenSearch ne range pas dans le même ordre. Le RRF, qui ne retient que les rangs, y est sensible : deux documents de même score BM25, 25e et 26e, échangent leur rang et leur score RRF. D'une mesure à l'autre, le nDCG@10 du RRF varie ainsi de 0,002.
- La ventilation par type de requête (Elasticsearch, nDCG@10) montre où l'hybride paie : noms propres 0,927 (BM25 en analyse française) → 0,953 (linéaire) ; reformulations 0,660 → 0,721 ; requêtes mixtes 0,781 → 0,811. La jambe vectorielle seule (bge-m3) fait moins bien que BM25 sur les trois types : c'est leur combinaison qui gagne.

**Pourquoi** : le RRF n'utilise que les rangs : simple et robuste, il ne demande aucun réglage. La combinaison linéaire utilise les scores normalisés : elle garde l'information « ce document est nettement meilleur que les suivants », au prix de poids à régler, et d'une normalisation (min-max) sensible aux valeurs extrêmes. Sur ce jeu, cette information vaut 1 à 2 points.

📸 `07-fusion.png`
- **Où** : le terminal.
- **Visible** : la commande `make evaluer` de l'étape et son tableau.
- **Montre** : la fusion choisie par la mesure.

📸 `07-es-linear.png`, `07-os-fusion.png`, `07-solr-hybrid.png`
- **Où** : la console de Kibana, celle de Dashboards, le terminal.
- **Visible** : la requête de la meilleure fusion de chaque moteur et ses dix résultats.
- **Montre** : la syntaxe de chaque moteur.

**Mes notes** : section « Étape 7 ».

---

## Étape 8 : le rerank par cross-encoder

**Objectif** : reclasser les 50 premiers résultats de la fusion avec un cross-encoder, qui lit la requête et le document ensemble.

**À faire**
```bash
make evaluer CONFIGS="rrf-fr-m3 lin-fr-m3-50-50 rrf-fr-m3-rerank lin-fr-m3-rerank rrf-fr-m3-rerank20"
```

*Elasticsearch* : le retriever `text_similarity_reranker` enveloppe la fusion ; il appelle l'endpoint d'inférence `rerank-tei` créé par `make rerank` (service `hugging_face`, vers TEI).
```
GET _inference/rerank/rerank-tei

POST wikipedia-grand-m3-fr/_search?filter_path=hits.hits._score,hits.hits._source
{
  "size": 10, "_source": ["titre"],
  "retriever": { "text_similarity_reranker": {
    "retriever": { "rrf": {
      "retrievers": [
        { "standard": { "query": { "multi_match": { "query": "petit gâteau en forme de coquillage", "fields": ["titre", "texte"] } } } },
        { "knn": { "field": "vecteur", "query_vector": "${vecteur}", "k": 50, "num_candidates": 200 } }
      ],
      "rank_window_size": 50 } },
    "field": "rerank_texte", "inference_id": "rerank-tei",
    "inference_text": "petit gâteau en forme de coquillage", "rank_window_size": 50 } }
}
```
(variable `vecteur` : `make -s vecteur Q="petit gâteau en forme de coquillage" MODELE=m3`).

*OpenSearch* : un processeur de réponse `rerank` dans une search pipeline (`make rerank` a créé le connecteur vers TEI, le modèle distant et la pipeline `rerank`).
```
GET _search/pipeline/rerank

POST wikipedia-grand-m3-fr/_search?search_pipeline=rerank&filter_path=hits.hits._score,hits.hits._source.titre
{
  "size": 50, "_source": ["titre", "rerank_texte"],
  "query": { "hybrid": {
    "fusion": { "window_size": 50, "combination": { "technique": "rrf" } },
    "queries": [
      { "multi_match": { "query": "petit gâteau en forme de coquillage", "fields": ["titre", "texte"] } },
      { "knn": { "vecteur": { "vector": [ …coller le vecteur… ], "k": 50 } } }
    ] } },
  "ext": { "rerank": { "query_context": { "query_text": "petit gâteau en forme de coquillage" } } }
}
```
Recommencer avec `"_source": ["titre"]`.

*Solr* : pas de cross-encoder natif. `outils/evaluer.py` récupère les 50 premiers résultats de `/hybrid` avec `rerank_texte`, les envoie à l'API `/rerank` de TEI et les reclasse : un rerank applicatif.

**À observer** (chez moi, nDCG@10 Solr / Elasticsearch / OpenSearch)
- Rerank sur 50 documents après RRF (`rrf-fr-m3-rerank`) : **0,867** dans les trois moteurs, contre 0,791 à 0,805 sans rerank. C'est le levier le plus fort du parcours, et il efface les écarts entre moteurs.
- Après rerank, la fusion ne compte presque plus : 0,868 à 0,869 après la fusion linéaire. Son rôle devient de rassembler les bons candidats (le rappel@50), le cross-encoder se charge de l'ordre.
- Une fenêtre de rerank de 20 au lieu de 50 : 0,849 à 0,853. Le cross-encoder ne peut remonter que ce qu'on lui donne. (Le rappel@50 de cette configuration, 0,75, n'est pas comparable : elle ne rend que 20 documents.)
- Par type de requête (les trois moteurs) : noms propres 0,958, reformulations 0,785, requêtes mixtes 0,893. Les reformulations progressent le plus (0,721 après la meilleure fusion).
- **Piège** : avec `"_source": ["titre"]`, OpenSearch répond sans erreur, mais tous les scores sont égaux et l'ordre est celui de la fusion. Le processeur `rerank` lit `rerank_texte` dans le `_source` des résultats : s'il en est exclu, il envoie des textes vides au modèle.
- Elasticsearch ne rend pas le score du modèle tel quel : il le transforme en `max(score, 0) + min(exp(score), 1)` pour éviter les scores négatifs. Un score positif est donc augmenté de 1 : TEI donne 0,993 à la Madeleine, Elasticsearch affiche 1,993 ; OpenSearch rend le score du modèle.
- Le texte soumis compte : OpenSearch colle les `document_fields` sans séparateur (code de `DocumentContextSourceFetcher` dans le dépôt `opensearch-project/neural-search`) ; ici, les trois moteurs soumettent le même champ `rerank_texte`.
- Coût : un appel au modèle par requête, sur 50 documents. Chez moi, avec TEI sur GPU, environ 180 à 190 ms par requête (médiane) au lieu de 4 à 14 ms sans rerank, dans les trois moteurs ; sur CPU, plusieurs secondes (4,5 à 5 s dans l'étude comparative de l'auteur). Dans Elasticsearch, préférer un TEI externe au nœud ML du cluster, environ cent fois plus lent sur CPU selon la même étude.

**Pourquoi** : les deux jambes comparent la requête et le document chacun de son côté (mots ou vecteurs calculés séparément) ; le cross-encoder les lit ensemble et juge leur correspondance. Trop coûteux pour tout l'index, il est rentable sur une courte liste de candidats.

📸 `08-rerank.png`
- **Où** : le terminal.
- **Visible** : la commande `make evaluer` de l'étape et son tableau.
- **Montre** : le gain du rerank.

📸 `08-es-rerank.png`
- **Où** : la console de Kibana.
- **Visible** : la requête `text_similarity_reranker` et ses résultats (Madeleine en tête, avec un score proche de 2).
- **Montre** : la syntaxe d'Elasticsearch.

📸 `08-os-rerank-vide.png`
- **Où** : la console de Dashboards.
- **Visible** : la requête avec `"_source": ["titre"]` et ses scores tous égaux.
- **Montre** : le piège du `_source`.

**Mes notes** : section « Étape 8 ».

---

## Étape 9 : les pièges

**Objectif** : reproduire les erreurs silencieuses qui dégradent la qualité sans message d'erreur.

**À faire et à observer** (index `wikipedia-grand-m3-fr`, requêtes de l'étape 7)

1. **Solr, fenêtre de fusion** : retirer `"shards.rows": "50"`. Chaque sous-requête ne rend alors que `start + rows` documents (10), quel que soit `topK` : plusieurs documents valent 1/61 = 0,0164, comme s'ils n'étaient que dans une liste. `shards.rows` (Solr 10.1, SOLR-18290) fixe la fenêtre.
2. **Solr, score faux** : demander `"fields": ["id", "score"]` seulement. Les scores sont ceux d'une jambe (0,9 ou 5 environ), pas le score RRF ; `maxScore` reste juste. Bug SOLR-18676, ouvert le 20 novembre 2026, sans correctif publié : demander au moins un autre champ stocké.
3. **Elasticsearch, licence** : en licence `basic`, `rrf`, `linear`, `text_similarity_reranker` et l'API d'inférence sont refusés (`current license is non-compliant`, code 403). La recherche kNN reste gratuite. Pour revenir en `basic` : `POST _license/start_basic?acknowledge=true`.
4. **Elasticsearch, fenêtre par défaut** : sans `rank_window_size`, la fenêtre du `rrf` vaut 10, quelle que soit la `size` : chaque jambe ne fournit que 10 documents à la fusion. Avec une `size` de 20 sans `rank_window_size`, la requête est refusée (`[rrf] requires [rank_window_size: 10] be greater than or equal to [size: 20]`).
5. **Elasticsearch, requête `semantic`** : sur un champ `semantic_text`, elle ne fournit que `size` candidats à la fusion, quelle que soit la fenêtre ; une requête `knn` avec `k` explicite en fournit `k`. Reproduction avec l'index `wikipedia-semantique` du parcours 1 :
```
POST wikipedia-semantique/_search?filter_path=hits.total
{ "size": 10, "retriever": { "rrf": { "retrievers": [
    { "standard": { "query": { "match_none": {} } } },
    { "standard": { "query": { "semantic": { "field": "contenu", "query": "fromage à pâte molle" } } } } ],
  "rank_window_size": 50 } } }

POST wikipedia-semantique/_search?filter_path=hits.total
{ "size": 10, "retriever": { "rrf": { "retrievers": [
    { "standard": { "query": { "match_none": {} } } },
    { "standard": { "query": { "knn": { "field": "contenu", "k": 50,
        "query_vector_builder": { "text_embedding": { "model_text": "fromage à pâte molle" } } } } } } ],
  "rank_window_size": 50 } } }
```
   `hits.total` : 10 avec `semantic`, 50 avec `knn`. (Pour recréer l'index : `PUT wikipedia-semantique` avec un champ `contenu` de type `semantic_text` et `"inference_id": ".multilingual-e5-small-elasticsearch"`, puis `POST _reindex` depuis `wikipedia` avec le script `ctx._source.contenu = ctx._source.remove('texte')`.)
6. **OpenSearch, `k` du `knn`** : un `knn` rend au plus `k` documents par shard, quelle que soit la fenêtre de fusion : `k` doit valoir au moins la fenêtre.
7. **OpenSearch, `_source` et rerank** : voir l'étape 8.
8. **Pagination** : avec une fenêtre de 50, Elasticsearch et OpenSearch rendent dix documents à `from` 40 et aucun à `from` 50 ; Solr en rend encore à `offset` 50, sa réserve de fusion grandissant avec la page. Pour une pagination cohérente : récupérer une fois la liste classée, puis la découper en pages dans l'application.

📸 `09-solr-score-faux.png`
- **Où** : le terminal.
- **Visible** : la réponse avec `fields` réduit à `id` et `score`.
- **Montre** : le bug SOLR-18676.

📸 `09-es-licence.png`
- **Où** : la console de Kibana, licence `basic`.
- **Visible** : une requête `rrf` et l'erreur 403.
- **Montre** : le coût de licence d'Elasticsearch.

**Mes notes** : section « Étape 9 ».

---

## Étape 10 : bilan

**Objectif** : préparer l'avis du praticien et le tableau de synthèse.

```bash
make evaluer CONFIGS="rrf-base bm25-fr rrf-fr-m3 lin-fr-m3-50-50 rrf-fr-m3-rerank"
```

Chez moi, la progression (nDCG@10, Elasticsearch) : 0,748 (hybride de départ) → 0,774 (BM25 en analyse française seul) → 0,797 (RRF, analyse française, bge-m3) → 0,816 (fusion linéaire) → 0,867 (rerank).

| | Solr 10.1 | Elasticsearch 9.5 | OpenSearch 3.10 |
|---|---|---|---|
| Meilleure configuration | RRF (`shards.rows`) + rerank applicatif | `linear` ou `rrf` + `text_similarity_reranker` | `hybrid` (mode fusion) + processeur `rerank` |
| nDCG@10 | 0,867 | 0,867 | 0,867 |
| Fusion linéaire | non | oui | oui |
| Rerank natif | non : code applicatif | oui, vers un service d'inférence | oui, connecteur ml-commons |
| Licence | aucune | Enterprise (`rrf`, `linear`, rerank, inférence) | aucune |

Noter, pour chaque moteur : ce qu'il fait nativement et gratuitement, ce qu'il a fallu écrire, les pièges rencontrés, et ce que je conseillerais à un client qui veut la meilleure qualité.

**Mes notes** : section « Étape 10 ».

---

## Remettre le laboratoire à zéro

`make reset` supprime les index des trois moteurs ; `make reset-moteur MOTEUR=elasticsearch` ne remet à zéro qu'Elasticsearch (et retrouve un essai de licence).
