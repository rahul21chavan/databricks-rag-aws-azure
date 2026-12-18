terraform {
  required_version = ">= 1.6"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 6.0"
    }
    databricks = {
      source  = "databricks/databricks"
      version = ">= 1.90"
    }
    time = {
      source  = "hashicorp/time"
      version = ">= 0.11"
    }
  }

  # Keep state remote and encrypted in a real deployment (see docs/02-deploy-aws.md):
  # backend "s3" {
  #   bucket       = "my-terraform-state"
  #   key          = "databricks-rag/prod.tfstate"
  #   region       = "us-east-1"
  #   use_lockfile = true
  #   encrypt      = true
  # }
}

provider "aws" {
  region = var.aws_region
  default_tags {
    tags = local.tags
  }
}

# Workspace-level provider. Auth comes from the environment:
#   DATABRICKS_HOST + DATABRICKS_CLIENT_ID + DATABRICKS_CLIENT_SECRET (OAuth M2M), or a CLI profile.
provider "databricks" {
  host = var.databricks_host
}
