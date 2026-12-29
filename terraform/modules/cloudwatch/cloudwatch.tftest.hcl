mock_provider "aws" {}

run "cloudwatch_configuration" {
  command = plan

  variables {
    name_prefix = "dependency-agent-test"

    application_log_retention_days = 30
    eks_cluster_name               = "dependency-agent-test-cluster"

    tags = {
      Project = "dependency-agent-test"
    }
  }

  assert {
    condition = (
      aws_cloudwatch_log_group.application.name
      == "/dependency-agent-test/application"
    )

    error_message = "Incorrect application log group name."
  }

  assert {
    condition = (
      aws_cloudwatch_log_group.worker.name
      == "/dependency-agent-test/worker"
    )

    error_message = "Incorrect worker log group name."
  }

  assert {
    condition = (
      aws_cloudwatch_log_group.outbox.name
      == "/dependency-agent-test/outbox-publisher"
    )

    error_message = "Incorrect outbox log group name."
  }

  assert {
    condition = (
      aws_cloudwatch_log_group.eks_control_plane.name
      == "/aws/eks/dependency-agent-test-cluster/cluster"
    )

    error_message = "Incorrect EKS control-plane log group name."
  }

  assert {
    condition = (
      aws_cloudwatch_log_group.application.retention_in_days == 30
    )

    error_message = "Application logs must have 30-day retention."
  }

  assert {
    condition = (
      aws_cloudwatch_log_group.eks_control_plane.retention_in_days == 30
    )

    error_message = "EKS control-plane logs must have 30-day retention."
  }
}