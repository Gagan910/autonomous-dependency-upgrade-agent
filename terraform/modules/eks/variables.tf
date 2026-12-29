variable "cluster_name" {
  description = "EKS cluster name."
  type        = string
}

variable "kubernetes_version" {
  description = "Kubernetes version for EKS."
  type        = string
  default     = "1.34"
}

variable "subnet_ids" {
  description = "Private subnet IDs for EKS."
  type        = list(string)
}

variable "cluster_role_arn" {
  description = "IAM role ARN for EKS control plane."
  type        = string
}

variable "node_role_arn" {
  description = "IAM role ARN for EKS worker nodes."
  type        = string
}

variable "node_instance_types" {
  description = "EC2 instance types for worker nodes."
  type        = list(string)
  default     = ["t3.small"]
}

variable "desired_nodes" {
  description = "Desired worker node count."
  type        = number
  default     = 1
}

variable "min_nodes" {
  description = "Minimum worker node count."
  type        = number
  default     = 1
}

variable "max_nodes" {
  description = "Maximum worker node count."
  type        = number
  default     = 2
}

variable "tags" {
  description = "Common resource tags."
  type        = map(string)
  default     = {}
}