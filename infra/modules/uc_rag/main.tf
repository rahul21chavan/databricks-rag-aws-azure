# Cloud-agnostic Unity Catalog layer. Called by infra/aws and infra/azure with a storage
# credential that points at S3 or ADLS. Everything below is identical on both clouds.

terraform {
  required_providers {
    databricks = {
      source = "databricks/databricks"
    }
  }
}

locals {
  root = trimsuffix(var.storage_url, "/")
}

# 1. External location: "this credential may access this bucket / container"
resource "databricks_external_location" "rag" {
  name            = "${var.name_prefix}-${var.environment}"
  url             = "${local.root}/"
  credential_name = var.storage_credential_name
  comment         = "RAG documents and managed tables for ${var.environment} (managed by Terraform)"
  # Turn on file events so Auto Loader and file arrival triggers avoid listing the bucket
  enable_file_events = var.enable_file_events
  force_destroy      = var.force_destroy
}

# 2. Catalog whose managed tables live in your own bucket / container, not the metastore root
resource "databricks_catalog" "rag" {
  name          = var.catalog_name
  storage_root  = "${local.root}/managed"
  comment       = "RAG application catalog (${var.environment})"
  force_destroy = var.force_destroy
  depends_on    = [databricks_external_location.rag]
}

resource "databricks_schema" "rag" {
  catalog_name  = databricks_catalog.rag.name
  name          = var.schema_name
  comment       = "Documents, chunks, AI Search index and the registered agent"
  force_destroy = var.force_destroy
}

# 3. External volume: drop files here (aws s3 cp / azcopy / any app) and the pipeline picks them up
resource "databricks_volume" "raw_docs" {
  catalog_name     = databricks_catalog.rag.name
  schema_name      = databricks_schema.rag.name
  name             = "raw_docs"
  volume_type      = "EXTERNAL"
  storage_location = "${local.root}/raw_docs"
  comment          = "Source documents. Path in cloud storage: ${local.root}/raw_docs"
}

# 4. AI Search (formerly Vector Search) endpoint that hosts the index
resource "databricks_vector_search_endpoint" "rag" {
  count         = var.create_ai_search_endpoint ? 1 : 0
  name          = var.ai_search_endpoint_name
  endpoint_type = "STANDARD"
}

# 5. Service principal that CI/CD and the jobs run as (never a person)
resource "databricks_service_principal" "deployer" {
  count            = var.create_service_principal ? 1 : 0
  display_name     = "${var.name_prefix}-${var.environment}-deployer"
  workspace_access = true
}

locals {
  deployer_app_id = var.create_service_principal ? databricks_service_principal.deployer[0].application_id : var.existing_service_principal_app_id
}

# 6. Least-privilege grants
resource "databricks_grants" "catalog" {
  catalog = databricks_catalog.rag.name

  dynamic "grant" {
    for_each = local.deployer_app_id == "" ? [] : [local.deployer_app_id]
    content {
      principal  = grant.value
      privileges = ["USE_CATALOG", "USE_SCHEMA", "CREATE_SCHEMA", "CREATE_TABLE", "CREATE_VOLUME", "CREATE_MODEL", "CREATE_FUNCTION", "SELECT", "MODIFY", "READ_VOLUME", "WRITE_VOLUME", "EXECUTE"]
    }
  }

  dynamic "grant" {
    for_each = toset(var.reader_groups)
    content {
      principal  = grant.value
      privileges = ["USE_CATALOG", "USE_SCHEMA", "SELECT", "EXECUTE"]
    }
  }
}

resource "databricks_grants" "external_location" {
  external_location = databricks_external_location.rag.id

  dynamic "grant" {
    for_each = local.deployer_app_id == "" ? [] : [local.deployer_app_id]
    content {
      principal  = grant.value
      privileges = ["READ_FILES", "WRITE_FILES", "CREATE_EXTERNAL_VOLUME"]
    }
  }

  dynamic "grant" {
    for_each = toset(var.uploader_groups)
    content {
      principal  = grant.value
      privileges = ["READ_FILES"]
    }
  }
}

resource "databricks_grants" "raw_docs" {
  volume = databricks_volume.raw_docs.id

  dynamic "grant" {
    for_each = toset(var.uploader_groups)
    content {
      principal  = grant.value
      privileges = ["READ_VOLUME", "WRITE_VOLUME"]
    }
  }

  dynamic "grant" {
    for_each = local.deployer_app_id == "" ? [] : [local.deployer_app_id]
    content {
      principal  = grant.value
      privileges = ["READ_VOLUME", "WRITE_VOLUME"]
    }
  }
}

# The deployer creates the index on the endpoint and may restart it
resource "databricks_permissions" "ai_search_endpoint" {
  count                     = var.create_ai_search_endpoint && local.deployer_app_id != "" ? 1 : 0
  vector_search_endpoint_id = databricks_vector_search_endpoint.rag[0].endpoint_id

  access_control {
    service_principal_name = local.deployer_app_id
    permission_level       = "CAN_MANAGE"
  }
}
