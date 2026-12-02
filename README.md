# search-vector-lab

Laboratoire de recherche vectorielle, hybride et RAG : Apache Solr, Elasticsearch et OpenSearch côte à côte, avec des modèles servis hors des moteurs par [Text Embeddings Inference](https://github.com/huggingface/text-embeddings-inference) (embeddings E5-small et bge-m3, cross-encoder bge-reranker-v2-m3), un jeu de données en français tiré de Wikipédia et un jeu de jugements de pertinence pour mesurer la qualité.

Il accompagne une série d'articles du blog d'[Eolya](https://www.eolya.fr/). Chaque article a son parcours pas à pas dans `parcours/` et un tag dans ce dépôt, aux versions des moteurs de sa date de publication.

| Parcours | Article | Tag |
|---|---|---|
| [01 : la recherche vectorielle](parcours/01-recherche-vectorielle.md) | Recherche vectorielle avec Solr, Elasticsearch et OpenSearch : les bases | `article-01` |
| [02 : la meilleure recherche hybride possible](parcours/02-recherche-hybride.md) | Recherche hybride avec Solr, Elasticsearch et OpenSearch : obtenir les meilleurs résultats | `article-02` |

## Prérequis

- Docker avec Docker Compose, `make` et `curl`. Rien d'autre sur l'hôte : les scripts Python tournent dans un conteneur (`make help`). Un éditeur de texte et, au choix, Postman suffisent pour le reste.
- Environ 12 Go de mémoire libre ; une vingtaine de plus pour faire tourner bge-m3 et le cross-encoder sur CPU (parcours 2), sauf à utiliser un serveur TEI distant (`TEI_M3_URL`, `TEI_RERANK_URL` dans `.env`, voir `env.sample`).
- `vm.max_map_count` à 262144 au moins (Elasticsearch et OpenSearch), sur l'hôte Docker.

## Démarrage

```bash
make up        # démarre la stack
make status    # vérifie que chaque service répond
make help      # toutes les commandes : stack, indexation, recherche, remise à zéro
```

| Service | Adresse |
|---|---|
| Solr | http://localhost:8983/solr/ |
| Elasticsearch | http://localhost:9200 |
| Kibana | http://localhost:5601 |
| OpenSearch | http://localhost:9201 |
| OpenSearch Dashboards | http://localhost:5602 |
| TEI (E5-small) | http://localhost:8088 |
| TEI (bge-m3), si local | http://localhost:8089 |
| TEI (cross-encoder), si local | http://localhost:8087 |

La sécurité des moteurs est désactivée : ce laboratoire est réservé à un usage local.

Si un autre Kibana a déjà servi sur `localhost:5601`, utiliser un profil de navigateur dédié : la console Dev Tools garde son contenu par adresse dans le navigateur. Les ports 9200 et 5601 sont aussi ceux d'une installation Elasticsearch classique. Si une autre stack les publie, l'arrêter avant `make up`, ou publier le laboratoire sur d'autres ports : `cp env.sample .env` choisit des ports libres à côté d'une stack qui occupe les ports par défaut (Solr 18983, Elasticsearch 19200, Kibana 15601, OpenSearch 19201, Dashboards 15602). Le fichier `.env` (ignoré par Git) est lu par `make` et par `docker compose` ; une variable passée à `make` (ex : `make up PORT_SOLR=28983`) l'emporte. Les commandes des parcours utilisent alors ces ports.

## Contenu

- `Makefile` : commandes du laboratoire (`make help`).
- `docker-compose.yml` : les services, aux versions du dernier parcours ;
- `env.sample` : ports publiés hors des ports par défaut et serveurs TEI distants, à copier en `.env`.
- `outils/` : scripts Python, lancés dans un conteneur (`docker compose run --rm outils python outils/<script>.py`).
  - `telecharger_wikipedia.py` : construit les jeux de données Wikipédia (`make wikipedia`, `make wikipedia-grand`) ;
  - `modeles.py` : les modèles servis par TEI (adresses, préfixes, dimensions) ;
  - `vectoriser.py` : calcule les embeddings avec TEI (E5-small ou bge-m3) ;
  - `creer_index.py` : crée les index du parcours 2 (analyse standard ou française, dimension du modèle) ;
  - `indexer.py` : envoie les documents dans un moteur ;
  - `vecteur_requete.py` : affiche le vecteur d'une requête ;
  - `comparer.py` : même recherche kNN sur les trois moteurs, côte à côte ;
  - `hybride.py` : même recherche hybride RRF sur les trois moteurs, avec le rang de chaque document dans les deux jambes et le score attendu ;
  - `configurer_rerank.py` : branche Elasticsearch et OpenSearch sur le cross-encoder ;
  - `evaluer.py` : nDCG@10 et rappel de configurations de recherche sur les trois moteurs, d'après le jeu de jugements ;
  - `importer_crawl.py` : convertit un corpus crawlé par Elastic Open Crawler au format du laboratoire (voir ci-dessous).
- `donnees/wikipedia-fr.jsonl` : introductions de 909 articles de Wikipédia en français, sur six thèmes ([licence](donnees/LICENCE-DONNEES.md)) : le jeu du parcours 1.
- `donnees/wikipedia-fr-grand.jsonl` : le grand jeu du parcours 2, 3 700 introductions sur les mêmes thèmes (dont les 909 précédentes), même licence.
- `donnees/jugements-wikipedia.jsonl` : 50 requêtes et la pertinence (0, 1 ou 2) des documents du grand jeu remontés par les configurations du parcours 2 (`make evaluer`, `make pool-jugements`).
- `parcours/` : les parcours pas à pas.

## Utiliser un autre corpus

`outils/importer_crawl.py` convertit la sortie d'[Elastic Open Crawler](https://github.com/elastic/crawler) (un dossier de fichiers JSON, une liste de documents par fichier) en `donnees/crawl-<dossier>.jsonl`. Il tourne dans le conteneur d'outils, qui monte le dossier du crawl en lecture seule :

```bash
make importer-crawl DOSSIER=<dossier du crawl> THEME=<nom> [MAX=N]
make vectoriser FICHIER=donnees/crawl-<dossier>.jsonl
make indexer MOTEUR=elasticsearch FICHIER=donnees/crawl-<dossier>-vecteurs.jsonl INDEX=<index>
```

L'index doit exister, avec les mêmes champs que `wikipedia` (étape 3 du parcours 1) et un champ `date` de type date. Les fichiers `donnees/crawl-*.jsonl` ne sont pas versionnés : un site crawlé n'est généralement pas sous licence libre. Seuls les 512 premiers tokens de chaque document sont vectorisés (limite d'E5) ; découper les documents longs en passages fera l'objet d'un parcours ultérieur.
