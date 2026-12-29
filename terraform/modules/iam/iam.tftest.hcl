mock_provider "aws" {}

run "iam_configuration" {
  command = plan

  override_data {
    target = data.aws_iam_policy_document.eks_cluster_assume_role

    values = {
      json = jsonencode({
        Version = "2012-10-17"
        Statement = [{
          Effect = "Allow"
          Action = "sts:AssumeRole"
          Principal = {
            Service = "eks.amazonaws.com"
          }
        }]
      })
    }
  }

  override_data {
    target = data.aws_iam_policy_document.eks_node_assume_role

    values = {
      json = jsonencode({
        Version = "2012-10-17"
        Statement = [{
          Effect = "Allow"
          Action = "sts:AssumeRole"
          Principal = {
            Service = "ec2.amazonaws.com"
          }
        }]
      })
    }
  }

  variables {
    name_prefix = "dependency-agent-test"

    tags = {
      Project = "dependency-agent-test"
    }
  }

  assert {
    condition     = aws_iam_role.eks_cluster.name == "dependency-agent-test-eks-cluster-role"
    error_message = "Incorrect EKS cluster role name."
  }

  assert {
    condition     = aws_iam_role.eks_node.name == "dependency-agent-test-eks-node-role"
    error_message = "Incorrect EKS node role name."
  }

  assert {
    condition     = aws_iam_role_policy_attachment.eks_cluster_policy.policy_arn == "arn:aws:iam::aws:policy/AmazonEKSClusterPolicy"
    error_message = "EKS cluster policy is missing."
  }

  assert {
    condition     = aws_iam_role_policy_attachment.eks_worker_node.policy_arn == "arn:aws:iam::aws:policy/AmazonEKSWorkerNodePolicy"
    error_message = "EKS worker-node policy is missing."
  }

  assert {
    condition     = aws_iam_role_policy_attachment.ecr_read_only.policy_arn == "arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly"
    error_message = "ECR read-only policy is missing."
  }
}