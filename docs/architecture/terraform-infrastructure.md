
# Terraform AWS Infrastructure Architecture

## Architecture Diagram

flowchart TB
    TF["Terraform Infrastructure as Code"]

    subgraph AWS["AWS Cloud"]
        subgraph VPC["VPC - 10.0.0.0/16"]
            IGW["Internet Gateway"]

            subgraph PUBLIC["Public Subnets - 2 Availability Zones"]
                PUB1["Public Subnet AZ-1"]
                PUB2["Public Subnet AZ-2"]
            end

            subgraph PRIVATE["Private Subnets - 2 Availability Zones"]
                NODE["EKS Managed Node Group<br/>t3.small"]
                RDS["Amazon RDS<br/>PostgreSQL 16<br/>Encrypted Storage"]
            end
        end

        CONTROL["Amazon EKS Control Plane<br/>AWS-managed<br/>Private API Endpoint"]
        ECR["Amazon ECR<br/>Container Registry"]
        IAM["AWS IAM<br/>Cluster and Node Roles<br/>VPC CNI Role"]
        KMS["AWS KMS<br/>EKS Secrets Encryption"]
        CW["Amazon CloudWatch<br/>Application Logs<br/>Worker Logs<br/>EKS Control Plane Logs"]
    end

    TF --> VPC
    TF --> ECR
    TF --> IAM
    TF --> KMS
    TF --> CW
    TF --> RDS
    TF --> CONTROL

    IGW --> PUB1
    IGW --> PUB2

    CONTROL --> NODE
    NODE --> RDS
    ECR -.-> NODE
    IAM --> CONTROL
    IAM --> NODE
    KMS --> CONTROL
    CONTROL --> CW
    NODE --> CW

## Infrastructure Components

| Component | Purpose |
|---|---|
| VPC | Isolated AWS network |
| Public subnets | Public-facing network placement |
| Private subnets | EKS and database network placement |
| Internet Gateway | Internet connectivity for public subnet routes |
| Amazon EKS | Kubernetes orchestration |
| Managed Node Group | Runs application workloads |
| Amazon ECR | Container image registry |
| AWS IAM | Service roles and permissions |
| Amazon RDS | Managed PostgreSQL database |
| AWS KMS | EKS secrets encryption |
| Amazon CloudWatch | Application and infrastructure logging |

## Security Configuration

- EKS Kubernetes API endpoint is private.
- EKS secrets encryption uses AWS KMS.
- ECR image scanning on push is enabled.
- ECR image tags are immutable.
- RDS storage encryption is enabled.
- RDS is not publicly accessible.
- RDS access is restricted through security-group rules.
- RDS deletion protection is enabled.
- VPC default security group restricts inbound and outbound traffic.

## Deployment Status

**Status: Infrastructure as Code implemented and locally validated.**

The Terraform configuration has passed:

- Terraform formatting checks.
- Terraform validation.
- Six Terraform module tests.
- Checkov security scanning.

The AWS resources have not been provisioned or live-tested. This architecture represents the Terraform configuration, not a running AWS deployment.

The private subnet configuration currently has no NAT Gateway or configured VPC endpoints. Internet-dependent workloads and private-subnet image pulls would therefore require additional connectivity configuration before deployment.
