variable "subscription_id" {
  type = string
}

variable "location" {
  description = "Azure region of your Databricks workspace. Keep storage in the same region."
  type        = string
  default     = "eastus2"
}

variable "databricks_host" {
  description = "Workspace URL, e.g. https://adb-1234567890123456.7.azuredatabricks.net"
  type        = string
}

variable "environment" {
  type = string
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be dev, staging or prod."
  }
}

variable "name_prefix" {
  type    = string
  default = "rag"
}

variable "resource_group_name" {
  description = "Created if it does not exist. Default: rg-<prefix>-<env>"
  type        = string
  default     = ""
}

variable "storage_account_name" {
  description = "3-24 lowercase letters/digits, globally unique. Default: <prefix><env><random>"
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
  description = "Also grants the roles Databricks needs to set up Event Grid + queues for file events"
  type        = bool
  default     = true
}

variable "force_destroy" {
  type    = bool
  default = false
}

# ---- Optional: Azure OpenAI as the LLM, through a Databricks external model endpoint
variable "enable_azure_openai" {
  type    = bool
  default = false
}

variable "azure_openai_location" {
  description = "Region with capacity for your model (can differ from the workspace region)"
  type        = string
  default     = "eastus2"
}

variable "azure_openai_model_name" {
  description = "Model name as listed in Azure AI Foundry, e.g. a current GPT model available in your region"
  type        = string
  default     = ""
}

variable "azure_openai_model_version" {
  type    = string
  default = ""
}

variable "azure_openai_api_version" {
  description = "Azure OpenAI REST API version that supports your model"
  type        = string
  default     = ""
}

variable "azure_openai_capacity" {
  description = "Thousands of tokens per minute for the deployment"
  type        = number
  default     = 50
}

variable "tags" {
  type    = map(string)
  default = {}
}
