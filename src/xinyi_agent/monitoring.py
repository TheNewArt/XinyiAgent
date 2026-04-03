"""
Monitoring and Observability Module

Provides:
- Metrics collection (Prometheus)
- Distributed tracing (OpenTelemetry)
- Health checks
- Performance monitoring
- Request logging
"""

import time
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any, AsyncGenerator, Callable, Optional

from fastapi import FastAPI, Request, Response
from opentelemetry import metrics, trace
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from prometheus_client import Counter, Gauge, Histogram, generate_latest, CONTENT_TYPE_LATEST

from xinyi_agent.logging_config import get_logger

logger = get_logger(__name__)

# ===== Prometheus Metrics =====

# Request metrics
REQUEST_COUNT = Counter(
    "xinyi_requests_total",
    "Total number of requests",
    ["method", "endpoint", "status_code"],
)

REQUEST_DURATION = Histogram(
    "xinyi_request_duration_seconds",
    "Request duration in seconds",
    ["method", "endpoint"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

REQUEST_IN_PROGRESS = Gauge(
    "xinyi_requests_in_progress",
    "Number of requests currently in progress",
    ["method", "endpoint"],
)

# Agent execution metrics
AGENT_EXECUTION_COUNT = Counter(
    "xinyi_agent_executions_total",
    "Total number of agent executions",
    ["status", "node_type"],
)

AGENT_EXECUTION_DURATION = Histogram(
    "xinyi_agent_execution_duration_seconds",
    "Agent execution duration in seconds",
    ["node_type"],
    buckets=(0.1, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0),
)

# Tool execution metrics
TOOL_EXECUTION_COUNT = Counter(
    "xinyi_tool_executions_total",
    "Total number of tool executions",
    ["tool_name", "status"],
)

TOOL_EXECUTION_DURATION = Histogram(
    "xinyi_tool_execution_duration_seconds",
    "Tool execution duration in seconds",
    ["tool_name"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)

# Session metrics
ACTIVE_SESSIONS = Gauge(
    "xinyi_active_sessions",
    "Number of active sessions",
)

# Error metrics
ERROR_COUNT = Counter(
    "xinyi_errors_total",
    "Total number of errors",
    ["error_type", "endpoint"],
)


# ===== Metrics Middleware =====

class MetricsMiddleware:
    """
    FastAPI middleware for collecting request metrics.
    """
    
    def __init__(self, app: FastAPI):
        self.app = app
    
    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        
        method = scope["method"]
        path = scope["path"]
        
        # Update in-progress metrics
        REQUEST_IN_PROGRESS.labels(method=method, endpoint=path).inc()
        
        start_time = time.time()
        
        # Custom send to capture status code
        status_code = None
        
        async def send_wrapper(message: dict) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
            await send(message)
        
        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            # Update metrics
            duration = time.time() - start_time
            
            if status_code:
                REQUEST_COUNT.labels(
                    method=method,
                    endpoint=path,
                    status_code=status_code,
                ).inc()
                
                REQUEST_DURATION.labels(
                    method=method,
                    endpoint=path,
                ).observe(duration)
            
            REQUEST_IN_PROGRESS.labels(method=method, endpoint=path).dec()


# ===== Health Check =====

class HealthChecker:
    """
    Health check manager for the application.
    """
    
    def __init__(self):
        self.checks: dict[str, Callable[[], bool]] = {}
        self.async_checks: dict[str, Callable[[], Any]] = {}
    
    def register_check(self, name: str, check_func: Callable[[], bool]) -> None:
        """Register a synchronous health check."""
        self.checks[name] = check_func
        logger.info("Health check registered", name=name)
    
    def register_async_check(self, name: str, check_func: Callable[[], Any]) -> None:
        """Register an asynchronous health check."""
        self.async_checks[name] = check_func
        logger.info("Async health check registered", name=name)
    
    async def get_health_status(self) -> dict[str, Any]:
        """Get overall health status."""
        status = {
            "status": "healthy",
            "timestamp": datetime.utcnow().isoformat(),
            "checks": {},
        }
        
        all_healthy = True
        
        # Run sync checks
        for name, check_func in self.checks.items():
            try:
                result = check_func()
                status["checks"][name] = {
                    "status": "healthy" if result else "unhealthy",
                }
                if not result:
                    all_healthy = False
            except Exception as e:
                status["checks"][name] = {
                    "status": "unhealthy",
                    "error": str(e),
                }
                all_healthy = False
        
        # Run async checks
        for name, check_func in self.async_checks.items():
            try:
                result = await check_func()
                status["checks"][name] = {
                    "status": "healthy" if result else "unhealthy",
                }
                if not result:
                    all_healthy = False
            except Exception as e:
                status["checks"][name] = {
                    "status": "unhealthy",
                    "error": str(e),
                }
                all_healthy = False
        
        status["status"] = "healthy" if all_healthy else "unhealthy"
        return status


# ===== Execution Tracer =====

class ExecutionTracer:
    """
    Traces agent execution for debugging and monitoring.
    
    Integrates with OpenTelemetry for distributed tracing.
    """
    
    def __init__(self):
        self.tracer = trace.get_tracer("xinyi.agent")
        self.meter = metrics.get_meter("xinyi.agent")
    
    def start_execution_span(
        self,
        task_id: str,
        session_id: str,
        attributes: Optional[dict[str, Any]] = None,
    ) -> Any:
        """Start a span for agent execution."""
        span = self.tracer.start_span(
            "agent_execution",
            attributes={
                "task_id": task_id,
                "session_id": session_id,
                **(attributes or {}),
            },
        )
        
        with self.tracer.use_span(span):
            return span
    
    def start_node_span(
        self,
        node_name: str,
        task_id: str,
        attributes: Optional[dict[str, Any]] = None,
    ) -> Any:
        """Start a span for node execution."""
        span = self.tracer.start_span(
            f"node.{node_name}",
            attributes={
                "task_id": task_id,
                "node_name": node_name,
                **(attributes or {}),
            },
        )
        
        # Record metrics
        execution_counter = self.meter.create_counter(
            "node.executions",
            description="Number of node executions",
        )
        execution_counter.add(1, {"node_name": node_name})
        
        return span
    
    def record_tool_execution(
        self,
        tool_name: str,
        duration: float,
        success: bool,
        attributes: Optional[dict[str, Any]] = None,
    ) -> None:
        """Record tool execution metrics."""
        TOOL_EXECUTION_COUNT.labels(
            tool_name=tool_name,
            status="success" if success else "failure",
        ).inc()
        
        TOOL_EXECUTION_DURATION.labels(tool_name=tool_name).observe(duration)
        
        # Record as span event
        span = trace.get_current_span()
        if span.is_recording():
            span.add_event(
                "tool_execution",
                attributes={
                    "tool_name": tool_name,
                    "duration": duration,
                    "success": success,
                    **(attributes or {}),
                },
            )
    
    def record_error(
        self,
        error: Exception,
        error_type: str,
        endpoint: Optional[str] = None,
    ) -> None:
        """Record error metrics and span."""
        ERROR_COUNT.labels(
            error_type=error_type,
            endpoint=endpoint or "unknown",
        ).inc()
        
        span = trace.get_current_span()
        if span.is_recording():
            span.record_exception(error)


# ===== Request Logger =====

class RequestLogger:
    """
    Logs all requests for debugging and auditing.
    """
    
    def __init__(self, include_body: bool = False):
        self.include_body = include_body
    
    async def log_request(self, request: Request) -> None:
        """Log incoming request."""
        log_data = {
            "method": request.method,
            "url": str(request.url),
            "client": request.client.host if request.client else "unknown",
            "headers": dict(request.headers),
        }
        
        if self.include_body and request.method in ["POST", "PUT", "PATCH"]:
            try:
                body = await request.body()
                log_data["body"] = body.decode()
            except Exception:
                pass
        
        logger.info("Request received", **log_data)
    
    async def log_response(
        self,
        request: Request,
        response: Response,
        duration: float,
    ) -> None:
        """Log outgoing response."""
        logger.info(
            "Response sent",
            method=request.method,
            url=str(request.url),
            status_code=response.status_code,
            duration_ms=duration * 1000,
        )


# ===== Setup Functions =====

def setup_monitoring(app: FastAPI) -> HealthChecker:
    """
    Setup monitoring for the FastAPI application.
    
    Args:
        app: FastAPI application instance
        
    Returns:
        HealthChecker instance
    """
    # Add metrics middleware
    app.add_middleware(MetricsMiddleware)
    
    # Instrument with OpenTelemetry
    FastAPIInstrumentor.instrument_app(app)
    
    # Create health checker
    health_checker = HealthChecker()
    
    # Add Prometheus metrics endpoint
    @app.get("/metrics", tags=["Monitoring"])
    async def metrics_endpoint():
        """Prometheus metrics endpoint."""
        return Response(
            content=generate_latest(),
            media_type=CONTENT_TYPE_LATEST,
        )
    
    # Add health check endpoints
    @app.get("/health", tags=["Monitoring"])
    async def health_check():
        """Health check endpoint."""
        return await health_checker.get_health_status()
    
    @app.get("/ready", tags=["Monitoring"])
    async def readiness_check():
        """Readiness check endpoint."""
        return {"status": "ready"}
    
    @app.get("/live", tags=["Monitoring"])
    async def liveness_check():
        """Liveness check endpoint."""
        return {"status": "live"}
    
    logger.info("Monitoring setup completed")
    
    return health_checker


def create_tracer() -> ExecutionTracer:
    """Create execution tracer instance."""
    return ExecutionTracer()


# ===== Context Managers =====

@asynccontextmanager
async def track_execution(
    task_id: str,
    session_id: str,
    tracer: Optional[ExecutionTracer] = None,
) -> AsyncGenerator[dict[str, Any], None]:
    """
    Context manager for tracking agent execution.
    
    Usage:
        async with track_execution(task_id, session_id) as context:
            # Execute agent
            context["result"] = result
    """
    tracer = tracer or ExecutionTracer()
    
    start_time = time.time()
    span = tracer.start_execution_span(task_id, session_id)
    
    context = {
        "task_id": task_id,
        "session_id": session_id,
        "start_time": start_time,
        "span": span,
        "result": None,
    }
    
    try:
        with trace.use_span(span):
            yield context
    except Exception as e:
        tracer.record_error(e, "execution_error")
        span.set_attribute("error", True)
        raise
    finally:
        duration = time.time() - start_time
        
        # Record execution metrics
        status = "success" if context.get("result") else "failure"
        AGENT_EXECUTION_COUNT.labels(
            status=status,
            node_type="full_execution",
        ).inc()
        
        AGENT_EXECUTION_DURATION.labels(
            node_type="full_execution",
        ).observe(duration)
        
        span.end()


@asynccontextmanager
async def track_node_execution(
    node_name: str,
    task_id: str,
    tracer: Optional[ExecutionTracer] = None,
) -> AsyncGenerator[dict[str, Any], None]:
    """
    Context manager for tracking node execution.
    
    Usage:
        async with track_node_execution("planner", task_id) as context:
            # Execute node logic
            context["result"] = result
    """
    tracer = tracer or ExecutionTracer()
    
    start_time = time.time()
    span = tracer.start_node_span(node_name, task_id)
    
    context = {
        "node_name": node_name,
        "task_id": task_id,
        "start_time": start_time,
        "span": span,
        "result": None,
    }
    
    try:
        with trace.use_span(span):
            yield context
    except Exception as e:
        tracer.record_error(e, "node_error", endpoint=node_name)
        span.set_attribute("error", True)
        raise
    finally:
        duration = time.time() - start_time
        
        AGENT_EXECUTION_COUNT.labels(
            status="success" if context.get("result") else "failure",
            node_type=node_name,
        ).inc()
        
        AGENT_EXECUTION_DURATION.labels(node_type=node_name).observe(duration)
        
        span.end()
