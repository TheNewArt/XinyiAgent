# XinyiAgent - Enterprise-grade Industrial Agent Framework

<div align="center">

**企业级分层架构 Agent | Powered by LangGraph**

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![LangGraph](https://img.shields.io/badge/LangGraph-0.2+-green.svg)](https://langchain-ai.github.io/langgraph/)

</div>

---

## 📋 目录

- [核心特性](#-核心特性)
- [架构设计](#-架构设计)
- [快速开始](#-快速开始)
- [使用示例](#-使用示例)
- [API 文档](#-api-文档)
- [配置说明](#-配置说明)
- [监控与可观测性](#-监控与可观测性)
- [最佳实践](#-最佳实践)

---

## ✨ 核心特性

### 企业级分层架构

```
┌─────────────────────────────────────────────────────────┐
│                  Client Layer                           │
│            (Web / CLI / API / SDK)                      │
└─────────────────────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────┐
│                  BFF Layer                              │
│  • 统一接入网关  • 会话管理  • 请求路由                 │
│  • 认证授权      • 限流      • 协议转换                 │
└─────────────────────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────┐
│               Tool Server Layer                         │
│  • 工具注册中心  • 工具编排  • 能力中台                 │
│  • HTTP/RPC 工具 • 数据库工具 • 第三方 API              │
└─────────────────────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────┐
│           Worker Layer (LangGraph)                      │
│  • 推理引擎      • 任务规划  • 图结构执行               │
│  • 并行调用      • 条件分支  • 子流程                   │
│  • 人机交互      • 异常重试  • 状态管理                 │
└─────────────────────────────────────────────────────────┘
```

### 核心控制能力

✅ **可断点 (Breakpoints)** - 在执行流程中设置断点，便于调试和审查  
✅ **可暂停 (Pause)** - 随时暂停任务执行，保存当前状态  
✅ **可继续 (Resume)** - 从暂停点恢复执行，支持人机交互  
✅ **可回滚 (Rollback)** - 回滚到历史检查点，支持错误恢复  
✅ **可监控 (Monitoring)** - Prometheus 指标 + OpenTelemetry 追踪  
✅ **可日志追踪 (Tracing)** - 完整的执行日志和分布式追踪  

### 图结构执行

Agent 执行基于**图结构**而非线性代码，支持：

- 🔀 **并行调用** - 同时执行多个工具调用
- 🔀 **条件分支** - 根据条件动态选择执行路径
- 🔀 **子流程** - 嵌套的工作流执行
- 🔀 **人机交互** - Human-in-the-loop 审批流程
- 🔀 **异常重试** - 自动重试失败的操作

---

## 🏗️ 架构设计

### 1. Client Layer (客户端层)

用户和系统的入口，支持多种接入方式：

- **REST API** - 标准 HTTP 接口
- **WebSocket** - 实时双向通信
- **CLI** - 命令行工具
- **SDK** - Python/JavaScript 客户端

### 2. BFF Layer (服务适配层)

Backend for Frontend，统一接入和适配：

```python
# 主要功能
- 统一 API 网关
- 会话管理 (Session Management)
- 请求路由 (Request Routing)
- 认证授权 (Authentication & Authorization)
- 限流 (Rate Limiting)
- 协议转换 (Protocol Conversion)
```

### 3. Tool Server Layer (工具服务层)

所有外部能力的统一中台：

```python
# 工具类型
- HTTP/RPC 工具 - 调用 REST API
- 数据库工具 - SQL 查询和操作
- 第三方 API - 集成外部服务
- 自定义工具 - 业务特定逻辑

# 工具特性
- 工具注册与发现
- 执行缓存
- 限流与熔断
- 自动重试
```

### 4. Worker Layer (执行层)

Agent 的「大脑」，基于 LangGraph 实现：

```python
# 核心节点
- Planner Node - 任务规划与分解
- Reasoning Node - 深度推理分析
- Tool Execution Node - 工具调用
- Human Approval Node - 人机交互
- Aggregator Node - 结果聚合
- Finalizer Node - 输出格式化

# 执行模式
- Sequential - 顺序执行
- Parallel - 并行执行
- Hybrid - 混合执行
- Conditional - 条件分支
```

---

## 🚀 快速开始

### 安装依赖

```bash
# 克隆项目
git clone <repository-url>
cd XinyiAgent

# 安装依赖
pip install -e .

# 开发环境
pip install -e ".[dev]"
```

### 配置环境

```bash
# 复制环境配置
cp .env.example .env

# 编辑配置（至少设置 OpenAI API Key）
# XINYI_OPENAI_API_KEY=your-api-key-here
```

### 启动服务

```bash
# 方式 1: 使用 CLI
xinyi-agent start --host 0.0.0.0 --port 8000 --reload

# 方式 2: 使用 uvicorn
uvicorn xinyi_agent.main:app --reload

# 方式 3: 直接运行
python -m xinyi_agent.main
```

### 验证安装

```bash
# 检查健康状态
curl http://localhost:8000/health

# 查看 API 文档
open http://localhost:8000/docs

# 查看指标
curl http://localhost:8000/metrics
```

---

## 💡 使用示例

### 基础使用

```python
import asyncio
from xinyi_agent.worker import LangGraphWorker
from xinyi_agent.tool_server import create_built_in_tools

async def main():
    # 创建 Worker（内置工具）
    tools = create_built_in_tools()
    worker = LangGraphWorker(
        tools=tools,
        enable_checkpointing=True,
    )
    
    # 执行任务
    result = await worker.execute(
        input_message="What is 25 * 42?",
        session_id="session_1",
        thread_id="thread_1",
    )
    
    print("Result:", result)
    print("Visited nodes:", result.visited_nodes)

asyncio.run(main())
```

### 自定义工具

```python
from langchain_core.tools import tool
from xinyi_agent.worker import LangGraphWorker

@tool
def weather_lookup(city: str) -> dict:
    """查询城市天气"""
    return {
        "city": city,
        "temperature": 72,
        "condition": "sunny",
    }

@tool
def currency_converter(amount: float, from_currency: str, to_currency: str) -> dict:
    """货币转换"""
    rate = 1.1 if from_currency == "USD" and to_currency == "EUR" else 0.9
    return {"converted_amount": amount * rate, "rate": rate}

# 使用自定义工具
async def main():
    custom_tools = [weather_lookup, currency_converter]
    worker = LangGraphWorker(tools=custom_tools)
    
    result = await worker.execute(
        input_message="What's the weather in New York?",
        session_id="session_1",
        thread_id="thread_1",
    )

asyncio.run(main())
```

### 并行执行

```python
from xinyi_agent.worker import LangGraphWorker, AgentGraphBuilder

# 配置并行执行模式
builder = AgentGraphBuilder(tools=tools)
builder.set_execution_mode("parallel")

worker = LangGraphWorker(tools=tools)

# 并行调用多个工具
result = await worker.execute(
    input_message="Get weather for NYC, LA, and Chicago",
    session_id="parallel_session",
    thread_id="parallel_thread",
)
```

### 人机交互 (Human-in-the-Loop)

```python
# 启用人机审批
worker = LangGraphWorker(
    tools=tools,
    enable_human_approval=True,
)

try:
    # 执行会在 human_approval_node 暂停
    result = await worker.execute(
        input_message="Execute critical operation",
        session_id="human_loop_session",
        thread_id="human_thread",
    )
except Interrupt:
    # 暂停，等待人工审批
    print("Waiting for human approval...")
    
    # 审批通过后继续
    resumed_result = await worker.resume(
        thread_id="human_thread",
        action="approve",
        action_input={"approved": True},
    )
```

### 断点与调试

```python
# 添加断点
await worker.add_breakpoint(
    thread_id="debug_thread",
    node_name="tools",
    breakpoint_type="before_node",
)

# 执行会在断点处暂停
try:
    result = await worker.execute(
        input_message="Debug this task",
        session_id="debug_session",
        thread_id="debug_thread",
    )
except Interrupt:
    # 检查状态
    state = await worker.get_state(thread_id="debug_thread")
    print("State at breakpoint:", state)
    
    # 继续执行
    result = await worker.resume(thread_id="debug_thread")
```

### 回滚到检查点

```python
# 执行任务
result1 = await worker.execute(
    input_message="Task 1",
    session_id="rollback_session",
    thread_id="rollback_thread",
)

checkpoint_id = result1.checkpoint_id

# ... 后续执行 ...

# 回滚到检查点
rolled_back_state = await worker.rollback(
    thread_id="rollback_thread",
    checkpoint_id=checkpoint_id,
)
```

### API 调用

```python
import httpx

async def chat_with_agent():
    async with httpx.AsyncClient() as client:
        # 发送消息
        response = await client.post(
            "http://localhost:8000/api/v1/chat",
            json={
                "message": "What is 15 + 27?",
                "execution_mode": "sync",
            },
            timeout=60.0,
        )
        
        result = response.json()
        print("Response:", result["message"])
        
        # 查询任务状态
        task_id = result["task_id"]
        status = await client.get(
            f"http://localhost:8000/api/v1/tasks/{task_id}/status"
        )
        print("Task status:", status.json())

asyncio.run(chat_with_agent())
```

---

## 📚 API 文档

### REST API

启动服务后访问 `http://localhost:8000/docs` 查看完整的 Swagger/OpenAPI 文档。

#### 主要端点

```
# 认证
POST   /api/v1/auth/login           # 用户登录

# 会话管理
POST   /api/v1/sessions             # 创建会话
GET    /api/v1/sessions/{id}        # 获取会话
POST   /api/v1/sessions/{id}/close  # 关闭会话

# 聊天与任务
POST   /api/v1/chat                 # 发送消息
GET    /api/v1/tasks/{id}/status    # 任务状态
POST   /api/v1/tasks/{id}/pause     # 暂停任务
POST   /api/v1/tasks/{id}/resume    # 恢复任务
POST   /api/v1/tasks/{id}/breakpoint # 添加断点
POST   /api/v1/tasks/{id}/rollback  # 回滚任务

# 工具管理
GET    /api/v1/tools                # 列出工具
POST   /api/v1/tools/{name}/execute # 执行工具

# 监控
GET    /health                      # 健康检查
GET    /ready                       # 就绪检查
GET    /live                        # 存活检查
GET    /metrics                     # Prometheus 指标
```

### WebSocket

```python
import websockets

async def websocket_chat():
    async with websockets.connect("ws://localhost:8000/api/v1/ws/session_123") as ws:
        # 发送消息
        await ws.send("Hello, Agent!")
        
        # 接收响应
        response = await ws.recv()
        print("Response:", response)
```

### CLI 命令

```bash
# 启动服务
xinyi-agent start --port 8000

# 健康检查
xinyi-agent health

# 查看指标
xinyi-agent metrics

# 聊天
xinyi-agent chat --message "Hello"

# 列出工具
xinyi-agent tools

# 创建会话
xinyi-agent session create --user-id user123

# 查询任务状态
xinyi-agent task status --task-id <uuid>
```

---

## ⚙️ 配置说明

### 环境变量

所有配置通过环境变量设置，前缀为 `XINYI_`：

```bash
# 核心配置
XINYI_LOG_LEVEL=INFO
XINYI_ENV=development

# 服务器配置
XINYI_HOST=0.0.0.0
XINYI_PORT=8000
XINYI_WORKERS=4

# BFF 配置
XINYI_BFF_SECRET_KEY=your-secret-key
XINYI_BFF_RATE_LIMIT_PER_MINUTE=100

# Redis 配置
XINYI_REDIS_HOST=localhost
XINYI_REDIS_PORT=6379

# Worker 配置
XINYI_WORKER_MAX_ITERATIONS=50
XINYI_WORKER_TIMEOUT_SECONDS=300
XINYI_WORKER_CHECKPOINT_INTERVAL=5

# LLM 配置
XINYI_LLM_PROVIDER=openai
XINYI_LLM_MODEL=gpt-4o-mini
XINYI_OPENAI_API_KEY=your-api-key

# 监控配置
XINYI_ENABLE_TRACING=true
XINYI_TRACING_ENDPOINT=http://localhost:4317

# 人机交互
XINYI_HUMAN_APPROVAL_REQUIRED=false
```

完整配置参考 `.env.example` 文件。

---

## 📊 监控与可观测性

### Prometheus 指标

```
# 请求指标
xinyi_requests_total{method, endpoint, status_code}
xinyi_request_duration_seconds{method, endpoint}
xinyi_requests_in_progress{method, endpoint}

# Agent 执行指标
xinyi_agent_executions_total{status, node_type}
xinyi_agent_execution_duration_seconds{node_type}

# 工具执行指标
xinyi_tool_executions_total{tool_name, status}
xinyi_tool_execution_duration_seconds{tool_name}

# 会话指标
xinyi_active_sessions

# 错误指标
xinyi_errors_total{error_type, endpoint}
```

### OpenTelemetry 追踪

集成 OpenTelemetry 实现分布式追踪：

```python
from opentelemetry import trace

tracer = trace.get_tracer("xinyi.agent")

# 自动追踪所有节点执行
# 查看追踪数据使用 Jaeger、Zipkin 等工具
```

### 日志

结构化日志输出：

```json
{
  "level": "info",
  "timestamp": "2024-01-01T00:00:00Z",
  "message": "Task completed successfully",
  "session_id": "uuid",
  "task_id": "uuid",
  "visited_nodes": ["planner", "reasoning", "tools", "finalizer"],
  "trace_id": "hex_trace_id",
  "span_id": "hex_span_id"
}
```

---

## 🎯 最佳实践

### 1. 工具设计

```python
# ✅ 好的工具设计
@tool
def get_weather(city: str, unit: str = "celsius") -> dict:
    """
    Get current weather for a city.
    
    Args:
        city: City name
        unit: Temperature unit (celsius/fahrenheit)
    
    Returns:
        Weather information with temperature, condition, humidity
    """
    # 实现...
    pass

# ❌ 避免过于复杂的工具
@tool
def process_everything(data: dict) -> dict:
    """不要在一个工具里做所有事情"""
    pass
```

### 2. 错误处理

```python
# 添加重试机制
worker.graph_builder.enable_retry_mechanism(
    enabled=True,
    max_retries=3,
)

# 添加超时处理
result = await asyncio.wait_for(
    worker.execute(...),
    timeout=300,  # 5 分钟
)
```

### 3. 性能优化

```python
# 使用并行执行
builder.set_execution_mode("parallel")

# 启用工具缓存
tool_wrapper.cache_enabled = True
tool_wrapper.cache_ttl = 300  # 5 分钟

# 批量处理
# 将多个小任务合并为一个调用
```

### 4. 生产部署

```bash
# 使用多个 worker 进程
xinyi-agent start --workers 4

# 启用 Redis 会话存储
XINYI_REDIS_HOST=redis-cluster

# 配置限流
XINYI_BFF_RATE_LIMIT_PER_MINUTE=1000

# 启用 HTTPS（通过反向代理）
```

### 5. 调试技巧

```python
# 添加断点观察执行
await worker.add_breakpoint(
    thread_id="debug_thread",
    node_name="tools",
)

# 检查执行状态
state = await worker.get_state(thread_id="debug_thread")
print("Current node:", state.current_node)
print("Visited nodes:", state.visited_nodes)
```

---

## 📝 许可证

MIT License - 详见 [LICENSE](LICENSE) 文件

---

## 🤝 贡献

欢迎贡献代码、报告问题或提出建议！

1. Fork 本仓库
2. 创建特性分支 (`git checkout -b feature/AmazingFeature`)
3. 提交更改 (`git commit -m 'Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 开启 Pull Request

---

## 📧 联系方式

如有问题或建议，请通过以下方式联系：

- GitHub Issues
- Email: support@xinyiagent.com

---

<div align="center">

**Built with ❤️ using LangGraph**

</div>
