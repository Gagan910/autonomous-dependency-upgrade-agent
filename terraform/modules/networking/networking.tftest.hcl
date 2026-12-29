mock_provider "aws" {}

run "networking_configuration" {
  command = plan

  variables {
    name_prefix = "dependency-agent-test"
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

    tags = {
      Project = "dependency-agent-test"
    }
  }

  assert {
    condition     = aws_vpc.main.cidr_block == "10.0.0.0/16"
    error_message = "The VPC CIDR must be 10.0.0.0/16."
  }

  assert {
    condition     = length(aws_subnet.public) == 2
    error_message = "The networking module must create two public subnets."
  }

  assert {
    condition     = length(aws_subnet.private) == 2
    error_message = "The networking module must create two private subnets."
  }
}