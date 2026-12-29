
# Application Architecture

```mermaid
flowchart TB
    U["User / Developer"] --> API["Django REST Framework API"]

    API --> ORCH["LangGraph Multi-Agent Orchestrator"]

    ORCH --> SUP["Supervisor Agent"]

    SUP --> DEP["Dependency Analysis Agent"]
    SUP --> SEC["Security / Vulnerability Analysis"]
    SUP --> REPAIR["Upgrade & Repair Agent"]

    ORCH <--> MCP["MCP Server"]
    MCP --> TOOLS["MCP Tools"]

    ORCH <--> PG["PostgreSQL Database"]
    ORCH <--> CP["LangGraph Checkpointer"]

    API --> OUTBOX["Transactional Outbox"]

    OUTBOX --> PUB["Kafka Outbox Publisher"]
    PUB --> KAFKA["Apache Kafka"]

    KAFKA --> WORKER["Kafka Worker"]
    WORKER --> ORCH

    ORCH --> APPROVAL["Human Approval / Review"]
    APPROVAL --> ORCH

    ORCH --> RESULT["Analysis / Upgrade Result"]
    RESULT --> API
    API --> U
```

## Architecture overview

- Django provides the REST API.
- LangGraph coordinates the multi-agent workflow.
- MCP exposes tools to the agent system.
- PostgreSQL stores application data and checkpoints.
- The transactional outbox publishes jobs to Kafka.
- Kafka workers process asynchronous jobs.
- Human approval is part of the workflow.
