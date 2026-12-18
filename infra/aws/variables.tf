variable "aws_region" {
  description = "Region of your Databricks workspace. Keep the bucket in the same region (no cross-region egress)."
  type        = string
  default     = "us-east-1"
}

variable "databricks_host" {
  description = "Workspace URL, e.g. https://dbc-1234abcd-5678.cloud.databricks.com"
  type        = string
}

variable "environment" {
  description = "dev, staging or prod. One Terraform state per environment."
  type        = string
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be dev, staging or prod."
  }
}

variable "name_prefix" {
  type    = string
  default = "rag"
}

variable "bucket_name" {
  description = "Globally unique S3 bucket for documents and managed tables. Default: <prefix>-<env>-<account id>"
  type        = string
  default     = ""
}

variable "catalog_name" {
  description = "Default: rag_<environment>, matching databricks.yml"
  type        = string
  default     = ""
}

variable "reader_groups" {
  type    = list(string)
  default = []
}

variable "uploader_groups" {
  type    = list(string)
  default = []
}

variable "create_ai_search_endpoint" {
  type    = bool
  default = true
}

variable "enable_file_events" {
  type    = bool
  default = true
}

variable "force_destroy" {
  description = "Allow destroying non-empty bucket and catalog. true only for dev."
  type        = bool
  default     = false
}

# ---- Optional: Amazon Bedrock as the LLM, through a Databricks external model endpoint
variable "enable_bedrock" {
  type    = bool
  default = false
}

variable "bedrock_region" {
  type    = string
  default = "us-east-1"
}

variable "bedrock_model_id" {
  description = "Bedrock model or inference profile ID you have access to, e.g. an Anthropic Claude model ID from the Bedrock console"
  type        = string
  default     = ""
}

variable "bedrock_provider" {
  description = "anthropic, cohere, ai21labs or amazon"
  type        = string
  default     = "anthropic"
}

variable "tags" {
  type    = map(string)
  default = {}
}
