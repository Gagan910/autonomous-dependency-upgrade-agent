# Autonomous Dependency Upgrade & Repair Agent

An AI-powered dependency management platform that analyzes Python repositories, identifies outdated and vulnerable dependencies, generates upgrade plans, detects compatibility conflicts, and supports controlled dependency repair through a multi-agent workflow.

The platform combines **Django REST Framework, LangGraph, MCP, Apache Kafka, PostgreSQL, Docker, Kubernetes, and Terraform** to provide an asynchronous and fault-tolerant dependency analysis and repair system.

---

## Key Features

- **Repository Integration:** Register and analyze GitHub repositories.
- **Dependency Discovery:** Parse dependency files and identify declared package versions.
- **Vulnerability Analysis:** Identify known security vulnerabilities using vulnerability data sources.
- **Multi-Agent Orchestration:** Coordinate specialized agents using LangGraph.
- **Upgrade Planning:** Generate dependency upgrade plans and assess compatibility.
- **Conflict Detection:** Identify dependency and version constraint conflicts.
- **Automated Repair:** Propose dependency file changes and validate upgrade plans.
- **Human Approval:** Support review and approval before applying sensitive dependency changes.
- **Candidate Shortlisting:** Limit manual constraint review to the two nearest compatible stable upgrade candidates per package and dependency file.
- **Automated Validation:** Validate approved upgrade candidates and record validation outcomes and execution duration.
- **Evaluation Metrics:** Expose repository-level validation counts, success/failure rates, and average validation duration.
- **Asynchronous Processing:** Process analysis jobs through Apache Kafka.
- **Transactional Outbox:** Reliably publish database-backed events to Kafka.
- **Workflow Persistence:** Use PostgreSQL-backed LangGraph checkpointing for workflow recovery.
- **MCP Integration:** Expose tools through a Model Context Protocol server.
- **Containerization:** Package the application using Docker.
- **Kubernetes Deployment:** Run application services using Kubernetes manifests.
- **Infrastructure as Code:** Define AWS infrastructure using Terraform.

---

## Architecture

### Application Architecture

The application uses a multi-agent workflow coordinated by LangGraph.

For the detailed diagram, see:

[Application Architecture](docs/architecture/application-architecture.md)

### Terraform Infrastructure Architecture

AWS infrastructure is defined through reusable Terraform modules.

[Terraform Infrastructure Architecture](docs/architecture/terraform-infrastructure.md)

**Important:** Terraform infrastructure has been implemented and locally validated. AWS resources have not been provisioned or live-tested.

---

## Technology Stack

| Component | Technology |
|---|---|
| Programming Language | Python 3.12 |
| Backend Framework | Django 5.2 |
| API Framework | Django REST Framework |
| Multi-Agent Orchestration | LangGraph |
| LLM Integration | Groq |
| Model Context Protocol | MCP |
| Message Broker | Apache Kafka 4.1.1 |
| Database | PostgreSQL |
| Workflow Checkpointing | LangGraph Postgres Checkpointer |
| Containerization | Docker |
| Orchestration | Kubernetes |
| Infrastructure as Code | Terraform |
| Infrastructure Security Scanning | Checkov |
| Testing | pytest |
| CI/CD | GitHub Actions |

---

## Multi-Agent Workflow

The application contains specialized agents responsible for different stages of dependency analysis and repair.

| Agent | Responsibility |
|---|---|
| Supervisor Agent | Coordinates the workflow and delegates tasks |
| Repository Agent | Analyzes repository information |
| Security Agent | Performs vulnerability analysis |
| Upgrade Agent | Develops dependency upgrade plans |
| Conflict Agent | Identifies dependency conflicts |
| Validation Agent | Validates proposed changes |
| Approval Agent | Supports human review and approval |

LangGraph coordinates the agents and maintains workflow state through PostgreSQL checkpointing.

---

## Project Structure

```text
dependency-upgrade-agent/
│
├── config/
│   ├── settings.py
│   ├── urls.py
│   ├── asgi.py
│   └── wsgi.py
│
├── repositories/
│   ├── agents/
│   │   ├── approval_agent.py
│   │   ├── conflict_agent.py
│   │   ├── graph.py
│   │   ├── nodes.py
│   │   ├── repository_agent.py
│   │   ├── security_agent.py
│   │   ├── supervisor_agent.py
│   │   ├── upgrade_agent.py
│   │   └── validation_agent.py
│   │
│   ├── management/
│   │   └── commands/
│   │       ├── run_kafka_outbox_publisher.py
│   │       └── run_kafka_worker.py
│   │
│   ├── services/
│   ├── tests/
│   ├── migrations/
│   ├── models.py
│   ├── serializers.py
│   ├── urls.py
│   └── views.py
│
├── mcp_server/
│   ├── server.py
│   └── tools/
│
├── src/
│   └── checkpointer.py
│
├── k8s/
│   ├── configmap.yaml
│   ├── django-api.yaml
│   ├── django-deployment.yaml
│   ├── django-service.yaml
│   ├── kafka.yaml
│   ├── kafka-outbox-publisher.yaml
│   ├── kafka-worker.yaml
│   ├── namespace.yaml
│   ├── postgres.yaml
│   ├── secret.yaml
│   ├── outbox-deployment.yaml
│   └── worker-deployment.yaml
│
├── terraform/
│   ├── environments/
│   ├── modules/
│   ├── tests/
│   ├── main.tf
│   ├── providers.tf
│   ├── variables.tf
│   └── outputs.tf
│
├── docs/
│   └── architecture/
│
├── scripts/
├── Dockerfile
├── docker-compose.kafka.yml
├── manage.py
├── requirements.txt
├── pytest.ini
└── README.md
```

---

## Getting Started

### Prerequisites

Install the following:

- Python 3.12
- PostgreSQL
- Apache Kafka 4.1.1 (or Docker Desktop)
- Git
- Docker Desktop (for containerized execution)
- Kubernetes support through Docker Desktop (for local Kubernetes deployment)

### 1. Clone the Repository

```bash
git clone https://github.com/Gagan910/autonomous-dependency-upgrade-agent.git

cd autonomous-dependency-upgrade-agent
```

### 2. Create a Virtual Environment

```bash
python -m venv .venv
```

Activate it on Windows:

```powershell
.venv\Scripts\Activate.ps1
```

### 3. Install Dependencies

```bash
python -m pip install --upgrade pip

pip install -r requirements.txt
```

### 4. Configure Environment Variables

Create a `.env` file in the project root.

Configure the following variables:

```env
DJANGO_SECRET_KEY=your_django_secret_key
DJANGO_DEBUG=False
ALLOWED_HOSTS=localhost,127.0.0.1

DB_NAME=dependency_agent
DB_USER=your_database_user
DB_PASSWORD=your_database_password
DB_HOST=localhost
DB_PORT=5432

DATABASE_URL=postgresql://your_database_user:your_database_password@localhost:5432/dependency_agent

GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=your_supported_groq_model

GITHUB_TOKEN=your_github_token

KAFKA_BOOTSTRAP_SERVERS=localhost:9092
KAFKA_DEPENDENCY_ANALYSIS_TOPIC=dependency-analysis-jobs
KAFKA_CONSUMER_GROUP=dependency-analysis-workers
KAFKA_JOB_LEASE_SECONDS=300
```

Use your own credentials and a supported Groq model.

**Security:** Never commit `.env` or expose API keys, database passwords, or Django secret keys.

### 5. Configure PostgreSQL

Create a PostgreSQL database and user matching the values configured in `.env`.

The application uses the `DB_*` variables for Django database connectivity and `DATABASE_URL` for LangGraph checkpoint persistence.

### 6. Apply Database Migrations

```bash
python manage.py migrate
```

### 7. Run Django

```bash
python manage.py runserver
```

The development API will be available at:

```text
http://127.0.0.1:8000/
```

---

## API Endpoints

All application endpoints are available under:

```text
/api/repositories/
```

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `register/` | Register a GitHub repository |
| POST | `<repository_id>/scan/` | Discover and scan dependency files |
| POST | `<repository_id>/vulnerabilities/scan/` | Scan dependencies against OSV |
| POST | `<repository_id>/dependencies/<dependency_id>/upgrade-plan/` | Generate dependency upgrade candidates |
| POST | `<repository_id>/constraint-proposals/` | Queue asynchronous multi-agent analysis |
| POST | `<repository_id>/constraint-proposals/<approval_id>/review/` | Approve or reject a proposed constraint change |
| GET | `<repository_id>/analysis-runs/<analysis_run_id>/` | Retrieve analysis run status |
| GET | `<repository_id>/evaluation/` | Retrieve repository upgrade-validation metrics |

### 1. Register a GitHub repository

**Request**

```http
POST /api/repositories/register/
Content-Type: application/json
```

```json
{
  "owner": "psf",
  "repo": "requests"
}
```

**cURL**

```bash
curl -X POST http://127.0.0.1:8000/api/repositories/register/ \
  -H "Content-Type: application/json" \
  -d '{"owner":"psf","repo":"requests"}'
```

The API validates the GitHub repository and returns its registered repository record.

### 2. Scan repository dependencies

```bash
curl -X POST http://127.0.0.1:8000/api/repositories/1/scan/
```

The scan discovers supported dependency files, including:

- `requirements.txt`
- `pyproject.toml`
- `Pipfile`
- `poetry.lock`
- `uv.lock`

The response includes scanned file information, dependency counts, and dependency conflict analysis.

### 3. Scan for known vulnerabilities

```bash
curl -X POST http://127.0.0.1:8000/api/repositories/1/vulnerabilities/scan/
```

The vulnerability scanner uses the OSV API to identify known vulnerabilities in repository dependencies.

The response includes dependency scan statistics and vulnerability details, including available OSV identifiers, severity, and fixed versions. Dependencies without an exact declared or resolved version are reported as skipped; a zero-vulnerability result applies only to dependencies that were actually scanned.

### 4. Generate a dependency upgrade plan

```http
POST /api/repositories/1/dependencies/1/upgrade-plan/
Content-Type: application/json
```

Example request:

```json
{
  "target_python_version": "3.12"
}
```

Alternatively, provide a target environment:

```json
{
  "target_environment": {
    "python_version": "3.12",
    "operating_system": "linux",
    "architecture": "x86_64"
  }
}
```

The planner evaluates available PyPI releases, Python compatibility, distribution artifact compatibility, and dependency impact.

Upgrade candidates are classified according to their compatibility and review requirements. A newer release is not automatically considered safe to install.

### 5. Trigger asynchronous multi-agent analysis

```bash
curl -X POST http://127.0.0.1:8000/api/repositories/1/constraint-proposals/
```

This endpoint queues a dependency analysis job through the transactional outbox.

A successful request returns HTTP `202 Accepted` with:

- `repository_id`
- `analysis_run_id`
- `thread_id`
- Workflow status
- Outbox event information

Kafka workers process the queued analysis job.

### 6. Check analysis status

```bash
curl http://127.0.0.1:8000/api/repositories/1/analysis-runs/1/
```

The response includes the analysis run status, error information, start time, and completion time.

Possible workflow statuses include:

- `running`
- `waiting_for_approval`
- `completed`
- `failed`

### 7. Retrieve upgrade evaluation metrics

```bash
curl http://127.0.0.1:8000/api/repositories/1/evaluation/
```

The response reports the number of recorded validations, successful and failed validations, success and failure rates, and average validation duration. Metrics are scoped to the selected repository and reflect only validations recorded in that database.

### 8. Review a proposed dependency change

Approve a proposal:

```bash
curl -X POST http://127.0.0.1:8000/api/repositories/1/constraint-proposals/1/review/ \
  -H "Content-Type: application/json" \
  -d '{
    "decision": "approved",
    "reviewed_by": "developer",
    "review_comment": "Reviewed and approved."
  }'
```

Reject a proposal by changing `decision` to `rejected`.

The workflow waits until all pending proposals associated with the analysis run have been reviewed before resuming the interrupted LangGraph execution.

### Django administration

Django administration is available at:

```text
/admin/
```



## Apache Kafka

The application uses Kafka for asynchronous dependency analysis jobs.

The Kafka Docker Compose configuration is:

```text
docker-compose.kafka.yml
```

Start Kafka:

```bash
docker compose -f docker-compose.kafka.yml up -d
```

The default broker address is:

```text
localhost:9092
```

The default topic is:

```text
dependency-analysis-jobs
```

The application includes:

- Kafka producer and consumer services.
- Transactional outbox event publishing.
- Background Kafka workers.
- Job lease and recovery handling.

The Django management commands are:

```bash
python manage.py run_kafka_outbox_publisher
```

```bash
python manage.py run_kafka_worker
```

Run the publisher and worker as separate processes.

---

## Docker

Build the application image:

```bash
docker build -t dependency-upgrade-agent .
```

The Docker image runs the Django application through Gunicorn.

The Kafka Compose file is a separate broker configuration; it does not by itself start the complete application stack.

---

## Kubernetes

Kubernetes manifests are maintained in:

```text
k8s/
```

The deployment configuration covers:

- Django API
- PostgreSQL
- Apache Kafka
- Kafka worker
- Kafka outbox publisher

Local Kubernetes deployment has been tested using Docker Desktop Kubernetes.

The deployment requires correctly configured environment secrets and application configuration before applying manifests.

---

## Terraform Infrastructure

The Terraform configuration is maintained in:

```text
terraform/
```

The infrastructure modules cover:

- Amazon VPC and networking
- Amazon EKS
- Amazon ECR
- AWS IAM
- Amazon RDS
- AWS KMS
- Amazon CloudWatch

### Local Terraform Validation

From the Terraform directory:

```bash
cd terraform
```

Format:

```bash
terraform fmt -check -recursive
```

Initialize without configuring a remote backend:

```bash
terraform init -backend=false
```

Validate:

```bash
terraform validate
```

Run Terraform tests:

```bash
terraform test
```

Run Checkov:

```bash
checkov -d . --framework terraform
```

**Deployment status:** Terraform configuration has passed local formatting, validation, module tests, and security scanning. AWS infrastructure has not been deployed. No live AWS deployment or production readiness is claimed.

---

## Testing

The project includes automated tests covering:

- Agent orchestration
- Repository analysis
- Dependency parsing
- Vulnerability detection
- Upgrade planning
- Conflict detection
- Human approval workflows
- Kafka producer and consumer
- Transactional outbox
- Checkpoint recovery
- MCP integration
- API endpoints
- Upgrade candidate shortlisting and evaluation metrics

Run the test suite:

```bash
pytest -v
```

**Latest local verification:** 514 tests passed.

Run Django system checks:

```bash
python manage.py check
```

Check for missing migrations:

```bash
python manage.py makemigrations --check --dry-run
```

---

## CI/CD

GitHub Actions workflows are maintained in:

```text
.github/workflows/
```

The project uses automated workflows for:

- Python application testing
- PostgreSQL-backed CI tests
- Django system checks
- Migration validation
- Terraform formatting and validation
- Terraform module tests
- Checkov security scanning

---

## Security Considerations

- Credentials are provided through environment variables.
- `.env` files must not be committed.
- PostgreSQL-backed workflow checkpointing supports recovery.
- Human approval is supported for sensitive dependency changes.
- Terraform security scanning is integrated into CI.
- AWS infrastructure deployment is not currently enabled as a live service.

---

## Current Project Status

| Area | Status |
|---|---|
| Django REST API | Implemented |
| Upgrade candidate shortlisting | Implemented and tested |
| Automated upgrade validation and evaluation metrics | Implemented |
| Multi-Agent Workflow | Implemented |
| LangGraph Checkpointing | Implemented |
| MCP Server | Implemented |
| Kafka Integration | Implemented |
| Transactional Outbox | Implemented |
| PostgreSQL Integration | Implemented |
| Docker | Implemented |
| Kubernetes Local Deployment | Tested on Docker Desktop; API, repository scan, vulnerability scan, and evaluation endpoint verified |
| Terraform Modules | Implemented and locally validated |
| GitHub Actions | Configured |
| AWS Live Deployment | Not deployed |

---

## Future Improvements

- Improve deployment automation.
- Add additional dependency ecosystem support.
- Expand observability and monitoring.
- Improve the interactive demonstration experience.
- Evaluate a cost-free public demo deployment strategy.

---

## Author

**Gagan Sharma**

GitHub: [Gagan910](https://github.com/Gagan910)

Project Repository: [Autonomous Dependency Upgrade & Repair Agent](https://github.com/Gagan910/autonomous-dependency-upgrade-agent)
