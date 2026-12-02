# Parcours 2 : la recherche hybride et RRF avec Solr, Elasticsearch et OpenSearch

Versions : Solr 10.1.0, Elasticsearch et Kibana 9.4.1, OpenSearch et OpenSearch Dashboards 3.10.0, Text Embeddings Inference (TEI) 1.9.2 avec le modèle `intfloat/multilingual-e5-small`.

## Objectif final

Ce parcours a deux buts :

1. **Comprendre la recherche hybride** en la pratiquant sur les trois moteurs : combiner une recherche lexicale (BM25) et une recherche vectorielle (kNN), et voir ce que la fusion RRF fait des deux listes.
2. **Produire un article** de blog à partir de ce qu'on a fait, observé et capturé.

### L'article visé

- **Titre** : « Recherche hybride avec Solr, Elasticsearch et OpenSearch : RRF et ses pièges ».
- **Publication** : blog d'[Eolya](https://www.eolya.fr/), daté du 24 novembre 2026, aux versions ci-dessus. C'est le deuxième article de la série ; il suppose les bases du [parcours 1](01-recherche-vectorielle.md).
- **Lecteurs** : architectes, développeurs et administrateurs qui exploitent ou choisissent un moteur de recherche.
- **Promesse** : mettre en œuvre la même recherche hybride sur les trois moteurs, comprendre le calcul RRF, et connaître les pièges qui faussent le résultat sans erreur visible.
- **Plan** : celui des étapes du parcours.
  1. Le laboratoire aux versions de l'article.
  2. Pourquoi l'hybride.
  3. Le principe du RRF.
  4. Solr 10.1 : la Combined Query, et le piège du score.
  5. Elasticsearch : le retriever `rrf`, la licence, et le piège de la requête `semantic`.
  6. OpenSearch : la requête `hybrid`, le mode fusion de la 3.10 et les search pipelines.
  7. La fenêtre de fusion, un même réglage sous trois noms.
  8. Améliorer la jambe lexicale (aperçu).
  9. Paginer un résultat hybride.
  10. Avis du praticien et tableau de synthèse.
- **Constats d'es-labs** : l'article cite aussi l'étude comparative d'es-labs, menée sur un autre corpus avec les mêmes versions des moteurs (document `etude-comparative-ecarts-moteurs.md`, sections §8, §9, §18, §20, §22). Ce parcours en reproduit les points principaux sur le jeu Wikipédia.
- **Hors périmètre** : rerank par cross-encoder après la fusion (article 5), découpage en passages, quantification.
- **Matière de l'article** : les notes de `notes/02-recherche-hybride.md`, les captures de `captures/`, les requêtes de ce parcours et le bilan de l'étape 10. Le texte renvoie à ce dépôt, au tag `article-02`.

## Mode d'emploi

Le parcours se suit dans l'ordre ; compter deux heures. Chaque étape donne :
- **Objectif** : ce qu'on apprend ;
- **À faire** : commandes ou requêtes à lancer ;
- **À observer** : ce qu'il faut regarder dans les réponses ;
- **Pourquoi** : l'explication ;
- 📸 les copies d'écran à prendre, enregistrées dans `captures/` sous le nom indiqué, fenêtre du navigateur à 1600 × 1000 comme au parcours 1 ;
- **Mes notes** : la section du fichier de notes où consigner ce qu'on a vu (`make notes PARCOURS=02` crée le fichier).

Les requêtes Elasticsearch se lancent dans la console de Kibana, celles d'OpenSearch dans la console de Dashboards, celles de Solr dans le terminal. Comme au parcours 1, le vecteur de la requête se prépare avec `make vecteur` et se place dans la variable `vecteur` de la console de Kibana ; dans Dashboards, il se colle à la place de `[ …coller le vecteur… ]`.

---

## Étape 1 : mettre le laboratoire aux versions de l'article

**Objectif** : repartir d'un laboratoire propre, aux versions du 24 novembre 2026.

**À faire**
Le lecteur de l'article se place sur le tag `article-02` (`git checkout article-02`) ; le tag `article-01` garde les versions du parcours 1.
```bash
make reset     # les index du parcours 1 sont recréés plus bas
make up
make status
```
Puis recréer les index `wikipedia` : étape 3 du [parcours 1](01-recherche-vectorielle.md#étape-3--déclarer-un-champ-vectoriel-dans-chaque-moteur) (collection Solr et ses champs, `PUT wikipedia` dans Kibana et dans Dashboards), puis :
```bash
make outils
make vectoriser      # inutile si donnees/wikipedia-fr-vecteurs.jsonl existe déjà
make indexer-tous
```
Vérifier les versions :
```bash
curl -s localhost:9200 | grep number
curl -s localhost:9201 | grep number
curl -s "localhost:8983/solr/admin/info/system?wt=json" | grep -o '"solr-spec-version":"[^"]*"'
```

**Si une autre stack occupe les ports par défaut** (par exemple es-labs) : soit l'arrêter, soit copier `env.sample` en `.env` avant `make up` (`cp env.sample .env`), qui publie le laboratoire sur des ports libres (Solr 18983, Elasticsearch 19200, Kibana 15601, OpenSearch 19201, Dashboards 15602, TEI 8088), et remplacer les ports dans les commandes de ce parcours.

**À observer** : `9.4.1`, `3.10.0`, `10.1.0`.

**Mes notes** : section « Étape 1 ».

---

## Étape 2 : pourquoi l'hybride

**Objectif** : voir sur des exemples ce que la recherche lexicale et la recherche vectorielle font bien, et mal.

**À faire**
```bash
make hybride Q="AOC Banon"
make hybride Q="gâteau des rois mangé à l'Épiphanie"
make hybride Q="Pérail"
```
`make hybride` lance la même recherche hybride sur les trois moteurs (détails à l'étape 3). Pour cette étape, ne regarder que les colonnes `lex` et `vec` : le rang du document dans la jambe lexicale (BM25) et dans la jambe vectorielle (kNN).

Pour voir les deux listes elles-mêmes, dans Kibana :
```
POST wikipedia/_search?filter_path=hits.hits._score,hits.hits._source
{ "size": 5, "_source": ["titre"],
  "query": { "multi_match": { "query": "AOC Banon", "fields": ["titre", "texte"] } } }

POST wikipedia/_search?filter_path=hits.hits._score,hits.hits._source
{ "size": 5, "_source": ["titre"],
  "knn": { "field": "vecteur", "query_vector": "${vecteur}", "k": 5, "num_candidates": 100 } }
```
(variable `vecteur` : `make -s vecteur Q="AOC Banon" > /tmp/v.json`).

**À observer** (chez moi, Elasticsearch)
- « AOC Banon » : BM25 trouve le Banon, le Pélardon, la liste des AOC laitières. Le kNN trouve le Banon en premier, puis des documents sans rapport (une personne, des exoplanètes) : un sigle et un nom propre portent peu de sens pour le modèle.
- « gâteau des rois mangé à l'Épiphanie » : le kNN place la galette des rois en tête et reste dans les gâteaux ; BM25 remonte aussi un château, pour le mot « rois ».
- « Pérail » : un seul document contient le mot ; le kNN rend quand même k documents, dont des sans-rapport. L'hybride les garde : la fusion ne sait pas qu'un document est hors sujet, elle ne voit que des rangs.

**Pourquoi** : la recherche lexicale est précise sur les mots rares, les noms propres et les codes ; la recherche vectorielle comprend les reformulations, mais rend toujours k voisins, pertinents ou non. L'hybride vise le meilleur des deux.

📸 `02-banon.png`
- **Où** : le terminal, après `clear`.
- **Visible** : `make hybride Q="AOC Banon"` et le bloc Elasticsearch de la sortie (rangs `lex` et `vec` de chaque document).
- **Montre** : un document fort dans une jambe et absent de l'autre.

**Mes notes** : section « Étape 2 ».

---

## Étape 3 : le principe du RRF

**Objectif** : comprendre le calcul de la fusion, et pourquoi il n'utilise pas les scores.

**À faire**
```bash
make hybride Q="fromage à pâte molle"
```

**À observer**
- La colonne `score` est le score rendu par le moteur ; la colonne `attendu` est la somme de `1 / (60 + rang)` sur les deux jambes, calculée par l'outil. Elles sont égales : chaque moteur applique bien le RRF.
- Un document au rang 1 d'une seule jambe vaut 1/61 ≈ 0,0164 ; un document au rang 4 des deux jambes vaut 2/64 ≈ 0,0313 et passe devant. Le RRF récompense l'accord entre les deux listes.
- Les **jambes lexicales diffèrent** entre Solr et les deux autres : « Fromage à pâte fraîche » est 1er partout, mais Livarot est 2e dans Solr et 4e dans Elasticsearch. Analyse du texte (`text_general` dans Solr, `standard` ailleurs) et requête multi-champs (`edismax`, `multi_match`) ne sont pas les mêmes. Les jambes vectorielles, elles, sont identiques dans les trois moteurs sur ce jeu.
- Elasticsearch et OpenSearch donnent le même classement, aux scores près dans OpenSearch pour Coulommiers et Langres (voir étape 6).

**Pourquoi** : RRF (*Reciprocal Rank Fusion*) additionne `1 / (k + rang)` sur chaque liste où le document apparaît. Les scores BM25 (sans borne) et les similarités cosinus (entre 0 et 1) ne sont pas comparables ; les rangs le sont. La constante `k` (60 par défaut dans les trois moteurs) amortit l'écart entre les premiers rangs.

📸 `03-rrf-calcul.png`
- **Où** : le terminal, après `clear`.
- **Visible** : `make hybride Q="fromage à pâte molle"` et le bloc Solr ou Elasticsearch, avec les colonnes `score`, `attendu`, `lex`, `vec`.
- **Montre** : le score RRF se recalcule à la main à partir des rangs.

**Mes notes** : section « Étape 3 ».

---

## Étape 4 : Solr 10.1, la Combined Query

**Objectif** : écrire une requête hybride dans Solr, et rencontrer ses deux pièges.

**À faire**

1. Déclarer le composant et le handler `/hybrid` (absents de la configuration `_default`) :
```bash
curl -s localhost:8983/solr/wikipedia/config -H 'Content-Type: application/json' -d '{
  "add-searchcomponent": {"name":"combined_query", "class":"solr.CombinedQueryComponent"},
  "add-requesthandler": {"name":"/hybrid", "class":"solr.CombinedQuerySearchHandler"}}'
```

2. La requête hybride : deux sous-requêtes nommées, combinées par RRF.
```bash
make -s vecteur Q="fromage à pâte molle" > /tmp/v.json
curl -s localhost:8983/solr/wikipedia/hybrid -H 'Content-Type: application/json' -d '{
  "queries": {
    "lexical":   {"edismax": {"query": "fromage à pâte molle", "qf": "titre texte"}},
    "vectoriel": {"knn": {"f": "vecteur", "topK": 50, "query": "'"$(cat /tmp/v.json)"'"}}},
  "limit": 10, "fields": ["id", "titre", "score"],
  "params": {"combiner": true, "combiner.query": ["lexical", "vectoriel"],
             "combiner.algorithm": "rrf", "combiner.rrf.k": "60"}}'
```

3. **Premier piège, la fenêtre** : comparer avec `make hybride Q="fromage à pâte molle"`. Les scores de Solr ne sont pas les mêmes : plusieurs documents valent 1/61 = 0,01639, comme s'ils n'étaient que dans une liste. Ajouter `"shards.rows": "50"` dans `params` et relancer.

4. **Second piège, le score** : relancer la requête de départ avec `"fields": ["id", "score"]` seulement.

5. Essayer une combinaison linéaire : `"combiner.algorithm": "linear"`.

**À observer**
- Sans `shards.rows`, chaque sous-requête ne rend que `start + rows` documents, ici 10 : la fusion ne porte que sur deux top 10, même si `topK` vaut 50. Avec `shards.rows` à 50, le classement change (Fromage à pâte fraîche, Époisses et Munster remontent) et rejoint celui de `make hybride`. Autre solution : demander `limit` 50 et ne garder que les 10 premiers.
- Avec `fields` réduit à `id` et `score`, les scores n'ont plus rien de RRF (des valeurs autour de 0,94 ou de 5 : le score cosinus ou BM25 d'une des jambes) ; `maxScore` reste juste. C'est un bug connu (SOLR-18676, ouvert le 20 novembre 2026, sans correctif publié) : la recherche se fait en une seule passe, sans la phase qui remplace le score. Contournement : demander au moins un autre champ stocké.
- `linear` est refusé : `Unknown Combining algorithm: linear`. Solr 10.1 ne propose que `rrf`.

**Pourquoi** : `/hybrid` force une recherche distribuée, même sur un seul shard ; la fusion se fait sur le nœud coordinateur, à partir de ce que chaque shard a rendu. D'où l'importance de `shards.rows` (ajouté en 10.1, SOLR-18290), qui fixe le nombre de candidats par sous-requête. La Combined Query est absente de Solr 10.0.0 (parcours 1) : il n'y avait que la combinaison booléenne ou le rerank.

📸 `04-solr-hybrid.png`
- **Où** : le terminal, après `clear`.
- **Visible** : la commande `curl` de la requête hybride (le terminal montre `$(cat /tmp/v.json)`, pas le vecteur) et la liste des dix documents avec leurs scores.
- **Montre** : la syntaxe de la Combined Query.

📸 `04-solr-fenetre.png`
- **Où** : le terminal.
- **Visible** : les deux listes, sans puis avec `shards.rows`, l'une au-dessus de l'autre (filtrer avec `| grep -E '"titre"|"score"'` si besoin).
- **Montre** : la fenêtre de fusion change le résultat.

📸 `04-solr-score-faux.png`
- **Où** : le terminal.
- **Visible** : la réponse avec `fields` réduit à `id` et `score` : des scores autour de 0,94 et de 5, et `maxScore` à 0,0317.
- **Montre** : le bug SOLR-18676.

**Mes notes** : section « Étape 4 ».

---

## Étape 5 : Elasticsearch, le retriever `rrf`

**Objectif** : écrire la même requête dans Elasticsearch, voir ce que coûte la licence, et rencontrer le piège de la requête `semantic`.

**À faire**

1. Le retriever `rrf`, licence `basic` (variable `vecteur` de la console : « fromage à pâte molle ») :
```
GET _license

POST wikipedia/_search?filter_path=hits.hits._score,hits.hits._source,error.reason
{
  "size": 10, "_source": ["titre"],
  "retriever": { "rrf": {
    "retrievers": [
      { "standard": { "query": { "multi_match": { "query": "fromage à pâte molle", "fields": ["titre", "texte"] } } } },
      { "knn": { "field": "vecteur", "query_vector": "${vecteur}", "k": 50, "num_candidates": 100 } }
    ],
    "rank_window_size": 50, "rank_constant": 60 } }
}
```
2. Activer l'essai de 30 jours (`POST _license/start_trial?acknowledge=true`), puis relancer.
3. En contrepoint, le retriever `linear`, avec normalisation et poids :
```
POST wikipedia/_search?filter_path=hits.hits._score,hits.hits._source
{
  "size": 10, "_source": ["titre"],
  "retriever": { "linear": {
    "retrievers": [
      { "retriever": { "standard": { "query": { "multi_match": { "query": "fromage à pâte molle", "fields": ["titre", "texte"] } } } },
        "weight": 0.3, "normalizer": "minmax" },
      { "retriever": { "knn": { "field": "vecteur", "query_vector": "${vecteur}", "k": 50, "num_candidates": 100 } },
        "weight": 0.7, "normalizer": "minmax" }
    ],
    "rank_window_size": 50 } }
}
```
4. **Le piège de la requête `semantic`** : il faut l'index `wikipedia-semantique` de l'[étape 7 du parcours 1](01-recherche-vectorielle.md#elasticsearch--semantic_text), rempli avec les 909 documents. Le plus simple : le recréer, puis le remplir à partir de `wikipedia` (une à deux minutes, le modèle E5 tourne dans le nœud) :
```
PUT wikipedia-semantique
{ "mappings": { "properties": {
    "titre": { "type": "text" },
    "contenu": { "type": "semantic_text", "inference_id": ".multilingual-e5-small-elasticsearch" } } } }

POST _reindex?wait_for_completion=true
{ "source": { "index": "wikipedia", "_source": ["titre", "texte"] },
  "dest": { "index": "wikipedia-semantique" },
  "script": { "source": "ctx._source.contenu = ctx._source.remove('texte')" } }
```
Puis compter les candidats que la jambe sémantique fournit à la fusion, en neutralisant la jambe lexicale (`match_none`) :
```
POST wikipedia-semantique/_search?filter_path=hits.total
{
  "size": 10,
  "retriever": { "rrf": {
    "retrievers": [
      { "standard": { "query": { "match_none": {} } } },
      { "standard": { "query": { "semantic": { "field": "contenu", "query": "fromage à pâte molle" } } } }
    ],
    "rank_window_size": 50 } }
}

POST wikipedia-semantique/_search?filter_path=hits.total
{
  "size": 10,
  "retriever": { "rrf": {
    "retrievers": [
      { "standard": { "query": { "match_none": {} } } },
      { "standard": { "query": { "knn": { "field": "contenu", "k": 50,
          "query_vector_builder": { "text_embedding": { "model_text": "fromage à pâte molle" } } } } } }
    ],
    "rank_window_size": 50 } }
}
```

**À observer**
- En licence `basic`, le `rrf` est refusé : `current license is non-compliant for [Reciprocal Rank Fusion (RRF)]` (403). La recherche kNN et `dense_vector` restent gratuites ; le RRF, `linear` et l'API d'inférence demandent une licence Enterprise (grille des souscriptions d'Elastic).
- Avec l'essai : le même classement que `make hybride`, aux mêmes scores.
- `linear` donne un autre classement (Époisses en tête) : il combine des scores normalisés entre 0 et 1, pondérés ; le résultat dépend des poids. OpenSearch donne exactement les mêmes scores avec la même normalisation (étape 6).
- Requête `semantic` : `hits.total` vaut 10, la `size` de la requête, et non 50 : la jambe sémantique n'apporte que 10 candidats à la fusion, quelle que soit la fenêtre. Avec `knn` et `k` à 50 : 50. Sans `rrf`, les deux requêtes donnent le même classement et les mêmes scores à `k` égal.

**Pourquoi** : la requête `semantic` règle son kNN sur la `size` de la requête, pas sur la fenêtre du retriever parent. Elle est plus simple à écrire mais masque le nombre de candidats ; la documentation la qualifie de « legacy » et le forum d'Elastic conseille la requête vectorielle explicite dès qu'il faut régler ce nombre. Constat d'es-labs (§20), reproduit ici.

📸 `05-es-licence-rrf.png`
- **Où** : la console de Kibana, licence `basic`.
- **Visible** : la requête `rrf` à gauche ; à droite, l'erreur 403 et `Reciprocal Rank Fusion (RRF)`.
- **Montre** : le RRF d'Elasticsearch demande une licence payante.

📸 `05-es-rrf.png`
- **Où** : la console de Kibana, après l'essai.
- **Visible** : la requête `rrf` et les dix `_score` et `titre`.
- **Montre** : la syntaxe du retriever `rrf`.

📸 `05-es-semantic-fenetre.png`
- **Où** : la console de Kibana.
- **Visible** : les deux requêtes de comptage l'une sous l'autre à gauche ; la réponse de la seconde à droite (`"value": 50`). Prendre aussi la réponse de la première (`"value": 10`), en une seconde capture `05-es-semantic-fenetre-2.png` si elle n'entre pas.
- **Montre** : la requête `semantic` prive la fusion de candidats.

**Mes notes** : section « Étape 5 ».

---

## Étape 6 : OpenSearch, la requête `hybrid`

**Objectif** : écrire la même requête dans OpenSearch, de deux façons : le mode fusion de la 3.10 et la search pipeline.

**À faire** (Dashboards ; vecteur de « fromage à pâte molle » collé dans les deux `knn`)

1. Le **mode fusion**, nouveau en 3.10 : la fusion se décrit dans la requête, sans pipeline.
```
POST wikipedia/_search?filter_path=hits.hits._score,hits.hits._source
{
  "size": 10, "_source": ["titre"],
  "query": { "hybrid": {
    "fusion": { "window_size": 50, "combination": { "technique": "rrf", "rank_constant": 60 } },
    "queries": [
      { "multi_match": { "query": "fromage à pâte molle", "fields": ["titre", "texte"] } },
      { "knn": { "vecteur": { "vector": [ …coller le vecteur… ], "k": 50 } } }
    ] } }
}
```
2. La **search pipeline**, la façon disponible depuis les versions 2.x :
```
PUT _search/pipeline/rrf
{ "phase_results_processors": [
    { "score-ranker-processor": { "combination": { "technique": "rrf", "rank_constant": 60 } } } ] }

POST wikipedia/_search?search_pipeline=rrf&filter_path=hits.hits._score,hits.hits._source
{
  "size": 10, "_source": ["titre"],
  "query": { "hybrid": {
    "pagination_depth": 50,
    "queries": [
      { "multi_match": { "query": "fromage à pâte molle", "fields": ["titre", "texte"] } },
      { "knn": { "vecteur": { "vector": [ …coller le vecteur… ], "k": 50 } } }
    ] } }
}
```
3. En contrepoint, une combinaison linéaire en mode fusion :
```
POST wikipedia/_search?filter_path=hits.hits._score,hits.hits._source
{
  "size": 10, "_source": ["titre"],
  "query": { "hybrid": {
    "weights": [0.3, 0.7],
    "fusion": { "window_size": 50,
                "normalization": { "technique": "min_max" },
                "combination": { "technique": "arithmetic_mean" } },
    "queries": [
      { "multi_match": { "query": "fromage à pâte molle", "fields": ["titre", "texte"] } },
      { "knn": { "vecteur": { "vector": [ …coller le vecteur… ], "k": 50 } } }
    ] } }
}
```

**À observer**
- Tout est gratuit, sans licence.
- La pipeline donne exactement le classement et les scores d'Elasticsearch.
- Le mode fusion donne le même classement, mais Coulommiers et Langres n'ont pas tout à fait les mêmes scores : ils ont le même score BM25 (5,0032), et l'ordre entre ex æquo n'est pas le même dans la jambe lexicale du mode fusion (rangs 10 et 11 inversés). À score égal, le rang, donc le score RRF, peut varier.
- La combinaison linéaire donne les mêmes scores qu'Elasticsearch avec `linear` et `minmax` (0,94263 pour Époisses).
- Dans les deux écritures, le `k` du `knn` doit valoir au moins la fenêtre : un `knn` rend au plus `k` documents par shard, quelle que soit la fenêtre.

**Pourquoi** : la search pipeline sépare la requête (les sous-requêtes) de la fusion (le processeur) ; le mode fusion de la 3.10 met tout dans la requête, comme Elasticsearch, et son `window_size` (100 par défaut) remplace `pagination_depth`. À vérifier pour l'article dans la documentation 3.10 : statut du mode fusion (expérimental ou non) et équivalence exacte avec la pipeline.

📸 `06-os-fusion.png`
- **Où** : la console de Dashboards.
- **Visible** : la requête en mode fusion (vecteur replié) et les dix scores et titres.
- **Montre** : la syntaxe du mode fusion.

📸 `06-os-pipeline.png`
- **Où** : la console de Dashboards.
- **Visible** : `PUT _search/pipeline/rrf` et la requête avec `search_pipeline=rrf`, et sa réponse.
- **Montre** : la fusion déclarée à part, dans une pipeline.

**Mes notes** : section « Étape 6 ».

---

## Étape 7 : la fenêtre de fusion, un même réglage sous trois noms

**Objectif** : voir comment la fenêtre change le résultat, et la nommer dans chaque moteur.

**À faire**
```bash
make hybride Q="fromage à pâte molle" FENETRE=10
make hybride Q="fromage à pâte molle" FENETRE=50
make hybride Q="fromage à pâte molle" FENETRE=200
```

**À observer**
- Avec une fenêtre de 10, des documents n'ont plus qu'une jambe (`–` dans `lex` ou `vec`) et reculent : Époisses, 1er du kNN, tombe au 5e rang, et Pérail, absent du kNN, entre dans le top 10. Entre 50 et 200, le top 10 ne bouge pas sur ce petit jeu.
- **Les valeurs par défaut ne sont pas les mêmes** : sans `rank_window_size`, Elasticsearch prend la `size` de la requête (10) et rend exactement le résultat de `FENETRE=10` ; OpenSearch en mode fusion prend une fenêtre de 100, mais un `knn` sans `k` suffisant plafonne la jambe vectorielle ; Solr prend `start + rows`. À vérifier soi-même dans Kibana : retirer `rank_window_size` de la requête de l'étape 5 et mettre `k` à 10.
- Le même réglage s'écrit :

| | Solr 10.1 | Elasticsearch 9.4 | OpenSearch 3.10 |
|---|---|---|---|
| Fusion RRF | `/hybrid`, `combiner.algorithm=rrf` | retriever `rrf` | requête `hybrid` + mode fusion ou `score-ranker-processor` |
| Constante | `combiner.rrf.k` (60) | `rank_constant` (60) | `rank_constant` (60) |
| Fenêtre | `shards.rows` ; sinon `start + rows` | `rank_window_size` (10 par défaut) | `fusion.window_size` (100) ou `pagination_depth` |
| Plafond de la jambe vectorielle | `topK` | `k` | `k` |
| Combinaison linéaire | non | retriever `linear` | normalisation + combinaison |
| Licence | aucune | Enterprise | aucune |

**Pourquoi** : RRF ne fusionne que ce que chaque jambe lui donne. Une fenêtre trop petite écarte des documents bien classés dans une seule liste ; une fenêtre plus grande coûte plus de calcul. Dans es-labs (§8), la fusion se comporte de façon comparable dans les trois moteurs une fois la fenêtre alignée ; les écarts restants viennent de la jambe sémantique.

📸 `07-fenetre.png`
- **Où** : le terminal.
- **Visible** : le bloc Elasticsearch de `FENETRE=10` et celui de `FENETRE=50`, l'un au-dessus de l'autre.
- **Montre** : l'effet de la fenêtre.

**Mes notes** : section « Étape 7 ».

---

## Étape 8 : améliorer la jambe lexicale (aperçu)

**Objectif** : retenir que la fusion ne vaut que ce que valent ses deux listes.

**À observer**, sans nouvelle manipulation
- À l'étape 3, les jambes lexicales de Solr et d'Elasticsearch ne classaient pas les fromages dans le même ordre, et le résultat hybride en dépendait.
- Les leviers, à développer dans un article dédié : analyse française et synonymes (pondérés), boost par un signal numérique (`RankField` de Solr, `rank_feature` d'Elasticsearch et d'OpenSearch), choix des champs et de leurs poids.

**Mes notes** : section « Étape 8 ».

---

## Étape 9 : paginer un résultat hybride

**Objectif** : voir ce qui se passe au-delà de la fenêtre.

**À faire** : page 5 puis page 6 de dix résultats, fenêtre 50.
- Elasticsearch : ajouter `"from": 40`, puis `"from": 50`, à la requête `rrf` de l'étape 5.
- OpenSearch : ajouter `"from": 40`, puis `"from": 50`, à la requête en mode fusion de l'étape 6.
- Solr : ajouter `"offset": 40`, puis `"offset": 50`, à la requête de l'étape 4 avec `"shards.rows": "50"`.

**À observer**
- Elasticsearch et OpenSearch rendent dix documents à `from` 40, **aucun** à `from` 50 : au-delà de la fenêtre, il n'y a plus de rang fusionné.
- Solr rend encore dix documents à `offset` 50 : chaque sous-requête rend au moins `start + rows` documents, la réserve de fusion grandit avec la page. Jamais de page vide, mais le classement peut bouger d'une page à l'autre.

**Pourquoi** : deux familles s'opposent, fenêtre fixe (Elasticsearch, OpenSearch) et fenêtre élargie à la demande (Solr). Pour une pagination cohérente, es-labs récupère une fois la liste classée (par exemple 100 documents) et la découpe en pages dans l'application (§22).

**Mes notes** : section « Étape 9 ».

---

## Étape 10 : bilan

**Objectif** : préparer l'avis du praticien et le tableau de synthèse.

Reprendre le tableau de l'étape 7 et noter, pour chaque moteur :
- ce qu'il fait nativement et gratuitement ;
- les pièges rencontrés (Solr : fenêtre et score ; Elasticsearch : licence et requête `semantic` ; OpenSearch : `k` du `knn` et ex æquo) ;
- ce que je conseillerais à un client qui démarre une recherche hybride.

**Mes notes** : section « Étape 10 ».

---

## Remettre le laboratoire à zéro

`make reset` supprime les index des trois moteurs ; `make reset-moteur MOTEUR=elasticsearch` ne remet à zéro qu'Elasticsearch (et retrouve un essai de licence).
