# Azure Databricks: connect Unity Catalog to your own ADLS Gen2 storage account.
#
#   ADLS Gen2 container  <-- role "Storage Blob Data Contributor"
#          ^                         ^
#          |                  Access Connector for Azure Databricks (managed identity)
#          |                         ^
#   external location  <---  storage credential (Unity Catalog)
#          |
#   catalog rag_<env> (managed tables in .../managed) + volume raw_docs (.../raw_docs)
#
# No secrets anywhere: the access connector's managed identity is the credential.

locals {
  rg_name      = var.resource_group_name != "" ? var.resource_group_name : "rg-${var.name_prefix}-${var.environment}"
  catalog_name = var.catalog_name != "" ? var.catalog_name : "${var.name_prefix}_${var.environment}"
  sa_name      = var.storage_account_name != "" ? var.storage_account_name : substr("${var.name_prefix}${var.environment}${random_string.suffix.result}", 0, 24)
  tags = merge({
    project     = "databricks-rag"
    environment = var.environment
    managed_by  = "terraform"
  }, var.tags)
}

resource "random_string" "suffix" {
  length  = 6
  upper   = false
  special = false
}

resource "azurerm_resource_group" "rag" {
  name     = local.rg_name
  location = var.location
  tags     = local.tags
}

# ------------------------------------------------------------------ ADLS Gen2
resource "azurerm_storage_account" "rag" {
  name                            = local.sa_name
  resource_group_name             = azurerm_resource_group.rag.name
  location                        = azurerm_resource_group.rag.location
  account_tier                    = "Standard"
  account_replication_type        = var.environment == "prod" ? "ZRS" : "LRS"
  account_kind                    = "StorageV2"
  is_hns_enabled                  = true # hierarchical namespace = ADLS Gen2 (required)
  min_tls_version                 = "TLS1_2"
  https_traffic_only_enabled      = true
  allow_nested_items_to_be_public = false
  shared_access_key_enabled       = false # identities only, no account keys
  tags                            = local.tags

  blob_properties {
    delete_retention_policy {
      days = 14 # recover a deleted document
    }
    container_delete_retention_policy {
      days = 14
    }
  }
}

resource "azurerm_storage_container" "rag" {
  name                  = "rag"
  storage_account_id    = azurerm_storage_account.rag.id
  container_access_type = "private"
}

# ------------------------------------------------------------------ Managed identity for Unity Catalog
resource "azurerm_databricks_access_connector" "rag" {
  name                = "ac-${var.name_prefix}-${var.environment}"
  resource_group_name = azurerm_resource_group.rag.name
  location            = azurerm_resource_group.rag.location
  tags                = local.tags

  identity {
    type = "SystemAssigned"
  }
}

resource "azurerm_role_assignment" "blob_contributor" {
  scope                = azurerm_storage_account.rag.id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = azurerm_databricks_access_connector.rag.identity[0].principal_id
}

# File events (optional): lets Databricks create the Event Grid subscription and queue
resource "azurerm_role_assignment" "file_events" {
  for_each = var.enable_file_events ? toset([
    "Storage Queue Data Contributor",
    "Storage Account Contributor",
    "EventGrid EventSubscription Contributor",
  ]) : toset([])
  scope                = azurerm_storage_account.rag.id
  role_definition_name = each.value
  principal_id         = azurerm_databricks_access_connector.rag.identity[0].principal_id
}

# Role assignments take a minute to propagate in Entra ID
resource "time_sleep" "rbac_propagation" {
  depends_on      = [azurerm_role_assignment.blob_contributor, azurerm_role_assignment.file_events]
  create_duration = "60s"
}

# ------------------------------------------------------------------ Unity Catalog storage credential
resource "databricks_storage_credential" "rag" {
  name    = "${var.name_prefix}-${var.environment}-adls"
  comment = "Access to ${azurerm_storage_account.rag.name} via access connector (managed by Terraform)"
  azure_managed_identity {
    access_connector_id = azurerm_databricks_access_connector.rag.id
  }
  force_destroy = var.force_destroy
  depends_on    = [time_sleep.rbac_propagation]
}

# ------------------------------------------------------------------ Unity Catalog objects (same on AWS)
module "uc" {
  source = "../modules/uc_rag"

  environment               = var.environment
  name_prefix               = var.name_prefix
  storage_url               = "abfss://${azurerm_storage_container.rag.name}@${azurerm_storage_account.rag.name}.dfs.core.windows.net"
  storage_credential_name   = databricks_storage_credential.rag.name
  catalog_name              = local.catalog_name
  create_ai_search_endpoint = var.create_ai_search_endpoint
  enable_file_events        = var.enable_file_events
  reader_groups             = var.reader_groups
  uploader_groups           = var.uploader_groups
  force_destroy             = var.force_destroy
}
