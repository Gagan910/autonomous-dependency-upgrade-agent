output "cluster_name" {
  description = "EKS cluster name."
  value       = aws_eks_cluster.main.name
}

output "cluster_endpoint" {
  description = "EKS API server endpoint."
  value       = aws_eks_cluster.main.endpoint
}

output "cluster_certificate_authority" {
  description = "EKS certificate authority data."
  value       = aws_eks_cluster.main.certificate_authority[0].data
}

output "node_group_arn" {
  description = "EKS managed node group ARN."
  value       = aws_eks_node_group.main.arn
}

output "kms_key_arn" {
  description = "KMS encryption key ARN."
  value       = aws_kms_key.eks.arn
}

output "cluster_security_group_id" {
  description = "EKS cluster security group ID."
  value       = aws_eks_cluster.main.vpc_config[0].cluster_security_group_id
}

output "vpc_cni_role_arn" {
  description = "Dedicated IAM role ARN for the VPC CNI add-on."
  value       = aws_iam_role.vpc_cni.arn
}

output "oidc_provider_arn" {
  description = "EKS OIDC provider ARN."
  value       = aws_iam_openid_connect_provider.eks.arn
}

output "oidc_issuer_url" {
  description = "EKS OIDC issuer URL."
  value       = aws_eks_cluster.main.identity[0].oidc[0].issuer
}