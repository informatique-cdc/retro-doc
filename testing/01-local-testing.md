# Retro-Doc : lancer en local

## Ce qui tourne où

| Service | En local ? | Comment |
|---|---|---|
| MongoDB | ✅ | Conteneur Docker |
| Gotenberg (export PDF) | ✅ | Conteneur Docker (`backend/docker-compose.yaml`) |
| Blob Storage + stockage du worker | ✅ | Azurite (émulateur), avec un petit correctif de code |
| Connexion Microsoft (Entra ID) | ✅ contournée | Mode debug du backend + un proxy local pour le front |
| LLM (Mistral) | ❌ | Il faut une clé API |
| Embeddings + Azure AI Search | ❌ | Il faut des ressources Azure (Azure OpenAI + AI Search) |

**Ordre de lancement : Docker → Azurite → Worker → Backend → Front.**
Chaque application se lance depuis son propre dossier, car son `.env` est lu depuis le dossier courant.

## 0. Première installation : configurer les `.env

### 0.1 Générer un secret JWT

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Copie la valeur affichée dans `JWT_SECRET`.

### 0.2 `backend/.env` : valeurs pour l'infrastructure locale

Modifie ou ajoute ces lignes :

| Variable | Valeur locale | Pourquoi |
|---|---|---|
| `MONGODB_CONNECTION_STR` | `mongodb://localhost:27017` | Le conteneur Mongo local |
| `BLOB_STORAGE_ACCOUNT_URL` | `http://127.0.0.1:10000/devstoreaccount1` | L'adresse du Blob Azurite (obligatoire dans la config) |
| `BLOB_STORAGE_CONNECTION_STRING` | la chaîne Azurite ci-dessous | **À ajouter**, elle n'est pas dans l'exemple. Elle permet de se connecter à Azurite avec une clé plutôt qu'avec un login Azure. |
| `JWT_SECRET` | le secret généré  | Signe les tokens internes de l'application |
| `OIDC_AUDIENCE` | `debug` | Obligatoire au démarrage, inutilisé en mode debug |
| `OIDC_JWKS_URL` | `http://localhost/unused` | Même chose : il faut juste une valeur |
| `DURABLE_FUNCTIONS_BASE_URL` | `http://localhost:7071` | L'adresse du worker |
| `GOTENBERG_BASE_URL` | `http://localhost:3000` | L'adresse de Gotenberg (export PDF) |
| `APP_DEBUG` / `APP_AUTH_DEBUG` | `True` / `True` | Déjà dans l'exemple. Ils activent le faux utilisateur « John Doe » à la place d'Entra ID. |

La chaîne Azurite, à copier telle quelle dans les **deux** `.env` :

```env
BLOB_STORAGE_CONNECTION_STRING="DefaultEndpointsProtocol=http;AccountName=devstoreaccount1;AccountKey=Eby8vdM02xNOcqFlqUwJPLlmEtlCDXJ1OUzFT50uSRZ6IFsuFq2UVErCz4I6tq/K1SZFPTOtr/KBHBeksoGMGw==;BlobEndpoint=http://127.0.0.1:10000/devstoreaccount1;"
```

C'est la clé publique d'Azurite, identique pour tout le monde : ce n'est pas un secret.

### 0.3 `worker/.env` : valeurs pour l'infrastructure locale

| Variable | Valeur locale |
|---|---|
| `MONGODB_CONNECTION_STR` | `mongodb://localhost:27017` |
| `BLOB_STORAGE_ACCOUNT_URL` | `http://127.0.0.1:10000/devstoreaccount1`. Attention à ne pas oublier `/devstoreaccount1`. |
| `BLOB_STORAGE_CONNECTION_STRING` | la même chaîne Azurite que dans le backend (**à ajouter**) |

### 0.4 Ressources Azure (dans les deux `.env`) : à demander à l'équipe

Ces services ne peuvent pas tourner en local. Demande à l'équipe les valeurs de l'environnement de dev :

| Variables | Service | Utilisé par |
|---|---|---|
| `CHAT_MODEL_BASE_URL`, `CHAT_MODEL_API_KEY` (+ `CHAT_MODEL_NAME`, `CHAT_MODEL_PROVIDER`) | LLM Mistral | Backend : chatbot et deep analysis. Worker : génération de la documentation. |
| `AZURE_AI_SEARCH_ENDPOINT`, `AZURE_AI_SEARCH_API_KEY`, `AZURE_AI_SEARCH_INDEX_NAME` | Azure AI Search | Le worker indexe, le backend interroge (RAG) |
| `EMBEDDING_MODEL_ENDPOINT`, `EMBEDDING_MODEL_API_KEY` (+ `EMBEDDING_MODEL_NAME`) | Azure OpenAI (embeddings) | Backend et worker |

> Le backend et le worker doivent avoir **les mêmes valeurs** pour Mongo, le Blob, AI Search (même index) et les embeddings. Le worker écrit, le backend lit.
>
> En cas d'erreur de version d'API sur les embeddings, ajoute `OPENAI_API_VERSION=2024-10-21` dans les deux `.env`.

### 0.5 Installer les dépendances

```bash
cd backend
uv sync # venv Python du backend

cd worker
uv sync # venv Python du worker

cd frontend
npm install # dépendances du front
```

## 1. MongoDB et Gotenberg (Docker)

```bash
docker run -d --name retro-mongo -p 27017:27017 mongo:7
# relancer : docker start retro-mongo
```
- **Ce que ça fait** : télécharge l'image MongoDB 7 et la démarre en arrière-plan (`-d`). Le conteneur s'appelle `retro-mongo`, et son port est exposé sur `localhost:27017`.
- **Pourquoi** : c'est la base de données de l'application. Elle stocke les dépôts, les fichiers, les graphes AST/CFG/DFG, les documentations, l'état des analyses et l'historique du chatbot. En production, c'est Cosmos DB.
- **Les fois suivantes** : `docker start retro-mongo`. Relancer `docker run` échouerait, car le nom est déjà pris.

```bash
cd backend
docker compose up -d
```
- **Ce que ça fait** : démarre les services décrits dans `docker-compose.yaml`, ici Gotenberg sur le port 3000.
- **Pourquoi** : Gotenberg convertit du HTML en PDF pour l'export des deep analyses. Sans lui, seul l'export PDF échoue.

## 2. Terminal 1 : Azurite

```bash
cd worker
npx azurite --skipApiVersionCheck --location .azurite-data
```
- **Ce que ça fait** : lance l'émulateur Azure Storage. Il ouvre Blob (port 10000), Queue (10001) et Table (10002).
  - `--skipApiVersionCheck` : accepte les SDK Azure plus récents qu'Azurite.
  - `--location` : enregistre les données dans `worker/.azurite-data`, pour qu'elles survivent à un redémarrage.
- **Pourquoi** :
  - **Blob** : le backend y dépose le code uploadé, le worker l'y relit.
  - **Queue et Table** : Durable Functions y garde l'état de ses orchestrations.
- Ce terminal reste occupé. **À démarrer avant le worker et le backend.**

## 3. Créer le conteneur Blob (une seule fois)

Avec Azurite démarré :
```bash
cd backend
uv run python -c "from azure.storage.blob import BlobServiceClient as B; from app.core.config import settings as s; B.from_connection_string(s.BLOB_STORAGE_CONNECTION_STRING.get_secret_value()).create_container(s.BLOB_STORAGE_CONTAINER_NAME)"
```
- **Ce que ça fait** : avec le Python du backend, lit `backend/.env`, se connecte à Azurite et crée le conteneur `retro-doc-backend`.
- **Pourquoi** : le code ne crée jamais ce conteneur. Sans lui, le premier upload échoue (`ContainerNotFound`).
- **Une seule fois** : le conteneur est conservé dans `.azurite-data`. Relancer la commande donne `ResourceExistsError`, sans gravité.

## 4. Terminal 2 : Worker (port 7071)

```bash
cd worker
source .venv/Scripts/activate # PowerShell : .venv\Scripts\Activate.ps1
func start
```
- **Ce que ça fait** :
  - `source .venv/Scripts/activate` active le venv du worker.
  - `func start` démarre le runtime Azure Functions avec `host.json`, `local.settings.json` et `function_app.py`.
- **Pourquoi** : c'est le moteur d'analyse (extraction du code, AST, CFG, DFG, documentation par le LLM, indexation dans AI Search). Le backend l'appelle sur `http://localhost:7071`.
- Le venv est **indispensable** : `func` utilise le Python du `PATH`, et seul celui du venv a les dépendances.

## 5. Terminal 3 : Backend (port 8000)

```bash
cd backend
uv run uvicorn app.main:app --host localhost --port 8000
```
- **Ce que ça fait** :
  - `uv run` utilise le venv du backend.
  - `uvicorn` lance le serveur web sur l'application FastAPI définie dans `app/main.py`, accessible seulement depuis ton PC.
  - Au démarrage, il se connecte à Azurite et à MongoDB.
- **Pourquoi** : c'est l'API centrale. Elle gère l'authentification (simulée en local), l'upload du code, le déclenchement du worker, les graphes, le chatbot et la deep analysis.
- Astuce : ajoute `--reload` pour un redémarrage automatique quand tu modifies le code.

## 6. Terminal 4 : Front (port 4200)

```bash
cd frontend
npx ng serve --proxy-config proxy.conf.local.json
```
- **Ce que ça fait** : lance le serveur de développement Angular (rechargement automatique), avec le proxy local, qui :
  - redirige les appels `/api/...` vers `localhost:8000` ;
  - ajoute l'en-tête `Authorization: Bearer local-debug`.
- **Pourquoi** : en production, la connexion passe par Azure Easy Auth, qui n'existe pas en local. Le backend, en mode debug (`APP_DEBUG=True` et `APP_AUTH_DEBUG=True`), accepte ce token factice et crée un utilisateur fictif « John Doe ».

## Vérifier

| URL | Attendu |
|---|---|
| http://localhost:7071/api/healthz | Réponse JSON du worker |
| http://localhost:8000/docs | Swagger de l'API |
| **http://localhost:4200** | **L'application** |

## Arrêter

Fais `Ctrl+C` dans les 4 terminaux, puis :

```bash
cd backend && docker compose down
docker stop retro-mongo
```

## Adaptations locales, à ne pas utiliser en production

- **`BLOB_STORAGE_CONNECTION_STRING`**, dans `backend/.env` et `worker/.env` : le code d'origine se connecte au Blob avec un login Azure, ce qu'Azurite refuse en HTTP. Un petit correctif dans `app/core/config.py` et `app/core/blob_storage.py` (backend et worker) utilise cette chaîne de connexion si elle est définie. Sinon, le comportement d'origine est conservé. La clé `AccountKey` est la clé publique d'Azurite, identique pour tout le monde : ce n'est pas un secret.
- **`APP_AUTH_DEBUG=True` + `frontend/proxy.conf.local.json`** : contournent la connexion Microsoft.
