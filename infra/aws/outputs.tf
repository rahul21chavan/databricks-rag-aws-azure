output "bucket" {
  value = aws_s3_bucket.rag.id
}

output "upload_documents_to" {
  description = "aws s3 cp ./docs <this> --recursive"
  value       = module.uc.raw_docs_storage_url
}

output "uc_iam_role_arn" {
  value = aws_iam_role.uc_access.arn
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

output "bedrock_endpoint_name" {
  description = "Put this in llm_endpoint (conf/rag_config.yaml) to answer with Bedrock"
  value       = var.enable_bedrock ? databricks_model_serving.bedrock_chat[0].name : null
}
