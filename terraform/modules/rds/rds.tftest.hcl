mock_provider "aws" {}

run "rds_configuration" {
  command = plan

  variables {
    identifier    = "dependency-agent-test-postgres"
    database_name = "dependency_agent"

    master_username = "dependency_admin"
    engine_version  = "16"
    instance_class  = "db.t3.micro"

    allocated_storage = 20

    subnet_ids = [
      "subnet-test-001",
      "subnet-test-002"
    ]

    vpc_id = "vpc-test-001"

    allowed_security_group_ids = [
      "sg-test-001"
    ]

    tags = {
      Project = "dependency-agent-test"
    }
  }

  assert {
    condition     = aws_db_instance.main.engine == "postgres"
    error_message = "RDS must use PostgreSQL."
  }

  assert {
    condition     = aws_db_instance.main.storage_encrypted == true
    error_message = "RDS storage encryption must be enabled."
  }

  assert {
    condition     = aws_db_instance.main.publicly_accessible == false
    error_message = "RDS must not be publicly accessible."
  }

  assert {
    condition     = aws_db_instance.main.deletion_protection == true
    error_message = "RDS deletion protection must be enabled."
  }

  assert {
    condition     = aws_db_instance.main.backup_retention_period == 7
    error_message = "RDS must retain automated backups for seven days."
  }

  assert {
    condition     = aws_db_instance.main.manage_master_user_password == true
    error_message = "RDS must use AWS-managed master credentials."
  }

  assert {
    condition     = length(aws_db_subnet_group.main.subnet_ids) == 2
    error_message = "RDS must use two private subnets."
  }

  assert {
    condition     = one(aws_security_group.database.ingress).from_port == 5432
    error_message = "Database ingress must use PostgreSQL port 5432."
  }

  assert {
    condition = (
      one(aws_security_group.database.ingress).security_groups
      == toset(["sg-test-001"])
    )

    error_message = "Database access must be restricted to approved security groups."
  }
}