# terraform/ — déploiement conteneurisé sur la VM Vagrant

Déploie l'application (`api/` + `data/`) sur la VM Debian 13 créée par le
`Vagrantfile` de la racine : transfert du code et du `docker-compose.yml`,
construction des images, démarrage des conteneurs (**interface React/nginx +
API + PostgreSQL/pgvector + Ollama**), migrations Alembic, ingestion de `data/`,
téléchargement du modèle local `phi4-mini`, puis vérification de `GET /health` et
de l'interface.

Terraform **ne crée pas** la VM (c'est `vagrant up`) et ne construit pas l'image
en local : le build se fait **sur la VM**, par Docker.

## Prérequis

```bash
vagrant up --provider vmware_desktop   # à la racine du dépôt
```

La VM doit avoir Docker, et le compte `vagrant` être membre du groupe `docker`
(aucun `sudo` n'est alors nécessaire pour builder et lancer les conteneurs).

La clé privée SSH est celle que Vagrant génère dans
`.vagrant/machines/default/vmware_desktop/private_key` (dossier gitignoré).

## Déployer

La clé Gemini est lue dans le `.env` de la **racine** du dépôt (gitignoré) :
rien à exporter au préalable.

```bash
cd terraform
terraform init
terraform apply
```

Pour un CI sans `.env` local, `TF_VAR_gemini_api_key` reste possible et
prioritaire :

```bash
export TF_VAR_gemini_api_key="..."
terraform apply
```

Sans clé du tout, l'apply fonctionne quand même : le conteneur démarre et
`/chat` répond `503` jusqu'à ce qu'une clé soit fournie. Le provisioner affiche
en fin de déploiement `cle gemini: presente dans le conteneur`, ou un
`attention: GEMINI_API_KEY vide` (valeur jamais affichée).

L'interface est ensuite sur **http://192.168.194.20:8000/** et l'API derrière
`http://192.168.194.20:8000/health` (nginx relaie `/health`, `/chat`, `/tickets`
et `/triage`). La base PostgreSQL n'écoute que sur la boucle locale de la VM
(`127.0.0.1:5432`) ; l'API n'a aucun port publié et n'est joignable que par le
réseau compose.

## Redéployer après une modification

`terraform apply` compare l'empreinte de `api/`, de `data/`, du `Dockerfile`,
du `docker-compose.yml`, du `.dockerignore` et du provisioner lui-même. Toute
modification déclenche un nouveau déploiement, donc les évolutions futures
suivent le même chemin :

```bash
# après avoir modifié api/, data/ ou le provisioner
terraform apply
```

Cas particuliers :

- **Changement de clé API seul** : modifier le `.env` racine suffit, `terraform
  apply` redéploie (l'empreinte du `.env` généré fait partie des déclencheurs,
  seule cette empreinte entre dans l'état — jamais la clé).
- **VM recréée** (`vagrant destroy` puis `up`) : même commande, la clé SSH ayant
  changé, le déclencheur se met à jour de lui-même.

## Ce qui est posé sur la VM

| Élément | Emplacement / nom |
|---|---|
| Contexte de build (code, données, Dockerfile) | `/opt/assistant-soc/api`, `/opt/assistant-soc/data` |
| Fichier compose | `/opt/assistant-soc/docker-compose.yml` |
| Fichier d'environnement (0600) | `/opt/assistant-soc/.env` |
| Interface React (build multi-étapes) | `frontend/` → image `assistant-soc-web:local` |
| Conteneur web (nginx) | `assistant-soc-web`, publie `8000 → 80` |
| Conteneur API | `assistant-soc-api` (image `assistant-soc-api:local`, aucun port publié) |
| Conteneur base | `assistant-soc-db` (image `pgvector/pgvector:pg17`) |
| Données PostgreSQL | volume `assistant-soc_pgdata` |
| Conteneur modèle | `assistant-soc-ollama` (image `ollama/ollama`) |
| Modèles téléchargés | volume `assistant-soc_ollama-models` |
| Réseau compose | `assistant-soc_default` |

Le conteneur tourne sous le compte non privilégié `app` (uid 10001), publie le
port `8000` de la VM, possède un `healthcheck` et redémarre sauf arrêt explicite
(`restart: unless-stopped`). Les fichiers de `data/` sont **cuits dans l'image**
puis **ingérés en base** à chaque déploiement : les modifier impose un rebuild,
ce que `terraform apply` fait automatiquement.

## Base de données (PostgreSQL + pgvector)

Le service `db` utilise l'image `pgvector/pgvector:pg17` (extension `vector`
prête) et n'expose aucun port : seule l'API l'atteint, par le nom `db` sur le
réseau compose. Ses données vivent dans le volume `pgdata`, donc un
redéploiement ne les recrée pas.

Réglages mémoire volontairement modestes (la VM a 4 Go, partagés avec Ollama) :
`shared_buffers=256MB`, `max_connections=20`, `work_mem=8MB`.

À chaque `terraform apply`, le provisioner attend `pg_isready`, applique le
schéma puis recharge les données :

```bash
docker compose exec api /app/api/.venv/bin/alembic upgrade head
docker compose exec api /app/api/.venv/bin/python ingest.py
```

Les deux commandes sont idempotentes. `ingest.py` charge `data/*.json` (tickets),
`data/cve.json` s'il existe, et découpe `data/runbooks/**/*.md` en morceaux
prêts pour les embeddings. Un échec d'ingestion (aucun ticket en base) fait
échouer le déploiement.

Le mot de passe est **généré par Terraform** (ressource `random_password`, 32
caractères alphanumériques) : il n'est jamais écrit dans le dépôt, seulement
dans l'état local et dans le `.env` de la VM (`0600`). Le changer imposerait de
recréer le volume PostgreSQL (le rôle garde son mot de passe initial).

Le provisioner supprime aussi, au passage, l'ancien déploiement systemd
(`assistant-soc.service`, compte `assistant` et son arborescence) qui occupait
le port 8000.

## Modèle local (Ollama)

Le compose lance un second conteneur, `ollama`, sans port publié : l'API l'atteint
par son nom sur le réseau Docker (`OLLAMA_HOST=http://ollama:11434`). Les modèles
vivent dans le volume `ollama-models`, donc un redéploiement ne les retélécharge
pas.

Le provisioner attend que le service réponde puis lance
`docker compose exec ollama ollama pull phi4-mini` (3 tentatives), et échoue si le
modèle n'est pas présent à la fin. C'est **`phi4-mini`** (3,8 B) et non `phi4`
(14 B) : la VM a 4 Go de RAM, or le 14 B en réclame une dizaine, et
`api/llm/clients.py` appelle déjà `phi4-mini` (`OLLAMA_MODEL`). Le nom est donc
fixé aux deux endroits : le changer ici impose de le changer dans le code.

Sur CPU, le premier appel charge le modèle (compter quelques dizaines de
secondes, `OLLAMA_TIMEOUT` vaut 300 s).

```bash
docker compose exec ollama ollama list          # modèles présents
docker compose exec ollama ollama run phi4-mini # essai en direct
docker compose logs --tail=40 ollama
```

## DNS de la VM

Le provisioner fixe le résolveur à **`8.8.8.8`** (variable `vm_dns`) dans
`/etc/resolv.conf`, `/etc/resolv.conf.head` (pour survivre au renouvellement
DHCP) et `/etc/docker/daemon.json` (pour les conteneurs), puis redémarre Docker
si l'un des trois a changé.

C'est indispensable : le résolveur de la passerelle VMware (`192.168.194.2`)
répond à une requête AAAA par un enregistrement A. glibc s'en accommode (curl
fonctionne), mais le résolveur Go du daemon Docker le traite comme une erreur —
`failed to resolve source metadata for docker.io/library/python:3.13-slim:
lookup registry-1.docker.io ... no such host`.

## Secrets

Rien de sensible n'est dans ce dossier ni dans Git :

- la clé API est lue dans le `.env` de la racine (gitignoré), sauf si
  `TF_VAR_gemini_api_key` la fournit (variable `sensitive`) ; le provisioner
  l'écrit dans `/opt/assistant-soc/.env` sur la VM, en `0600`, d'où compose la
  transmet au conteneur via `env_file` ;
- `.env` est exclu du contexte Docker par `.dockerignore` : la clé n'entre jamais
  dans une image ;
- le mot de passe PostgreSQL est généré par Terraform et conservé dans l'état :
  il apparaît dans `/opt/assistant-soc/.env` (0600) et dans `DATABASE_URL`, mais
  jamais dans le dépôt ;
- la clé SSH est celle de Vagrant, sous `.vagrant/`, gitignoré ;
- `terraform.tfstate` contient l'état (donc des valeurs sensibles, dont ce mot de
  passe) : il est gitignoré lui aussi. Ne jamais le publier ; pour un usage à
  plusieurs, décommenter un backend distant dans `versions.tf`.

## Variables

| Variable | Défaut | Rôle |
|---|---|---|
| `vm_ip` | `192.168.194.20` | IP de la VM (celle du `Vagrantfile`) |
| `vm_user` | `vagrant` | Compte SSH de déploiement (groupe `docker`) |
| `ssh_private_key_path` | `../.vagrant/machines/default/vmware_desktop/private_key` | Clé SSH |
| `env_file_path` | `../.env` | Fichier de secrets lu (le `.env` racine) |
| `vm_dns` | `8.8.8.8` | Résolveur fixé sur la VM et pour les conteneurs |
| `app_port` | `8000` | Port publié par le conteneur |
| `remote_dir` | `/opt/assistant-soc` | Racine du déploiement |
| `app_legacy_user` | `assistant` | Compte de l'ancien déploiement, supprimé |
| `ollama_host` | `http://ollama:11434` | URL d'Ollama vue par le conteneur API (service compose) ; vide = pas de modèle local |
| `gemini_api_key` | *(aucun)* | Clé Gemini, sensible ; sinon lue dans `.env` racine |

Surcharges locales : copier `terraform.tfvars.example` en `terraform.tfvars`
(gitignoré).

## Piloter l'application à la main sur la VM

```bash
cd /opt/assistant-soc
docker compose ps                # état et santé
docker compose up -d --build     # reconstruire + démarrer
docker compose logs -f api       # suivre les logs
docker compose exec ollama ollama list   # modèles téléchargés
docker compose exec db psql -U assistant_soc -d assistant_soc   # base
docker compose exec api /app/api/.venv/bin/alembic upgrade head # migrations
docker compose exec api /app/api/.venv/bin/python ingest.py      # ingestion
docker compose down              # arrêter et supprimer les conteneurs
```
