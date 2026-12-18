terraform {
  required_version = ">= 1.6"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = ">= 4.0"
    }
    databricks = {
      source  = "databricks/databricks"
      version = ">= 1.90"
    }
    random = {
      source  = "hashicorp/random"
      version = ">= 3.6"
    }
    time = {
      source  = "hashicorp/time"
      version = ">= 0.11"
    }
  }

  # Keep state remote in a real deployment (see docs/03-deploy-azure.md):
  # backend "azurerm" {
  #   resource_group_name  = "tfstate-rg"
  #   storage_account_name = "mytfstate"
  #   container_name       = "tfstate"
  #   key                  = "databricks-rag/prod.tfstate"
  #   use_azuread_auth     = true
  # }
}

provider "azurerm" {
  features {}
  subscription_id = var.subscription_id
  # Shared keys are disabled on the storage account; use Entra ID for data-plane calls
  storage_use_azuread = true
}

# Workspace-level provider. Auth from the environment: `az login` (azure-cli),
# a service principal (ARM_CLIENT_ID/ARM_CLIENT_SECRET/ARM_TENANT_ID), or Databricks OAuth M2M.
provider "databricks" {
  host = var.databricks_host
}
