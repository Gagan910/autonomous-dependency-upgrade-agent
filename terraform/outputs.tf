output "vpc_id" {
  description = "VPC ID created for the dependency agent."
  value       = module.networking.vpc_id
}

output "public_subnet_ids" {
  description = "Public subnet IDs."
  value       = module.networking.public_subnet_ids
}

output "private_subnet_ids" {
  description = "Private subnet IDs."
  value       = module.networking.private_subnet_ids
}

output "eks_cluster_role_arn" {
  description = "EKS cluster IAM role ARN."
  value       = module.iam.eks_cluster_role_arn
}

output "eks_node_role_arn" {
  description = "EKS worker node IAM role ARN."
  value       = module.iam.eks_node_role_arn
}

output "eks_cluster_name" {
  description = "EKS cluster name."
  value       = module.eks.cluster_name
}

output "eks_cluster_endpoint" {
  description = "EKS API server endpoint."
  value       = module.eks.cluster_endpoint
}

output "eks_node_group_arn" {
  description = "EKS managed node group ARN."
  value       = module.eks.node_group_arn
}

output "eks_kms_key_arn" {
  description = "EKS secrets encryption key ARN."
  value       = module.eks.kms_key_arn
}

output "rds_endpoint" {
  description = "PostgreSQL RDS endpoint."
  value       = module.rds.database_endpoint
}

output "rds_port" {
  description = "PostgreSQL RDS port."
  value       = module.rds.database_port
}

output "rds_security_group_id" {
  description = "RDS security group ID."
  value       = module.rds.database_security_group_id
}

output "application_log_group_name" {
  description = "Application CloudWatch log group."
  value       = module.cloudwatch.application_log_group_name
}

output "worker_log_group_name" {
  description = "Worker CloudWatch log group."
  value       = module.cloudwatch.worker_log_group_name
}

output "outbox_log_group_name" {
  description = "Outbox publisher CloudWatch log group."
  value       = module.cloudwatch.outbox_log_group_name
}

output "eks_control_plane_log_group_name" {
  description = "EKS control-plane CloudWatch log group."
  value       = module.cloudwatch.eks_control_plane_log_group_name
}

output "vpc_cni_role_arn" {
  description = "Dedicated VPC CNI IAM role ARN."
  value       = module.eks.vpc_cni_role_arn
}

output "eks_oidc_provider_arn" {
  description = "EKS OIDC provider ARN."
  value       = module.eks.oidc_provider_arn
}

output "eks_oidc_issuer_url" {
  description = "EKS OIDC issuer URL."
  value       = module.eks.oidc_issuer_url
}