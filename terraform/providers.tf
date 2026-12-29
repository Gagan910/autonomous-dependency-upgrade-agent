provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = "dependency-upgrade-agent"
      Environment = var.environment
      ManagedBy   = "Terraform"
    }
  }
}