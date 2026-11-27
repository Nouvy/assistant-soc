terraform {
  required_version = ">= 1.6"

  required_providers {
    null = {
      source  = "hashicorp/null"
      version = "~> 3.2"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.7"
    }
    # Mot de passe PostgreSQL généré au premier déploiement, puis stable.
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }

  # État local par défaut (gitignoré). Pour un travail à plusieurs, décommenter
  # un backend distant — il contient l'état, donc potentiellement des secrets.
  # backend "s3" {
  #   bucket = "mon-bucket-etat"
  #   key    = "assistant-soc/terraform.tfstate"
  #   region = "eu-west-3"
  # }
}
