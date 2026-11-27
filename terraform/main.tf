# Déploiement conteneurisé de l'application sur la VM Vagrant.
#
# Terraform ne crée pas la VM (c'est `vagrant up`) : il pousse le code, le
# Dockerfile et le fichier compose sur la VM, puis lance `docker compose`.
# Le compte SSH de déploiement est membre du groupe `docker` : aucun sudo n'est
# nécessaire pour construire ni démarrer les conteneurs.
#
# Relancer `terraform apply` redéploie dès que api/, data/ ou la configuration
# change, ce qui couvre les évolutions futures de l'application.

data "archive_file" "api" {
  type        = "tar.gz"
  source_dir  = "${path.module}/../api"
  output_path = "${path.module}/build/api.tar.gz"

  # Le venv local (macOS) et les caches ne partent jamais sur la VM.
  excludes = [
    "**/__pycache__/**",
    "**/.venv/**",
    "**/.logs/**",
    "**/.pytest_cache/**",
    "**/*.pyc",
  ]
}

data "archive_file" "data" {
  type        = "tar.gz"
  source_dir  = "${path.module}/../data"
  output_path = "${path.module}/build/data.tar.gz"
}

data "archive_file" "frontend" {
  type        = "tar.gz"
  source_dir  = "${path.module}/../frontend"
  output_path = "${path.module}/build/frontend.tar.gz"

  # Le build se fait dans l'image (multi-étapes) ; ni dépendances locales ni
  # dist ne partent sur la VM.
  excludes = [
    "**/node_modules/**",
    "**/dist/**",
    "**/.vite/**",
    "**/*.log",
  ]
}

locals {
  # Secrets : le `.env` de la racine du dépôt est la seule source prévue (cf.
  # AGENTS.md). Il est gitignoré, donc jamais publié ; un CI sans fichier local
  # peut à la place fournir TF_VAR_gemini_api_key, qui reste prioritaire.
  contenu_env_racine = try(file("${path.module}/${var.env_file_path}"), "")
  env_racine = {
    for m in try(regexall("(?m)^(?P<cle>[A-Za-z_][A-Za-z0-9_]*)=(?P<valeur>.*)$", local.contenu_env_racine), []) :
    m.cle => trimspace(trim(m.valeur, "\"'"))
  }
  gemini_api_key = coalesce(
    var.gemini_api_key,
    try(local.env_racine["GEMINI_API_KEY"], ""),
  )

  # Identifiants PostgreSQL. Le mot de passe est généré (alphanumérique : rien à
  # encoder dans l'URL) et ne vit que dans l'état local et le `.env` de la VM.
  db_name      = "assistant_soc"
  db_user      = "assistant_soc"
  db_password  = random_password.db.result
  database_url = "postgresql+psycopg://${local.db_user}:${local.db_password}@db:5432/${local.db_name}"

  # Fichier d'environnement du conteneur. Il peut contenir la clé API, d'où
  # `sensitive` ; `nonsensitive` sert uniquement à alimenter un provisioner
  # (la valeur n'apparaît pas dans le plan, mais reste dans l'état local).
  env_file = nonsensitive(templatefile("${path.module}/templates/env.tftpl", {
    gemini_api_key = local.gemini_api_key
    ollama_host    = var.ollama_host
    database_url   = local.database_url
    db_name        = local.db_name
    db_user        = local.db_user
    db_password    = local.db_password
  }))

  # Signature de la configuration : tout changement force un redéploiement.
  signature_config = sha256(jsonencode({
    app_port   = var.app_port
    remote_dir = var.remote_dir
    compose    = filesha256("${path.module}/../docker-compose.yml")
    dockerfile = filesha256("${path.module}/../api/Dockerfile")
    web        = filesha256("${path.module}/../frontend/Dockerfile")
    nginx      = filesha256("${path.module}/../frontend/nginx.conf")
    ignore     = filesha256("${path.module}/../.dockerignore")
  }))
}

# Le mot de passe de la base n'est jamais choisi à la main ni versionné. Il est
# créé une fois puis conservé dans l'état : le volume PostgreSQL garde les mêmes
# identifiants d'un `terraform apply` à l'autre.
resource "random_password" "db" {
  length  = 32
  special = false
}

resource "null_resource" "deploiement" {
  triggers = {
    api      = data.archive_file.api.output_base64sha256
    data     = data.archive_file.data.output_base64sha256
    frontend = data.archive_file.frontend.output_base64sha256
    config   = local.signature_config
    vm_ip    = var.vm_ip
    vm_user  = var.vm_user
    ssh_port = var.ssh_port
    ssh_key  = filesha256(var.ssh_private_key_path)
    # Modifier ce fichier (le provisioner) doit aussi redéployer.
    script = filesha256("${path.module}/main.tf")
    # Rotation de la clé API dans le `.env` racine = nouveau déploiement.
    # Seule l'empreinte du fichier généré entre dans l'état, jamais la clé.
    env = sha256(local.env_file)
  }

  connection {
    type        = "ssh"
    host        = var.vm_ip
    user        = var.vm_user
    port        = var.ssh_port
    private_key = file(var.ssh_private_key_path)
    timeout     = "5m"
  }

  # 1. Nettoyage de l'ancien déploiement systemd (idempotent) : il occupait le
  #    port 8000 et son arborescence appartenait au compte `assistant`.
  provisioner "remote-exec" {
    inline = [
      "set -euo pipefail",
      "if [ -f /etc/systemd/system/assistant-soc.service ]; then",
      "  sudo systemctl disable --now assistant-soc.service || true",
      "  sudo rm -f /etc/systemd/system/assistant-soc.service",
      "  sudo systemctl daemon-reload",
      "fi",
      "if id -u ${var.app_legacy_user} >/dev/null 2>&1; then sudo userdel ${var.app_legacy_user} || true; fi",
      # DNS fixe de la VM. Le résolveur fourni par la passerelle VMware répond
      # à une requête AAAA par un enregistrement A : le résolveur Go du daemon
      # Docker le rejette ("no such host") là où glibc s'en accommode. On fixe
      # donc ${var.vm_dns}, côté hôte comme côté conteneurs.
      "reseau=0",
      "dns_voulu='nameserver ${var.vm_dns}'",
      "json_voulu='{\"dns\": [\"${var.vm_dns}\"]}'",
      "if [ \"$(cat /etc/docker/daemon.json 2>/dev/null)\" != \"$json_voulu\" ]; then printf '%s\\n' \"$json_voulu\" | sudo tee /etc/docker/daemon.json >/dev/null; reseau=1; fi",
      "for fichier in /etc/resolv.conf /etc/resolv.conf.head; do if [ \"$(cat $fichier 2>/dev/null)\" != \"$dns_voulu\" ]; then printf '%s\\n' \"$dns_voulu\" | sudo tee $fichier >/dev/null; reseau=1; fi; done",
      "if [ \"$reseau\" = 1 ]; then sudo systemctl restart docker; fi",
      "sudo rm -rf ${var.remote_dir}",
      "sudo mkdir -p ${var.remote_dir}",
      "sudo chown $(id -u):$(id -g) ${var.remote_dir}",
    ]
  }

  # 2. Transfert : code, données, compose, contexte Docker et secrets.
  provisioner "file" {
    source      = data.archive_file.api.output_path
    destination = "/tmp/assistant-soc-api.tar.gz"
  }

  provisioner "file" {
    source      = data.archive_file.data.output_path
    destination = "/tmp/assistant-soc-data.tar.gz"
  }

  provisioner "file" {
    source      = data.archive_file.frontend.output_path
    destination = "/tmp/assistant-soc-frontend.tar.gz"
  }

  provisioner "file" {
    source      = "${path.module}/../docker-compose.yml"
    destination = "${var.remote_dir}/docker-compose.yml"
  }

  provisioner "file" {
    source      = "${path.module}/../.dockerignore"
    destination = "${var.remote_dir}/.dockerignore"
  }

  # Jamais dans le dépôt : posé directement sur la VM puis verrouillé en 0600.
  provisioner "file" {
    content     = local.env_file
    destination = "${var.remote_dir}/.env"
  }

  # 3. Construction et démarrage des conteneurs, puis preuve de vie.
  provisioner "remote-exec" {
    inline = [
      "set -euo pipefail",
      "cd ${var.remote_dir}",
      "chmod 0600 .env",
      "rm -rf api data frontend",
      "mkdir -p api data frontend",
      "tar -xzf /tmp/assistant-soc-api.tar.gz -C api",
      "tar -xzf /tmp/assistant-soc-data.tar.gz -C data",
      "tar -xzf /tmp/assistant-soc-frontend.tar.gz -C frontend",
      "rm -f /tmp/assistant-soc-api.tar.gz /tmp/assistant-soc-data.tar.gz /tmp/assistant-soc-frontend.tar.gz",
      "APP_PORT=${var.app_port} docker compose down --remove-orphans --timeout 15 || true",
      # Le premier build télécharge l'image de base : la résolution DNS de la VM
      # peut échouer ponctuellement, d'où trois tentatives.
      "essais=0",
      "until APP_PORT=${var.app_port} docker compose up -d --build --remove-orphans; do essais=$((essais+1)); if [ $essais -ge 3 ]; then echo 'build: echec apres 3 tentatives' >&2; exit 1; fi; echo \"build: tentative $essais echouee, nouvel essai\"; sleep 10; done",
      # Ollama : on attend que le service réponde, puis on télécharge le modèle.
      # Idempotent : si le volume le contient déjà, `ollama pull` ne fait que
      # vérifier le manifeste. Doit correspondre à OLLAMA_MODEL dans
      # api/llm/clients.py (phi4, 14 B, ne tiendrait pas dans 4 Go de RAM).
      "essais=0",
      "until docker compose exec -T ollama ollama list >/dev/null 2>&1; do essais=$((essais+1)); if [ $essais -ge 30 ]; then echo 'ollama: service injoignable' >&2; docker compose logs --tail=40 ollama || true; exit 1; fi; sleep 2; done",
      "essais=0",
      "until docker compose exec -T ollama ollama pull phi4-mini >/tmp/ollama-pull.log 2>&1; do essais=$((essais+1)); tail -3 /tmp/ollama-pull.log || true; if [ $essais -ge 3 ]; then echo 'ollama: echec du telechargement du modele' >&2; exit 1; fi; echo 'ollama: pull interrompu, nouvel essai'; sleep 10; done",
      "tail -2 /tmp/ollama-pull.log || true",
      # Base de données : le schéma est appliqué par Alembic (dans le conteneur,
      # qui a le venv de l'API), puis `data/` est ingéré — l'opération est
      # idempotente, donc rejouable à chaque déploiement.
      "essais=0",
      "until docker compose exec -T db pg_isready -U ${local.db_user} -d ${local.db_name} >/dev/null 2>&1; do essais=$((essais+1)); if [ $essais -ge 30 ]; then echo 'db: PostgreSQL injoignable' >&2; docker compose logs --tail=40 db || true; exit 1; fi; sleep 2; done",
      "docker compose exec -T api /app/api/.venv/bin/alembic upgrade head",
      "docker compose exec -T api /app/api/.venv/bin/python ingest.py",
      "tickets=$(docker compose exec -T db psql -U ${local.db_user} -d ${local.db_name} -tAc 'select count(*) from tickets' | tr -d '[:space:]')",
      "if [ -z \"$tickets\" ] || [ \"$tickets\" -lt 1 ]; then echo 'db: aucun ticket ingere' >&2; exit 1; fi",
      "echo \"db: $tickets tickets ingeres\"",
      "ok=0",
      "for i in $(seq 1 90); do if curl -fsS http://127.0.0.1:${var.app_port}/health >/dev/null 2>&1; then ok=1; echo 'sante: OK'; break; fi; sleep 2; done",
      "if [ \"$ok\" != 1 ]; then docker compose ps || true; docker compose logs --tail=60 || true; echo 'sante: KO (API injoignable apres 180s)' >&2; exit 1; fi",
      # L'interface React doit etre servie par nginx sur le meme port que l'API.
      "if curl -fsS http://127.0.0.1:${var.app_port}/ | grep -q 'id=\"root\"'; then echo 'web: interface servie'; else echo 'web: interface absente' >&2; docker compose logs --tail=40 web || true; exit 1; fi",
      # La clé doit remonter jusqu'au conteneur : on vérifie sa présence, jamais
      # sa valeur. Un `.env` racine vide n'empêche pas le déploiement (le triage
      # local reste utilisable), mais on le signale.
      "if [ -n \"$(docker exec assistant-soc-api printenv GEMINI_API_KEY 2>/dev/null || true)\" ]; then echo 'cle gemini: presente dans le conteneur'; else echo 'attention: GEMINI_API_KEY vide (renseigner le .env racine puis terraform apply)' >&2; fi",
      "if docker compose exec -T ollama ollama list 2>/dev/null | grep -q '^phi4-mini'; then echo 'ollama: modele phi4-mini present'; else echo 'ollama: modele phi4-mini ABSENT' >&2; exit 1; fi",
    ]
  }
}
