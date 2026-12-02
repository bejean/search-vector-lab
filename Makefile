# Makefile du laboratoire de recherche vectorielle
# Lancer `make` ou `make help` pour afficher l'aide générée par sections.

# Couleurs pour l'affichage
GREEN = \033[0;32m
YELLOW = \033[1;33m
RED = \033[0;31m
NC = \033[0m # No Color

DOCKER_COMPOSE = docker compose
OUTILS = $(DOCKER_COMPOSE) run --rm outils python
# Machine qui publie les ports (depuis un conteneur : HOTE=host.docker.internal)
HOTE ?= localhost
# Ports publiés : valeurs de .env s'il existe (cp env.sample .env, si une autre stack occupe les ports par défaut),
# ou de la ligne de commande (ex : make up PORT_SOLR=18983), sinon ports par défaut
-include .env
export PORT_SOLR ?= 8983
export PORT_ES ?= 9200
export PORT_KIBANA ?= 5601
export PORT_OS ?= 9201
export PORT_DASHBOARDS ?= 5602
export PORT_TEI ?= 8088
export PORT_TEI_M3 ?= 8089
export PORT_TEI_RERANK ?= 8087
# Serveurs TEI distants pour bge-m3 et le cross-encoder (sinon services locaux, profil tei-local)
export TEI_M3_URL TEI_RERANK_URL
PROFIL_TEI = $(if $(TEI_M3_URL),,--profile tei-local)
VOLUMES_MOTEURS = search-vector-lab_solr-data search-vector-lab_es-data search-vector-lab_os-data
VOLUME_solr = solr-data
VOLUME_elasticsearch = es-data
VOLUME_opensearch = os-data
INTERFACE_elasticsearch = kibana
INTERFACE_opensearch = opensearch-dashboards

.DEFAULT_GOAL := help
.PHONY: help up down restart ps logs status \
	outils wikipedia wikipedia-grand vectoriser indexer indexer-tous importer-crawl \
	creer-index rerank similarites vecteur comparer hybride evaluer pool-jugements reset reset-moteur reset-tout notes

help: ## Affiche cette aide
	@awk 'BEGIN {FS = ":.*?## "; printf "\n$(GREEN)Commandes disponibles:$(NC)\n"} \
		/^##@/ { printf "\n$(YELLOW)%s$(NC)\n", substr($$0, 5); next } \
		/^[a-zA-Z_-]+:.*?## / { printf "  $(GREEN)%-18s$(NC) %s\n", $$1, $$2 }' $(MAKEFILE_LIST)

##@ 🚀 Stack Docker
up: ## Démarre la stack (Solr, Elasticsearch, Kibana, OpenSearch, Dashboards, TEI ; bge-m3 et rerank locaux sans TEI_M3_URL)
	$(DOCKER_COMPOSE) $(PROFIL_TEI) up -d
	@echo "$(GREEN)✅ Stack démarrée ; Kibana et Dashboards répondent une à deux minutes plus tard (make status)$(NC)"

down: ## Arrête la stack (les données sont gardées)
	$(DOCKER_COMPOSE) --profile tei-local down

restart: ## Redémarre la stack, ou un service (ex : make restart SERVICE=opensearch)
	$(DOCKER_COMPOSE) restart $(SERVICE)

ps: ## Liste les services et leur état
	$(DOCKER_COMPOSE) ps

logs: ## Suit les journaux de la stack, ou d'un service (ex : make logs SERVICE=solr)
	$(DOCKER_COMPOSE) logs -f --tail=100 $(SERVICE)

status: ## Vérifie que chaque service répond (codes HTTP)
	@for s in "Solr|http://$(HOTE):$(PORT_SOLR)/solr/admin/info/system" \
		"Elasticsearch|http://$(HOTE):$(PORT_ES)" \
		"Kibana|http://$(HOTE):$(PORT_KIBANA)/api/status" \
		"OpenSearch|http://$(HOTE):$(PORT_OS)" \
		"Dashboards|http://$(HOTE):$(PORT_DASHBOARDS)/api/status" \
		"TEI|http://$(HOTE):$(PORT_TEI)/health" \
		"TEI bge-m3|$(or $(TEI_M3_URL),http://$(HOTE):$(PORT_TEI_M3))/health" \
		"TEI rerank|$(or $(TEI_RERANK_URL),http://$(HOTE):$(PORT_TEI_RERANK))/health"; do \
		nom=$${s%%|*}; url=$${s#*|}; \
		code=$$(curl -s -o /dev/null -w '%{http_code}' "$$url"); \
		if [ "$$code" = 200 ]; then printf "  $(GREEN)%-14s %s$(NC)\n" "$$nom" "$$code"; \
		else printf "  $(RED)%-14s %s$(NC)\n" "$$nom" "$$code"; fi; \
	done

##@ 📚 Données et indexation
outils: ## Construit l'image des outils Python
	$(DOCKER_COMPOSE) --profile outils build outils

wikipedia: ## Reconstruit le jeu de données Wikipédia du parcours 1 (plusieurs minutes, débit limité par Wikipédia)
	$(OUTILS) outils/telecharger_wikipedia.py

wikipedia-grand: ## Reconstruit le grand jeu du parcours 2 (environ une demi-heure)
	$(OUTILS) outils/telecharger_wikipedia.py --max-par-theme 2000 --profondeur 4 --sortie donnees/wikipedia-fr-grand.jsonl

vectoriser: ## Calcule les embeddings (ex : make vectoriser [FICHIER=donnees/crawl-x.jsonl] [MODELE=m3] ; défaut : Wikipédia, E5)
	$(OUTILS) outils/vectoriser.py $(FICHIER) $(if $(MODELE),--modele $(MODELE))

creer-index: ## Crée un index du parcours 2 (ex : make creer-index INDEX=wikipedia-m3-fr MODELE=m3 ANALYSE=fr [MOTEUR=tous])
	@if [ -z "$(INDEX)" ]; then echo "$(RED)❌ Usage : make creer-index INDEX=nom [MODELE=e5|m3] [ANALYSE=standard|fr] [MOTEUR=tous]$(NC)"; exit 1; fi
	$(OUTILS) outils/creer_index.py $(or $(MOTEUR),tous) $(INDEX) --modele $(or $(MODELE),e5) --analyse $(or $(ANALYSE),standard)

indexer: ## Indexe dans un moteur (ex : make indexer MOTEUR=solr [FICHIER=… INDEX=…])
	@if [ -z "$(MOTEUR)" ]; then \
		echo "$(RED)❌ Usage : make indexer MOTEUR=<solr|elasticsearch|opensearch> [FICHIER=donnees/…-vecteurs.jsonl INDEX=nom]$(NC)"; \
		exit 1; \
	fi
	$(OUTILS) outils/indexer.py $(MOTEUR) $(FICHIER) $(INDEX) $(if $(TEXTE_RERANK),--texte-rerank)

indexer-tous: ## Indexe dans les trois moteurs (défaut : Wikipédia, index wikipedia ; TEXTE_RERANK=1 : ajoute rerank_texte)
	$(OUTILS) outils/indexer.py solr $(FICHIER) $(INDEX) $(if $(TEXTE_RERANK),--texte-rerank)
	$(OUTILS) outils/indexer.py elasticsearch $(FICHIER) $(INDEX) $(if $(TEXTE_RERANK),--texte-rerank)
	$(OUTILS) outils/indexer.py opensearch $(FICHIER) $(INDEX) $(if $(TEXTE_RERANK),--texte-rerank)

rerank: ## Branche Elasticsearch (essai de licence requis) et OpenSearch sur le cross-encoder de TEI
	$(OUTILS) outils/configurer_rerank.py

importer-crawl: ## Importe un corpus crawlé (ex : make importer-crawl DOSSIER=… THEME=… [MAX=500])
	@if [ -z "$(DOSSIER)" ]; then \
		echo "$(RED)❌ Usage : make importer-crawl DOSSIER=<dossier du crawl> [THEME=nom] [MAX=N]$(NC)"; \
		exit 1; \
	fi
	$(DOCKER_COMPOSE) run --rm -v "$(abspath $(DOSSIER)):/crawl:ro" outils python outils/importer_crawl.py /crawl \
		--nom "$(notdir $(patsubst %/,%,$(DOSSIER)))" $(if $(THEME),--theme "$(THEME)") $(if $(MAX),--max $(MAX))

##@ 🔎 Recherche
similarites: ## Similarité cosinus entre textes via TEI (ex : make similarites T='"query: …" "passage: …"')
	@$(OUTILS) outils/similarites.py $(T)

vecteur: ## Vecteur d'une requête (ex : make -s vecteur Q="fromage" > /tmp/v.json ; LIGNES=1 : un nombre par ligne ; MODELE=m3)
	@if [ -z "$(Q)" ]; then echo "$(RED)❌ Usage : make vecteur Q=\"texte\" [LIGNES=1] [MODELE=m3]$(NC)" >&2; exit 1; fi
	@$(OUTILS) outils/vecteur_requete.py "$(Q)" $(if $(LIGNES),--lignes) $(if $(MODELE),--modele $(MODELE))

comparer: ## Même kNN sur les trois moteurs (ex : make comparer Q="fromage" [K=10] [THEME=vin])
	@if [ -z "$(Q)" ]; then echo "$(RED)❌ Usage : make comparer Q=\"texte\" [K=10] [THEME=nom]$(NC)"; exit 1; fi
	@$(OUTILS) outils/comparer.py "$(Q)" $(or $(K),10) $(THEME)

hybride: ## Même recherche hybride RRF sur les trois moteurs, scores expliqués (ex : make hybride Q="fromage" [K=10] [FENETRE=50] [INDEX=wikipedia-grand])
	@if [ -z "$(Q)" ]; then echo "$(RED)❌ Usage : make hybride Q=\"texte\" [K=10] [FENETRE=50]$(NC)"; exit 1; fi
	@$(OUTILS) outils/hybride.py "$(Q)" $(or $(K),10) $(or $(FENETRE),50) $(or $(INDEX),wikipedia)

evaluer: ## Mesure nDCG@10 et rappel de configurations sur les trois moteurs (ex : make evaluer [CONFIGS="bm25 rrf-base"] [MOTEURS=solr,opensearch])
	@$(OUTILS) outils/evaluer.py $(CONFIGS) $(if $(MOTEURS),--moteurs $(MOTEURS))

pool-jugements: ## Ajoute au jeu de jugements les documents non jugés des top 20 de toutes les configurations
	@$(OUTILS) outils/evaluer.py --pool

##@ 📝 Notes
PARCOURS ?= 01
NOTES_01 = 01-recherche-vectorielle
NOTES_02 = 02-recherche-hybride
notes: ## Crée le fichier de notes personnelles d'un parcours, s'il n'existe pas (ex : make notes PARCOURS=02 ; défaut : 01 ; notes/, ignoré par Git)
	@mkdir -p notes
	@if [ -e notes/$(NOTES_$(PARCOURS)).md ]; then echo "notes/$(NOTES_$(PARCOURS)).md existe déjà"; \
	else cp parcours/$(PARCOURS)-notes-modele.md notes/$(NOTES_$(PARCOURS)).md && echo "$(GREEN)✅ notes/$(NOTES_$(PARCOURS)).md créé$(NC)"; fi

##@ 🧹 Remise à zéro
reset: ## Arrête la stack et supprime les données des moteurs (garde le modèle de TEI)
	@printf "$(RED)⚠️  Supprimer les index, collections, modèles et licences des trois moteurs ? [o/N] $(NC)"; \
	read r; [ "$$r" = o ] || { echo "Abandon."; exit 1; }
	$(DOCKER_COMPOSE) down
	-docker volume rm $(VOLUMES_MOTEURS)
	@echo "$(GREEN)✅ Laboratoire remis à zéro (make up pour repartir)$(NC)"

reset-moteur: ## Supprime les données d'un seul moteur et le redémarre (ex : make reset-moteur MOTEUR=elasticsearch)
	@case "$(MOTEUR)" in solr|elasticsearch|opensearch) ;; \
		*) echo "$(RED)❌ Usage : make reset-moteur MOTEUR=<solr|elasticsearch|opensearch>$(NC)"; exit 1;; esac
	@printf "$(RED)⚠️  Supprimer les données de $(MOTEUR) (index, modèles, licence) ? [o/N] $(NC)"; \
	read r; [ "$$r" = o ] || { echo "Abandon."; exit 1; }
	$(DOCKER_COMPOSE) rm -sf $(MOTEUR)
	docker volume rm search-vector-lab_$(VOLUME_$(MOTEUR))
	$(DOCKER_COMPOSE) up -d $(MOTEUR)
	$(if $(INTERFACE_$(MOTEUR)),$(DOCKER_COMPOSE) restart $(INTERFACE_$(MOTEUR)))
	@echo "$(GREEN)✅ $(MOTEUR) remis à zéro ; recréer l'index (étape 3 du parcours), puis make indexer MOTEUR=$(MOTEUR)$(NC)"

reset-tout: ## Comme reset, et supprime aussi le modèle téléchargé par TEI
	@printf "$(RED)⚠️  Tout supprimer, y compris le cache du modèle de TEI ? [o/N] $(NC)"; \
	read r; [ "$$r" = o ] || { echo "Abandon."; exit 1; }
	$(DOCKER_COMPOSE) down -v
	@echo "$(GREEN)✅ Tous les volumes supprimés$(NC)"
