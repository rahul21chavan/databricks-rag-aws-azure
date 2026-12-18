output "catalog" {
  value = databricks_catalog.rag.name
}

output "schema" {
  value = databricks_schema.rag.name
}

output "raw_docs_volume_path" {
  description = "Path to use in Databricks"
  value       = "/Volumes/${databricks_catalog.rag.name}/${databricks_schema.rag.name}/${databricks_volume.raw_docs.name}"
}

output "raw_docs_storage_url" {
  description = "Upload documents here with your cloud tools"
  value       = databricks_volume.raw_docs.storage_location
}

output "deployer_application_id" {
  description = "Service principal application ID: put it in the bundle variable service_principal_id"
  value       = local.deployer_app_id
}
