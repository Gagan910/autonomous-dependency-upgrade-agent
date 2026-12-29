variable "identifier" {
  description = "RDS database identifier."
  type        = string
}

variable "database_name" {
  description = "Initial PostgreSQL database name."
  type        = string
}

variable "master_username" {
  description = "RDS master username."
  type        = string
  default     = "dependency_admin"
}

variable "engine_version" {
  description = "PostgreSQL engine version."
  type        = string
  default     = "16"
}

variable "instance_class" {
  description = "RDS instance class."
  type        = string
  default     = "db.t3.micro"
}

variable "allocated_storage" {
  description = "Allocated database storage in GB."
  type        = number
  default     = 20
}

variable "subnet_ids" {
  description = "Private subnet IDs for RDS."
  type        = list(string)
}

variable "vpc_id" {
  description = "VPC ID for database security group."
  type        = string
}

variable "allowed_security_group_ids" {
  description = "Security groups allowed to access PostgreSQL."
  type        = list(string)
  default     = []
}

variable "tags" {
  description = "Common resource tags."
  type        = map(string)
  default     = {}
}