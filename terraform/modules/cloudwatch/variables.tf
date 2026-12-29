variable "name_prefix" {
  description = "Prefix for CloudWatch resources."
  type        = string
}

variable "application_log_retention_days" {
  description = "Application log retention period."
  type        = number
  default     = 30
}

variable "tags" {
  description = "Common resource tags."
  type        = map(string)
  default     = {}
}

variable "eks_cluster_name" {
  description = "EKS cluster name for control-plane logging."
  type        = string
}

variable "kms_key_arn" {
  description = "Optional KMS key ARN for CloudWatch log encryption."
  type        = string
  default     = null
  nullable    = true
}