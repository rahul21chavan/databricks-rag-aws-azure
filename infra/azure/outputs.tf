output "resource_group" {
  value = azurerm_resource_group.rag.name
}

output "storage_account" {
  value = azurerm_storage_account.rag.name
}

output "upload_documents_to" {
  description = "az storage blob upload-batch / azcopy target"
  value       = module.uc.raw_docs_storage_url
}

output "access_connector_id" {
  value = azurerm_databricks_access_connector.rag.id
}

output "catalog" {
  value = module.uc.catalog
}

output "raw_docs_volume_path" {
  value = module.uc.raw_docs_volume_path
}

output "deployer_application_id" {
  value = module.uc.deployer_application_id
}

output "azure_openai_endpoint_name" {
  description = "Put this in llm_endpoint (conf/rag_config.yaml) to answer with Azure OpenAI"
  value       = var.enable_azure_openai ? databricks_model_serving.azure_openai_chat[0].name : null
}
