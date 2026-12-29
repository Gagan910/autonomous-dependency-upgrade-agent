mock_provider "aws" {}

mock_provider "tls" {}

run "eks_configuration" {
  command = plan

  variables {
    cluster_name       = "dependency-agent-test-cluster"
    kubernetes_version = "1.34"

    subnet_ids = [
      "subnet-test-001",
      "subnet-test-002"
    ]

    cluster_role_arn = "arn:aws:iam::123456789012:role/test-cluster-role"
    node_role_arn    = "arn:aws:iam::123456789012:role/test-node-role"

    node_instance_types = ["t3.small"]

    desired_nodes = 1
    min_nodes     = 1
    max_nodes     = 2

    tags = {
      Project = "dependency-agent-test"
    }
  }

  override_data {
    target = data.tls_certificate.eks

    values = {
      certificates = [
        {
          sha1_fingerprint = "0123456789abcdef0123456789abcdef01234567"
        }
      ]
    }
  }

  assert {
    condition     = aws_eks_cluster.main.name == "dependency-agent-test-cluster"
    error_message = "Incorrect EKS cluster name."
  }

  assert {
    condition     = aws_eks_cluster.main.vpc_config[0].endpoint_private_access == true
    error_message = "EKS private endpoint access must be enabled."
  }

  assert {
    condition     = aws_eks_cluster.main.vpc_config[0].endpoint_public_access == false
    error_message = "EKS public endpoint access must be disabled."
  }

  assert {
    condition     = aws_eks_node_group.main.scaling_config[0].desired_size == 1
    error_message = "EKS desired node count must be one."
  }

  assert {
    condition     = aws_iam_role.vpc_cni.name == "dependency-agent-test-cluster-vpc-cni-role"
    error_message = "Dedicated VPC CNI IAM role was not configured correctly."
  }

  assert {
    condition     = aws_eks_addon.vpc_cni.addon_name == "vpc-cni"
    error_message = "VPC CNI add-on is missing."
  }

  assert {
    condition     = aws_eks_addon.coredns.addon_name == "coredns"
    error_message = "CoreDNS add-on is missing."
  }

  assert {
    condition     = aws_eks_addon.kube_proxy.addon_name == "kube-proxy"
    error_message = "kube-proxy add-on is missing."
  }
}