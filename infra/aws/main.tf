# Databricks on AWS: connect Unity Catalog to your own S3 bucket.
#
#   S3 bucket  <-- IAM role (trusts the Databricks Unity Catalog role + external ID)
#      ^                ^
#      |                |
#   external location   storage credential  (Unity Catalog objects)
#      |
#   catalog rag_<env> (managed tables in s3://bucket/managed) + volume raw_docs (s3://bucket/raw_docs)

data "aws_caller_identity" "current" {}

locals {
  account_id   = data.aws_caller_identity.current.account_id
  bucket_name  = var.bucket_name != "" ? var.bucket_name : "${var.name_prefix}-${var.environment}-${local.account_id}"
  catalog_name = var.catalog_name != "" ? var.catalog_name : "${var.name_prefix}_${var.environment}"
  role_name    = "${var.name_prefix}-${var.environment}-uc-access"
  role_arn     = "arn:aws:iam::${local.account_id}:role/${local.role_name}"
  tags = merge({
    project     = "databricks-rag"
    environment = var.environment
    managed_by  = "terraform"
  }, var.tags)
}

# ------------------------------------------------------------------ S3 bucket
resource "aws_s3_bucket" "rag" {
  bucket        = local.bucket_name
  force_destroy = var.force_destroy
}

resource "aws_s3_bucket_public_access_block" "rag" {
  bucket                  = aws_s3_bucket.rag.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "rag" {
  bucket = aws_s3_bucket.rag.id
  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_versioning" "rag" {
  bucket = aws_s3_bucket.rag.id
  versioning_configuration {
    status = "Enabled" # recover a deleted or overwritten document
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "rag" {
  bucket = aws_s3_bucket.rag.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256" # switch to aws:kms + kms_master_key_id for a customer-managed key
    }
    bucket_key_enabled = true
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "rag" {
  bucket = aws_s3_bucket.rag.id
  rule {
    id     = "expire-old-versions"
    status = "Enabled"
    filter {}
    noncurrent_version_expiration {
      noncurrent_days = 30
    }
    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }
}

# ------------------------------------------------------------------ Unity Catalog storage credential
# Chicken-and-egg: the IAM trust policy needs the external ID that Databricks generates when
# the credential is created, and the credential needs the role ARN. We create the credential
# with the (predictable) role ARN first, then the role with the right trust policy.
resource "databricks_storage_credential" "rag" {
  name    = "${var.name_prefix}-${var.environment}-s3"
  comment = "Access to s3://${local.bucket_name} (managed by Terraform)"
  aws_iam_role {
    role_arn = local.role_arn
  }
  # The role does not exist yet at this point; validation happens on the external location.
  skip_validation = true
  force_destroy   = var.force_destroy
}

# Trust policy: the Databricks Unity Catalog master role may assume this role with our
# external ID, and the role may assume itself (required by Databricks).
data "databricks_aws_unity_catalog_assume_role_policy" "rag" {
  aws_account_id = local.account_id
  role_name      = local.role_name
  external_id    = databricks_storage_credential.rag.aws_iam_role[0].external_id
}

# Permissions: read/write this bucket only, plus file-event setup (SNS/SQS named csms-*)
data "databricks_aws_unity_catalog_policy" "rag" {
  aws_account_id = local.account_id
  bucket_name    = aws_s3_bucket.rag.id
  role_name      = local.role_name
}

resource "aws_iam_policy" "uc_access" {
  name   = "${local.role_name}-policy"
  policy = data.databricks_aws_unity_catalog_policy.rag.json
}

resource "aws_iam_role" "uc_access" {
  name               = local.role_name
  assume_role_policy = data.databricks_aws_unity_catalog_assume_role_policy.rag.json
}

resource "aws_iam_role_policy_attachment" "uc_access" {
  role       = aws_iam_role.uc_access.name
  policy_arn = aws_iam_policy.uc_access.arn
}

# IAM is eventually consistent: give the new role a moment before Databricks validates it
resource "time_sleep" "iam_propagation" {
  depends_on      = [aws_iam_role_policy_attachment.uc_access]
  create_duration = "30s"
}

# ------------------------------------------------------------------ Unity Catalog objects (same on Azure)
module "uc" {
  source = "../modules/uc_rag"

  environment               = var.environment
  name_prefix               = var.name_prefix
  storage_url               = "s3://${aws_s3_bucket.rag.id}"
  storage_credential_name   = databricks_storage_credential.rag.name
  catalog_name              = local.catalog_name
  create_ai_search_endpoint = var.create_ai_search_endpoint
  enable_file_events        = var.enable_file_events
  reader_groups             = var.reader_groups
  uploader_groups           = var.uploader_groups
  force_destroy             = var.force_destroy

  depends_on = [time_sleep.iam_propagation]
}
