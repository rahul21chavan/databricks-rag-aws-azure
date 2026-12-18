variable "environment" {
  description = "dev, staging or prod"
  type        = string
}

variable "name_prefix" {
  description = "Prefix for workspace objects"
  type        = string
  default     = "rag"
}

variable "storage_url" {
  description = "Root of the bucket or container, e.g. s3://my-bucket or abfss://rag@account.dfs.core.windows.net"
  type        = string
}

variable "storage_credential_name" {
  description = "Unity Catalog storage credential that can read and write storage_url"
  type        = string
}

variable "catalog_name" {
  type = string
}

variable "schema_name" {
  type    = string
  default = "rag"
}

variable "ai_search_endpoint_name" {
  type    = string
  default = "rag-ai-search"
}

variable "create_ai_search_endpoint" {
  description = "Create the AI Search endpoint. Set false when several environments share one endpoint."
  type        = bool
  default     = true
}

variable "enable_file_events" {
  description = "Let Databricks set up file notifications (SQS/SNS on AWS, Event Grid/queues on Azure)"
  type        = bool
  default     = false
}

variable "create_service_principal" {
  type    = bool
  default = true
}

variable "existing_service_principal_app_id" {
  description = "Used when create_service_principal = false"
  type        = string
  default     = ""
}

variable "reader_groups" {
  description = "Account groups that may read the tables and query the model (e.g. data-scientists)"
  type        = list(string)
  default     = []
}

variable "uploader_groups" {
  description = "Account groups that may upload documents into the raw_docs volume"
  type        = list(string)
  default     = []
}

variable "force_destroy" {
  description = "Allow terraform destroy to delete non-empty catalogs. Keep false in prod."
  type        = bool
  default     = false
}
