locals {
  project_name = "dependency-upgrade-agent"
  name_prefix  = "${local.project_name}-${var.environment}"

  common_tags = {
    Project     = local.project_name
    Environment = var.environment
    ManagedBy   = "Terraform"
  }
}

module "networking" {
  source = "./modules/networking"

  name_prefix = local.name_prefix
  vpc_cidr    = "10.0.0.0/16"

  availability_zones = [
    "ap-south-1a",
    "ap-south-1b"
  ]

  public_subnet_cidrs = [
    "10.0.1.0/24",
    "10.0.2.0/24"
  ]

  private_subnet_cidrs = [
    "10.0.11.0/24",
    "10.0.12.0/24"
  ]

  tags = local.common_tags
}

module "ecr" {
  source = "./modules/ecr"

  name                  = "${local.name_prefix}-images"
  image_retention_count = 10

  tags = local.common_tags
}

module "iam" {
  source = "./modules/iam"

  name_prefix = local.name_prefix
  tags        = local.common_tags
}

module "cloudwatch" {
  source = "./modules/cloudwatch"

  name_prefix = local.name_prefix

  application_log_retention_days = 30
  eks_cluster_name               = "${local.name_prefix}-cluster"
  kms_key_arn                    = null

  tags = local.common_tags
}

module "eks" {
  source = "./modules/eks"

  cluster_name       = "${local.name_prefix}-cluster"
  kubernetes_version = "1.34"

  subnet_ids = module.networking.private_subnet_ids

  cluster_role_arn = module.iam.eks_cluster_role_arn
  node_role_arn    = module.iam.eks_node_role_arn

  node_instance_types = ["t3.small"]

  desired_nodes = 1
  min_nodes     = 1
  max_nodes     = 2

  tags = local.common_tags

  depends_on = [
    module.iam,
    module.cloudwatch
  ]
}

module "rds" {
  source = "./modules/rds"

  identifier    = "${local.name_prefix}-postgres"
  database_name = "dependency_agent"

  engine_version    = "16"
  instance_class    = "db.t3.micro"
  allocated_storage = 20

  subnet_ids = module.networking.private_subnet_ids
  vpc_id     = module.networking.vpc_id

  allowed_security_group_ids = [
    module.eks.cluster_security_group_id
  ]

  tags = local.common_tags
}