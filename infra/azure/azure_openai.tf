# Optional: use Azure OpenAI as the generation model, behind a Databricks external model
# endpoint (same OpenAI-compatible API, permissions, rate limits and usage tracking).
# Point `llm_endpoint` in conf/rag_config.yaml at the endpoint name; no code changes.
#
# The API key is stored in a Databricks secret scope. It also lands in Terraform state,
# so keep state in an encrypted backend with restricted access.

resource "azurerm_cognitive_account" "openai" {
  count                 = var.enable_azure_openai ? 1 : 0
  name                  = "oai-${var.name_prefix}-${var.environment}-${random_string.suffix.result}"
  resource_group_name   = azurerm_resource_group.rag.name
  location              = var.azure_openai_location
  kind                  = "OpenAI"
  sku_name              = "S0"
  custom_subdomain_name = "oai-${var.name_prefix}-${var.environment}-${random_string.suffix.result}"
  tags                  = local.tags

  lifecycle {
    precondition {
      condition     = var.azure_openai_model_name != "" && var.azure_openai_model_version != "" && var.azure_openai_api_version != ""
      error_message = "Set azure_openai_model_name, azure_openai_model_version and azure_openai_api_version when enable_azure_openai = true."
    }
  }
}

resource "azurerm_cognitive_deployment" "chat" {
  count                = var.enable_azure_openai ? 1 : 0
  name                 = "rag-chat"
  cognitive_account_id = azurerm_cognitive_account.openai[0].id

  model {
    format  = "OpenAI"
    name    = var.azure_openai_model_name
    version = var.azure_openai_model_version
  }

  sku {
    name     = "GlobalStandard"
    capacity = var.azure_openai_capacity
  }
}

resource "databricks_secret_scope" "llm" {
  count = var.enable_azure_openai ? 1 : 0
  name  = "${var.name_prefix}-${var.environment}-llm"
}

resource "databricks_secret" "azure_openai_key" {
  count        = var.enable_azure_openai ? 1 : 0
  scope        = databricks_secret_scope.llm[0].name
  key          = "azure-openai-api-key"
  string_value = azurerm_cognitive_account.openai[0].primary_access_key
}

resource "databricks_model_serving" "azure_openai_chat" {
  count = var.enable_azure_openai ? 1 : 0
  name  = "${var.name_prefix}-azure-openai-chat-${var.environment}"

  config {
    served_entities {
      name = "azure-openai-chat"
      external_model {
        name     = var.azure_openai_model_name
        provider = "openai"
        task     = "llm/v1/chat"
        openai_config {
          openai_api_type        = "azure"
          openai_api_base        = azurerm_cognitive_account.openai[0].endpoint
          openai_deployment_name = azurerm_cognitive_deployment.chat[0].name
          openai_api_version     = var.azure_openai_api_version
          openai_api_key         = "{{secrets/${databricks_secret_scope.llm[0].name}/${databricks_secret.azure_openai_key[0].key}}}"
        }
      }
    }
  }

  ai_gateway {
    usage_tracking_config {
      enabled = true
    }
    rate_limits {
      calls          = 600
      key            = "endpoint"
      renewal_period = "minute"
    }
  }
}
