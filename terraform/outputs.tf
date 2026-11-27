output "url_application" {
  description = "Interface de triage une fois le déploiement terminé."
  value       = "http://${var.vm_ip}:${var.app_port}/"
}

output "url_sante" {
  description = "Sonde de vie de l'API (conteneur assistant-soc-api)."
  value       = "http://${var.vm_ip}:${var.app_port}/health"
}

output "chemin_distant" {
  description = "Racine du déploiement sur la VM (docker-compose.yml + .env)."
  value       = var.remote_dir
}
