output "application_log_group_name" {
  description = "Application CloudWatch log group."
  value       = aws_cloudwatch_log_group.application.name
}

output "worker_log_group_name" {
  description = "Worker CloudWatch log group."
  value       = aws_cloudwatch_log_group.worker.name
}

output "outbox_log_group_name" {
  description = "Outbox publisher CloudWatch log group."
  value       = aws_cloudwatch_log_group.outbox.name
}

output "eks_control_plane_log_group_name" {
  description = "EKS control-plane CloudWatch log group."
  value       = aws_cloudwatch_log_group.eks_control_plane.name
}