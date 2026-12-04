# DocAgent — Le Conservateur d’Open Space

Module **ch2** du Musée de l’Humanité : explorer 2006–2046, dialoguer avec un guide sourcé, découvrir une langue futuriste et préparer l’évolution de son métier. Interface française, responsive, avec thèmes clair/sombre et charte Open Space. Adapté de [tweylib/AI-projects](https://github.com/tweylib/AI-projects).

## Méthode multi-agents

**LangGraph orchestre des agents spécialisés**, pouvant partager le même modèle configuré, et des contrôles déterministes.

| Composant | Rôle |
| --- | --- |
| **Routeur** | Respecte la route explicite ; sinon choisit le RAG en présence de documents, ou classe la demande entre rédaction directe et recherche web. |
| **LLM direct** | Rédige, explique et simplifie en français, sans prétendre avoir consulté des sources. |
| **Archiviste / RAG** | Retrouve les passages pertinents, filtrés par période et pièce sélectionnée dans le musée. |
| **Éclaireur / Web** | Recherche avec Tavily. Dans le musée, conserve les publications datées de la période, au plus tard en 2026 ; aucun appel pour une période entièrement future. |
| **Conservateur** | Produit la réponse du musée à partir des passages et fournit des citations structurées. |
| **Réviseur** | Propose des corrections de français et signale incohérences ou informations manquantes. |
| **Vérification** | Dans le musée et l’atelier, contrôle schémas, citations et modifications ; écarte les éléments invalides. Une citation localisée ne certifie pas un fait. |

Parcours du musée : **Archiviste ou Éclaireur → Conservateur → vérification → parler 2046**. L’utilisateur y choisit archives ou web. Le chat générique conserve les trois agents d’origine et son routeur automatique ; la relecture possède un graphe distinct.

## Architecture visuelle

**Vue d’ensemble.** Une interface, une orchestration et trois outils partagés. Traits pleins : parcours du visiteur ; pointillés : outils mobilisés selon la fonctionnalité. Cliquez sur un schéma pour l’agrandir.

[![Vue simplifiée de DocAgent : interface, orchestration, outils et résultats](docs/architecture-overview.svg)](docs/architecture-overview.svg)

**Interaction des agents.** Le musée suit le choix archives/web du visiteur ; le chat générique conserve le routeur et les trois agents d’origine.

[![Graphes des agents du musée et du chat générique](docs/architecture-agents.svg)](docs/architecture-agents.svg)

Versions Mermaid modifiables : [vue d’ensemble](docs/architecture-overview.mmd) · [agents](docs/architecture-agents.mmd). SQLite reçoit les analyses et décisions, pas les CV/projections. Le MCP prévu n’est pas encore connecté.

## RAG, filtre temporel et cylindre

La base [knowledge/exploits_humanite_2006_2046.md](knowledge/exploits_humanite_2006_2046.md) fournit **75 entrées** : 50 repères historiques et 25 futurs possibles, répartis entre Technologies, Santé, Énergie, Transport et Société. Provenance, identifiants, dates et statut sont conservés ; les corrections éditoriales sont visibles.

Le RAG actuel est **lexical, insensible aux accents**, avec jusqu’à cinq archives par question. Aucun embedding n’est téléchargé au démarrage ; un vectorstore compatible Chroma reste injectable dans le chat générique.

Le filtre **Du / Au** utilise `start_year` et `year`, bornes inclusives entre **2006 et 2046**. Les intervalles sont retenus s’ils recoupent la période ; modifier celle-ci réinitialise la conversation. Le cylindre 3D permet de parcourir les années par glissement, toucher, flèches, curseur ou clavier, sans appel IA ni changement de la période du guide.

Une année future vide peut recevoir un **amorçage possible** ou un **prolongement possible** depuis un horizon « Vers… » situé à ±1 an. Ces interprétations sont séparées des sources, sans modification historique ni propagation récursive ; les archives propres à l’année restent prioritaires.

`MUSEUM_ARCHIVE` remplace la base par le Markdown national ou un JSON `Corpus`. Le lecteur Markdown attend cinq domaines de 10 + 5 entrées ; le JSON accepte des quiz facultatifs. L’ancien `knowledge/future-fiction.json` sert de fixture.

## Langue du futur

Deux versions : **Français clair** et **Parler 2046**, réécriture radicale de la syntaxe, du rythme et du vocabulaire, avec oralité, codes du web, néologismes et glossaire. [knowledge/french-2046.json](knowledge/french-2046.json) contient règles, exemples et références contemporaines, notamment Le Robert. C’est une **fiction linguistique**.

Les contrôles portent sur nombres, négations, incertitude, longueur et similarité textuelle, sans garantir une équivalence sémantique complète. Une seule reprise est permise ; en cas d’échec ou de quota, le français clair reste disponible. La variante existe aussi pour le bilan métier et le texte approuvé.

## Projection de métier depuis le CV

CV **TXT/MD/PDF texte** ou profil manuel → consentement → extraction de métier, compétences et intérêts avec citations vérifiées → correction et confirmation par le visiteur.

**La projection s’appuie sur le RAG du musée, notamment sa base de connaissances des futurs possibles, et sur le profil confirmé.** Pour **2027–2046**, elle décrit tâches et outils susceptibles d’évoluer, compétences humaines utiles et actions concrètes, avec hypothèses et sources. Elle ne calcule ni chômage individuel, ni salaire, ni probabilité d’emploi. Export Markdown/JSON et parler 2046 disponibles.

E-mails et téléphones sont masqués avant extraction, sans anonymisation complète. CV, profils et projections ne sont pas enregistrés automatiquement ; le fournisseur reçoit les données consenties.

Si la projection IA échoue, le **mode secours** affiche un message prédéfini sélectionné uniquement par le métier confirmé, sans appel IA supplémentaire. Il est signalé comme général, sans analyse du CV, source RAG, variante 2046 ni export de projection. Les autres informations du profil et l’année ne changent pas ce message. L’API renvoie alors `kind=role_fallback` avec `role`, `content` et `notice`.

## Relecture, données et limites

L’atelier compare un document ou souvenir à des références : **accepter, écarter ou annuler** chaque proposition. Le mode « autre futur » préserve les inventions. Les passages ambigus, citations absentes et corrections modifiant des nombres sont rejetés ; une reprise complémentaire est possible.

L’original reste immuable. **SQLite** conserve analyses et décisions avec révisions/transactions ; conflits et chevauchements renvoient `409`. Exports **TXT/MD/JSON**, fiches d’exposition et deux registres linguistiques. Une décision nouvelle invalide la variante 2046 ; la réponse à une clarification ne déclenche pas encore de réanalyse automatique.

Limites : **5 Mo**, PDF texte de **50 pages**, sans OCR ; **30 000 caractères** par analyse, **12 000** par souvenir, **18 000** pour l’extraction CV, **5 000** pour la réécriture 2046.

## Démo en ligne

[**Essayer DocAgent**](https://docagent-59bl.onrender.com/) · [CV fictif de démonstration](docs/profil-demo.md)

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/tweylib/DocAgent)

Déploiement préparé dans [render.yaml](render.yaml) : service Python **Free**, HTTPS, clés Groq/Tavily saisies uniquement dans Render. [Guide pas à pas et vérification](docs/DEPLOYMENT.md) · [CV fictif pour essayer](docs/profil-demo.md).

Le plan gratuit se met en veille après 15 minutes ; SQLite est temporaire. Les quotas des API restent applicables. Le bouton crée votre instance : le lien public de la démo est attribué par Render après déploiement.

## Installation

**Python 3.11+** (vérifié avec 3.13). Stack : FastAPI/Uvicorn, LangGraph, Pydantic, HTTPX, SQLite, pypdf ; frontend HTML/CSS/JavaScript sans framework.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -c requirements-lock.txt
```

Créer `.env` à côté de `main.py` :

```dotenv
LLM_PROVIDER=groq
LLM_MODEL=openai/gpt-oss-120b
LLM_API_KEY=votre_cle_groq
TAVILY_API_KEY=votre_cle_tavily
```

Lancer avec `.\.venv\Scripts\python.exe main.py`. Musée : http://127.0.0.1:8000 ; atelier : `/review` ; **API et schémas des requêtes : `/docs`** ; statut : `/api/health`. Relancer après changement de configuration ou de corpus.

Autres fournisseurs : `gemini`, `grok`, `compatible` avec `LLM_BASE_URL`. `demo` permet la navigation et l’exemple fixe de relecture ; les générations réelles exigent une API. Sur Groq GPT-OSS 20B/120B, la structure JSON est demandée par schéma strict. Si Groq rejette cette génération, une reprise en JSON mode est validée par Pydantic. Ce repli et la correction de format partagent une seule tentative supplémentaire ; tous les contrôles de contenu sont conservés. Les autres modèles utilisent JSON mode. Certains incidents transitoires autorisent un seul nouvel essai ; les quotas restent explicites, sans répétition automatique.

## API et organisation

| Fonction | Principaux points d’entrée |
| --- | --- |
| Archives / chat | `GET /api/museum/exhibits`, `GET /api/museum/exhibits/{id}`, `POST /api/museum/chat`, `POST /api/chat` |
| CV / métier | `POST /api/roles/extract`, `POST /api/roles/project` |
| Import / relecture | `POST /api/import`, `POST /api/analyses`, `POST /api/museum/memories`, `PATCH /api/analyses/{id}/issues/{issue_id}` |
| Langue / exports | `POST /api/language/2046`, `POST /api/analyses/{id}/future-language`, `GET /api/analyses/{id}/export`, `GET /api/museum/cards/{id}` |

Le musée distingue `entries`, `context_entries`, `year_contexts` ; `context_year` précise l’interprétation sélectionnée. Les citations gardent texte et date d’origine. Les champs `future_*` contiennent variante, glossaire, références et erreurs. Routes du chat générique : `auto`, `direct_llm`, `vectorstore_rag`, `web_search`.

Code : [agents/](agents/) (routeur et agents d’origine), [docagent/](docagent/) (graphes, API, stockage, corpus et contrôles), [ui/](ui/) (interface), [knowledge/](knowledge/) (bases), [tests/](tests/).

## Vérification et intégration

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt -c requirements-lock.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe tests/browser_museum.py
.\.venv\Scripts\python.exe tests/browser_roles.py
.\.venv\Scripts\python.exe tests/browser_national.py
```

Les scripts navigateur nécessitent Microsoft Edge et utilisent des réponses simulées sans appels API : relecture/export, CV, filtres, contextes voisins, cylindre, gestes tactiles et clavier.

Prototype **mono-utilisateur sans authentification** : l’intégration publique doit ajouter autorisations, conservation et limites de requêtes. Analyses : `data/docagent.sqlite3`. Clés côté serveur, `.env` ignoré par Git, traçage LangSmith désactivé dans les routes applicatives. Les textes nécessaires vont au fournisseur IA ; les recherches vont à Tavily.

DocAgent reste ch2, sans attribution du code ch1 ni ouverture de la porte. **Le MCP prévu n’est pas connecté** : le corpus est local, exposé par HTTP. Son remplacement devra préserver identifiants, périodes, statuts et provenance.
