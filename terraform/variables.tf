# Cible : la VM Vagrant du dépôt (voir Vagrantfile à la racine).

variable "vm_ip" {
  description = "Adresse IP de la VM Vagrant (private_network du Vagrantfile)."
  type        = string
  default     = "192.168.194.20"
}

variable "vm_user" {
  description = "Compte SSH de déploiement, membre du groupe docker sur la VM."
  type        = string
  default     = "vagrant"
}

variable "ssh_port" {
  description = "Port SSH de la VM."
  type        = number
  default     = 22
}

variable "ssh_private_key_path" {
  description = <<-EOT
    Clé privée SSH générée par Vagrant (jamais versionnée : `.vagrant/` est
    gitignoré). Chemin relatif au dossier terraform/.
  EOT
  type        = string
  default     = "../.vagrant/machines/default/vmware_desktop/private_key"
}

variable "vm_dns" {
  description = <<-EOT
    Résolveur DNS fixé sur la VM (/etc/resolv.conf) et pour les conteneurs
    (/etc/docker/daemon.json). Un résolveur public est nécessaire : celui de la
    passerelle VMware renvoie des réponses AAAA invalides que le daemon Docker
    rejette.
  EOT
  type        = string
  default     = "8.8.8.8"
}

variable "app_port" {
  description = "Port publié par le conteneur sur la VM."
  type        = number
  default     = 8000
}

variable "remote_dir" {
  description = "Racine du déploiement sur la VM (compose, .env, api/, data/)."
  type        = string
  default     = "/opt/assistant-soc"
}

variable "app_legacy_user" {
  description = "Compte système de l'ancien déploiement systemd, supprimé au passage."
  type        = string
  default     = "assistant"
}

variable "env_file_path" {
  description = <<-EOT
    Fichier d'environnement lu pour les secrets, relatif à terraform/. Par défaut
    le `.env` de la racine du dépôt (gitignoré) : c'est là que vit GEMINI_API_KEY.
  EOT
  type        = string
  default     = "../.env"
}

variable "ollama_host" {
  description = <<-EOT
    URL d'Ollama vue depuis le conteneur de l'API. Par défaut le service
    `ollama` du compose, joint par son nom sur le réseau Docker. Mettre une
    chaîne vide pour désactiver le modèle local (le triage Gemini reste
    disponible), ou "http://host.docker.internal:11434" pour un Ollama installé
    hors conteneur sur la VM.
  EOT
  type        = string
  default     = "http://ollama:11434"
}

variable "gemini_api_key" {
  description = <<-EOT
    Clé de l'API Gemini. À fournir par l'environnement, jamais par un fichier
    versionné : export TF_VAR_gemini_api_key="..." (voir README).
  EOT
  type        = string
  sensitive   = true
  default     = null
}
