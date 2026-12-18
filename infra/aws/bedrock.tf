# Optional: use Amazon Bedrock as the generation model.
#
# Databricks "external model" endpoints proxy a third-party model behind a normal Databricks
# serving endpoint, with the same OpenAI-compatible API, permissions, rate limits and usage
# tracking (AI Gateway). Point `llm_endpoint` in conf/rag_config.yaml at the endpoint name
# and the agent code does not change.
#
# Auth: a dedicated IAM user that may only call InvokeModel. Its keys live in a Databricks
# secret scope, never in code. The secret key also lands in Terraform state, so keep state
# in an encrypted, access-controlled backend, and rotate the key on a schedule.

resource "aws_iam_user" "bedrock" {
  count = var.enable_bedrock ? 1 : 0
  name  = "${var.name_prefix}-${var.environment}-bedrock-invoke"
}

resource "aws_iam_user_policy" "bedrock" {
  count = var.enable_bedrock ? 1 : 0
  name  = "bedrock-invoke-only"
  user  = aws_iam_user.bedrock[0].name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"]
      Resource = "*" # narrow to the model / inference-profile ARNs you use
    }]
  })
}

resource "aws_iam_access_key" "bedrock" {
  count = var.enable_bedrock ? 1 : 0
  user  = aws_iam_user.bedrock[0].name
}

resource "databricks_secret_scope" "llm" {
  count = var.enable_bedrock ? 1 : 0
  name  = "${var.name_prefix}-${var.environment}-llm"
}

resource "databricks_secret" "bedrock_key_id" {
  count        = var.enable_bedrock ? 1 : 0
  scope        = databricks_secret_scope.llm[0].name
  key          = "bedrock-access-key-id"
  string_value = aws_iam_access_key.bedrock[0].id
}

resource "databricks_secret" "bedrock_secret" {
  count        = var.enable_bedrock ? 1 : 0
  scope        = databricks_secret_scope.llm[0].name
  key          = "bedrock-secret-access-key"
  string_value = aws_iam_access_key.bedrock[0].secret
}

resource "databricks_model_serving" "bedrock_chat" {
  count = var.enable_bedrock ? 1 : 0
  name  = "${var.name_prefix}-bedrock-chat-${var.environment}"

  config {
    served_entities {
      name = "bedrock-chat"
      external_model {
        name     = var.bedrock_model_id
        provider = "amazon-bedrock"
        task     = "llm/v1/chat"
        amazon_bedrock_config {
          aws_region            = var.bedrock_region
          bedrock_provider      = var.bedrock_provider
          aws_access_key_id     = "{{secrets/${databricks_secret_scope.llm[0].name}/${databricks_secret.bedrock_key_id[0].key}}}"
          aws_secret_access_key = "{{secrets/${databricks_secret_scope.llm[0].name}/${databricks_secret.bedrock_secret[0].key}}}"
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

  lifecycle {
    precondition {
      condition     = var.bedrock_model_id != ""
      error_message = "Set bedrock_model_id when enable_bedrock = true."
    }
  }
}
