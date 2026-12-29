mock_provider "aws" {}

run "ecr_configuration" {
  command = plan

  variables {
    name                  = "dependency-agent-test-images"
    image_retention_count = 10

    tags = {
      Project = "dependency-agent-test"
    }
  }

  assert {
    condition     = aws_ecr_repository.main.image_tag_mutability == "IMMUTABLE"
    error_message = "ECR image tags must be immutable."
  }

  assert {
    condition     = aws_ecr_repository.main.image_scanning_configuration[0].scan_on_push == true
    error_message = "ECR image scanning must be enabled."
  }

  assert {
    condition     = aws_ecr_repository.main.encryption_configuration[0].encryption_type == "AES256"
    error_message = "ECR encryption must use AES256."
  }

  assert {
    condition     = aws_ecr_lifecycle_policy.main.repository == aws_ecr_repository.main.name
    error_message = "The lifecycle policy must target the ECR repository."
  }

  assert {
    condition     = jsondecode(aws_ecr_lifecycle_policy.main.policy).rules[0].selection.countNumber == 10
    error_message = "The ECR lifecycle policy must retain the latest 10 images."
  }
}