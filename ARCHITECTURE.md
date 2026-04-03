# XinyiAgent Architecture

## System Architecture Overview

```mermaid
graph TB
    subgraph ClientLayer["Client Layer (客户端层)"]
        CL1[Web UI]
        CL2[Mobile App]
        CL3[CLI]
        CL4[SDK/API]
    end
    
    subgraph BFFLayer["BFF Layer (服务适配层)"]
        BFF1[API Gateway]
        BFF2[Session Manager]
        BFF3[Auth Service]
        BFF4[Rate Limiter]
        BFF5[Request Router]
    end
    
    subgraph ToolServer["Tool Server Layer (工具服务层)"]
        TS1[Tool Registry]
        TS2[HTTP Tool Adapter]
        TS3[Database Tool]
        TS4[Third-party APIs]
        TS5[Custom Tools]
        TS6[Tool Cache]
        TS7[Circuit Breaker]
    end
    
    subgraph WorkerLayer["Worker Layer (LangGraph 执行层)"]
        W1[Planner Node]
        W2[Reasoning Node]
        W3[Tool Execution Node]
        W4[Human Approval Node]
        W5[Aggregator Node]
        W6[Error Handler]
        W7[Finalizer Node]
    end
    
    subgraph Infrastructure["Infrastructure"]
        INF1[Redis - Session/Cache]
        INF2[Database - State Storage]
        INF3[Message Queue]
        INF4[Monitoring - Prometheus]
        INF5[Tracing - OpenTelemetry]
        INF6[Logging - Structlog]
    end
    
    ClientLayer --> BFFLayer
    BFFLayer --> ToolServer
    ToolServer --> WorkerLayer
    WorkerLayer --> Infrastructure
    BFFLayer --> Infrastructure
```

## Execution Flow

```mermaid
sequenceDiagram
    participant C as Client
    participant BFF as BFF Layer
    participant SM as Session Manager
    participant W as Worker (LangGraph)
    participant TS as Tool Server
    participant DB as Database/Redis
    
    C->>BFF: POST /api/v1/chat
    BFF->>SM: Get/Create Session
    SM-->>BFF: Session ID
    BFF->>BFF: Rate Limit Check
    BFF->>BFF: Auth Check
    BFF->>W: Execute Task
    
    par Graph Execution
        W->>W: Planner Node
        W->>W: Reasoning Node
        W->>TS: Execute Tools
        TS->>TS: Tool Registry Lookup
        TS->>TS: Execute Tool
        TS-->>W: Tool Result
        W->>W: Human Approval (if enabled)
        Note over W: Pause for human input
        W->>W: Aggregator Node
        W->>W: Finalizer Node
    end
    
    W->>DB: Save Checkpoint
    W-->>BFF: Result
    BFF->>SM: Update Session
    BFF-->>C: Response
```

## Worker Graph Structure

### Sequential Mode

```mermaid
graph LR
    A[Start] --> B[Planner]
    B --> C[Reasoning]
    C --> D{Human Approval?}
    D -->|Yes| E[Human Approval]
    D -->|No| F[Tools]
    E --> F
    F --> G[Finalizer]
    G --> H[End]
```

### Parallel Mode

```mermaid
graph TB
    A[Start] --> B[Planner]
    B --> C[Reasoning]
    C --> D{Human Approval?}
    D -->|Yes| E[Human Approval]
    D -->|No| F[Tools - Parallel]
    E --> F
    F --> G1[Tool 1]
    F --> G2[Tool 2]
    F --> G3[Tool 3]
    G1 --> H[Aggregator]
    G2 --> H
    G3 --> H
    H --> I[Finalizer]
    I --> J[End]
```

### Conditional Execution

```mermaid
graph TD
    A[Start] --> B[Planner]
    B --> C[Reasoning]
    C --> D{Condition Check}
    D -->|Type A| E[Path A]
    D -->|Type B| F[Path B]
    D -->|Type C| G[Path C]
    E --> H[Tools A]
    F --> I[Tools B]
    G --> J[Tools C]
    H --> K[Aggregator]
    I --> K
    J --> K
    K --> L[Finalizer]
    L --> M[End]
```

## Data Models

### Message Flow

```mermaid
graph LR
    A[User Input] --> B[UserMessage]
    B --> C[Agent Processing]
    C --> D[Tool Calls]
    D --> E[ToolMessages]
    E --> F[Reasoning]
    F --> G[AssistantMessage]
    G --> H[Response]
```

### State Checkpointing

```mermaid
stateDiagram-v2
    [*] --> Pending
    Pending --> Running: Start Execution
    Running --> Checkpoint: Save State
    Checkpoint --> Running: Continue
    Running --> Paused: Human Approval
    Running --> Paused: Breakpoint Hit
    Paused --> Running: Resume
    Running --> Completed: Success
    Running --> Failed: Error
    Failed --> Running: Retry
    Completed --> [*]
    Failed --> [*]
```

## Component Interactions

### Tool Server Architecture

```mermaid
graph TB
    subgraph ToolServer["Tool Server"]
        TR[Tool Registry]
        TE[Tool Executor]
        TC[Tool Cache]
        CB[Circuit Breaker]
        RL[Rate Limiter]
    end
    
    W[Worker] --> TE
    TE --> TR: Lookup Tool
    TE --> TC: Check Cache
    TC --> TE: Cache Hit/Miss
    TE --> CB: Check Circuit
    CB --> TE: Allowed/Blocked
    TE --> RL: Check Rate Limit
    RL --> TE: Allowed/Blocked
    TE --> EXT[External APIs]
    EXT --> TE: Result
    TE --> TC: Cache Result
    TE --> W: Return Result
```

### Monitoring Stack

```mermaid
graph TB
    subgraph Monitoring["Monitoring & Observability"]
        PROM[Prometheus]
        GRAF[Grafana]
        JAEGER[Jaeger]
        OTEL[OpenTelemetry]
        LOG[Log Aggregator]
    end
    
    APP[Application] --> OTEL
    APP --> PROM
    APP --> LOG
    OTEL --> JAEGER
    PROM --> GRAF
    LOG --> GRAF
```

## Deployment Architecture

### Development

```mermaid
graph TB
    DEV[Developer Machine]
    APP[XinyiAgent App]
    REDIS[Redis Local]
    DB[SQLite]
    
    DEV --> APP
    APP --> REDIS
    APP --> DB
```

### Production

```mermaid
graph TB
    subgraph LB["Load Balancer"]
        NGINX[Nginx/ALB]
    end
    
    subgraph APPS["Application Layer"]
        APP1[XinyiAgent 1]
        APP2[XinyiAgent 2]
        APP3[XinyiAgent 3]
    end
    
    subgraph CACHE["Cache Layer"]
        REDIS1[Redis Master]
        REDIS2[Redis Replica]
    end
    
    subgraph DB["Database Layer"]
        DB1[PostgreSQL Primary]
        DB2[PostgreSQL Replica]
    end
    
    subgraph MQ["Message Queue"]
        CELERY[Celery + Redis/RabbitMQ]
    end
    
    subgraph MON["Monitoring"]
        PROM[Prometheus]
        GRAF[Grafana]
        JAEGER[Jaeger]
    end
    
    LB --> APPS
    APPS --> CACHE
    APPS --> DB
    APPS --> MQ
    APPS --> MON
```

## Security Architecture

```mermaid
graph TB
    REQ[Incoming Request]
    RL[Rate Limiter]
    AUTH[Authentication]
    AUTHZ[Authorization]
    VALID[Request Validation]
    AUDIT[Audit Logging]
    
    REQ --> RL
    RL --> AUTH
    AUTH --> AUTHZ
    AUTHZ --> VALID
    VALID --> APP[Application]
    APP --> AUDIT
```

## Key Design Patterns

1. **Layered Architecture** - Clear separation of concerns
2. **Event-Driven** - Async execution with message passing
3. **CQRS** - Separate read/write operations
4. **Circuit Breaker** - Fault tolerance for tool calls
5. **Checkpointing** - State persistence for recovery
6. **Observer Pattern** - Monitoring and metrics collection
7. **Strategy Pattern** - Pluggable execution modes
8. **Factory Pattern** - Tool creation and registration

## Scalability Considerations

1. **Horizontal Scaling** - Multiple worker instances
2. **Stateless BFF** - Session state in Redis
3. **Tool Caching** - Reduce external API calls
4. **Async Execution** - Non-blocking operations
5. **Connection Pooling** - Database and Redis connections
6. **Rate Limiting** - Protect backend services
7. **Circuit Breaking** - Prevent cascade failures

## Resilience Patterns

1. **Retry with Exponential Backoff**
2. **Circuit Breaker for Tool Calls**
3. **Timeout on All Operations**
4. **Graceful Degradation**
5. **Health Checks and Readiness Probes**
6. **Automatic Recovery from Failures**
