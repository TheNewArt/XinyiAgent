"""
Tool Server Layer - Unified Middleware for External Capabilities

This layer provides:
- Tool registration and discovery
- Tool execution and orchestration
- HTTP/RPC tool adapters
- Database tool adapters
- Third-party API integrations
- Tool result caching
- Rate limiting and circuit breakers
"""

import asyncio
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable, Optional
from uuid import uuid4

import httpx
from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel, Field

from xinyi_agent.logging_config import get_logger

logger = get_logger(__name__)


# ===== Tool Registry =====

class ToolRegistry:
    """
    Central registry for all available tools.
    
    Provides tool discovery, registration, and lookup capabilities.
    """
    
    _instance: Optional["ToolRegistry"] = None
    
    def __new__(cls) -> "ToolRegistry":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._tools = {}
            cls._instance._categories = {}
        return cls._instance
    
    def register(
        self,
        tool_instance: BaseTool,
        categories: Optional[list[str]] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> None:
        """
        Register a tool in the registry.
        
        Args:
            tool_instance: The tool to register
            categories: Optional categories for organization
            metadata: Additional metadata about the tool
        """
        tool_name = tool_instance.name
        
        self._tools[tool_name] = {
            "instance": tool_instance,
            "metadata": metadata or {},
            "created_at": time.time(),
        }
        
        # Add to categories
        if categories:
            for category in categories:
                if category not in self._categories:
                    self._categories[category] = []
                self._categories[category].append(tool_name)
        
        logger.info("Tool registered", tool_name=tool_name, categories=categories)
    
    def get(self, tool_name: str) -> Optional[BaseTool]:
        """Get a tool by name."""
        tool_data = self._tools.get(tool_name)
        return tool_data["instance"] if tool_data else None
    
    def get_all(self) -> list[BaseTool]:
        """Get all registered tools."""
        return [data["instance"] for data in self._tools.values()]
    
    def get_by_category(self, category: str) -> list[BaseTool]:
        """Get tools by category."""
        tool_names = self._categories.get(category, [])
        return [self._tools[name]["instance"] for name in tool_names if name in self._tools]
    
    def list_tools(self) -> list[dict[str, Any]]:
        """List all registered tools with metadata."""
        return [
            {
                "name": name,
                "description": data["instance"].description,
                "metadata": data["metadata"],
            }
            for name, data in self._tools.items()
        ]
    
    def unregister(self, tool_name: str) -> bool:
        """Unregister a tool."""
        if tool_name in self._tools:
            del self._tools[tool_name]
            logger.info("Tool unregistered", tool_name=tool_name)
            return True
        return False


# ===== Base Tool Wrapper =====

class ToolWrapper(BaseTool):
    """
    Wrapper for adding enterprise features to tools.
    
    Features:
    - Execution timing
    - Error handling
    - Logging
    - Caching
    - Rate limiting
    """
    
    name: str = "tool_wrapper"
    description: str = "Wrapped tool with enterprise features"
    
    wrapped_tool: BaseTool
    cache_enabled: bool = False
    cache_ttl: int = 300  # seconds
    rate_limit: Optional[int] = None  # calls per minute
    circuit_breaker_enabled: bool = False
    failure_threshold: int = 5
    recovery_timeout: int = 60
    
    _cache: dict[str, Any] = field(default_factory=dict)
    _failure_count: int = 0
    _last_failure_time: Optional[float] = None
    _call_times: list[float] = field(default_factory=list)
    
    def _check_rate_limit(self) -> bool:
        """Check if rate limit is exceeded."""
        if not self.rate_limit:
            return True
        
        now = time.time()
        # Remove calls older than 1 minute
        self._call_times = [t for t in self._call_times if now - t < 60]
        
        return len(self._call_times) < self.rate_limit
    
    def _check_circuit_breaker(self) -> bool:
        """Check if circuit breaker allows execution."""
        if not self.circuit_breaker_enabled:
            return True
        
        now = time.time()
        
        # Check if in recovery timeout
        if self._last_failure_time:
            if now - self._last_failure_time < self.recovery_timeout:
                if self._failure_count >= self.failure_threshold:
                    return False
            else:
                # Reset after recovery timeout
                self._failure_count = 0
                self._last_failure_time = None
        
        return True
    
    def _record_success(self) -> None:
        """Record successful execution."""
        self._failure_count = 0
        self._last_failure_time = None
    
    def _record_failure(self) -> None:
        """Record failed execution."""
        self._failure_count += 1
        self._last_failure_time = time.time()
    
    def _generate_cache_key(self, args: tuple, kwargs: dict) -> str:
        """Generate cache key from arguments."""
        return f"{self.name}:{str(args)}:{str(kwargs)}"
    
    def _run(self, *args: Any, **kwargs: Any) -> Any:
        """Execute the wrapped tool with enterprise features."""
        # Check rate limit
        if not self._check_rate_limit():
            raise Exception(f"Rate limit exceeded for tool: {self.name}")
        
        # Check circuit breaker
        if not self._check_circuit_breaker():
            raise Exception(f"Circuit breaker open for tool: {self.name}")
        
        # Check cache
        cache_key = self._generate_cache_key(args, kwargs)
        if self.cache_enabled and cache_key in self._cache:
            logger.debug("Cache hit", tool_name=self.name, cache_key=cache_key)
            return self._cache[cache_key]
        
        # Execute tool
        start_time = time.time()
        try:
            result = self.wrapped_tool.run(*args, **kwargs)
            
            # Record success
            self._record_success()
            
            # Cache result
            if self.cache_enabled:
                self._cache[cache_key] = result
            
            # Log execution
            execution_time = (time.time() - start_time) * 1000
            logger.info(
                "Tool executed",
                tool_name=self.name,
                execution_time_ms=execution_time,
            )
            
            return result
            
        except Exception as e:
            # Record failure
            self._record_failure()
            
            logger.error(
                "Tool execution failed",
                tool_name=self.name,
                error=str(e),
            )
            raise
    
    async def _arun(self, *args: Any, **kwargs: Any) -> Any:
        """Async version of tool execution."""
        return await self.wrapped_tool.arun(*args, **kwargs)


# ===== HTTP Tool Adapter =====

@dataclass
class HTTPToolConfig:
    """Configuration for HTTP-based tools."""
    url: str
    method: str = "GET"
    headers: dict[str, str] = field(default_factory=dict)
    timeout: int = 30
    retry_count: int = 3


class HTTPTool(BaseTool):
    """
    Tool for calling HTTP endpoints.
    
    Provides a standardized way to integrate REST APIs.
    """
    
    name: str = "http_tool"
    description: str = "Call HTTP endpoints"
    config: HTTPToolConfig
    
    def _run(self, **kwargs: Any) -> Any:
        """Execute HTTP request."""
        try:
            with httpx.Client(timeout=self.config.timeout) as client:
                response = client.request(
                    method=self.config.method,
                    url=self.config.url,
                    json=kwargs if self.config.method in ["POST", "PUT", "PATCH"] else None,
                    params=kwargs if self.config.method == "GET" else None,
                    headers=self.config.headers,
                )
                response.raise_for_status()
                return response.json()
        except Exception as e:
            logger.error("HTTP tool failed", url=self.config.url, error=str(e))
            raise
    
    async def _arun(self, **kwargs: Any) -> Any:
        """Async HTTP request."""
        async with httpx.AsyncClient(timeout=self.config.timeout) as client:
            response = await client.request(
                method=self.config.method,
                url=self.config.url,
                json=kwargs if self.config.method in ["POST", "PUT", "PATCH"] else None,
                params=kwargs if self.config.method == "GET" else None,
                headers=self.config.headers,
            )
            response.raise_for_status()
            return response.json()


# ===== Database Tool Adapter =====

class DatabaseTool(BaseTool):
    """
    Tool for database operations.
    
    Supports SQL queries with parameterization for security.
    """
    
    name: str = "database_tool"
    description: str = "Execute database queries"
    
    connection_string: str
    read_only: bool = False
    
    def _run(self, query: str, params: Optional[dict[str, Any]] = None) -> Any:
        """Execute database query."""
        # In production, use SQLAlchemy or similar
        # This is a simplified example
        logger.info("Database query", query=query, read_only=self.read_only)
        
        if self.read_only and not query.strip().upper().startswith("SELECT"):
            raise Exception("Write operations not allowed in read-only mode")
        
        # Placeholder for actual DB execution
        return {"status": "success", "query": query}
    
    async def _arun(self, query: str, params: Optional[dict[str, Any]] = None) -> Any:
        """Async database query execution."""
        return self._run(query, params)


# ===== Tool Server Implementation =====

class ToolServer:
    """
    Central server for tool management and execution.
    
    Provides:
    - Tool registration and discovery
    - Tool execution API
    - Health monitoring
    - Metrics collection
    """
    
    def __init__(self):
        self.registry = ToolRegistry()
        self.execution_history: list[dict[str, Any]] = []
        self.metrics: dict[str, Any] = {
            "total_calls": 0,
            "successful_calls": 0,
            "failed_calls": 0,
            "average_execution_time": 0,
        }
    
    def register_tool(
        self,
        tool: BaseTool,
        categories: Optional[list[str]] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> None:
        """Register a tool with the server."""
        self.registry.register(tool, categories, metadata)
    
    def register_http_tool(
        self,
        name: str,
        description: str,
        url: str,
        method: str = "GET",
        parameters: Optional[dict[str, Any]] = None,
        categories: Optional[list[str]] = None,
    ) -> None:
        """Register an HTTP-based tool."""
        http_tool = HTTPTool(
            name=name,
            description=description,
            config=HTTPToolConfig(url=url, method=method),
        )
        
        # Update schema if parameters provided
        if parameters:
            http_tool.args_schema = parameters
        
        self.register_tool(http_tool, categories)
    
    async def execute_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        timeout: int = 60,
    ) -> dict[str, Any]:
        """
        Execute a tool with the given arguments.
        
        Args:
            tool_name: Name of the tool to execute
            arguments: Arguments to pass to the tool
            timeout: Execution timeout in seconds
            
        Returns:
            Tool execution result
        """
        tool = self.registry.get(tool_name)
        if not tool:
            raise ValueError(f"Tool not found: {tool_name}")
        
        start_time = time.time()
        call_id = str(uuid4())
        
        logger.info(
            "Tool execution started",
            tool_name=tool_name,
            call_id=call_id,
        )
        
        try:
            # Execute with timeout
            result = await asyncio.wait_for(
                tool.arun(**arguments),
                timeout=timeout,
            )
            
            execution_time = (time.time() - start_time) * 1000
            
            # Update metrics
            self.metrics["total_calls"] += 1
            self.metrics["successful_calls"] += 1
            
            # Record execution
            self.execution_history.append({
                "call_id": call_id,
                "tool_name": tool_name,
                "arguments": arguments,
                "success": True,
                "execution_time_ms": execution_time,
                "timestamp": time.time(),
            })
            
            logger.info(
                "Tool execution completed",
                tool_name=tool_name,
                call_id=call_id,
                execution_time_ms=execution_time,
            )
            
            return {
                "success": True,
                "result": result,
                "call_id": call_id,
                "execution_time_ms": execution_time,
            }
            
        except asyncio.TimeoutError:
            logger.error(
                "Tool execution timeout",
                tool_name=tool_name,
                call_id=call_id,
                timeout=timeout,
            )
            
            self.metrics["total_calls"] += 1
            self.metrics["failed_calls"] += 1
            
            return {
                "success": False,
                "error": f"Tool execution timeout after {timeout}s",
                "call_id": call_id,
            }
            
        except Exception as e:
            logger.error(
                "Tool execution failed",
                tool_name=tool_name,
                call_id=call_id,
                error=str(e),
            )
            
            self.metrics["total_calls"] += 1
            self.metrics["failed_calls"] += 1
            
            return {
                "success": False,
                "error": str(e),
                "call_id": call_id,
            }
    
    def get_metrics(self) -> dict[str, Any]:
        """Get tool server metrics."""
        return self.metrics.copy()
    
    def get_health(self) -> dict[str, Any]:
        """Get tool server health status."""
        return {
            "status": "healthy",
            "registered_tools": len(self._tools),
            "total_calls": self.metrics["total_calls"],
            "success_rate": (
                self.metrics["successful_calls"] / self.metrics["total_calls"]
                if self.metrics["total_calls"] > 0
                else 1.0
            ),
        }


# ===== Built-in Tools =====

def create_built_in_tools() -> list[BaseTool]:
    """Create built-in tools for common operations."""
    
    @tool
    def calculator(expression: str) -> str:
        """
        Evaluate mathematical expressions.
        
        Args:
            expression: Mathematical expression to evaluate
            
        Returns:
            Result of the evaluation
        """
        try:
            # Safe evaluation of mathematical expressions
            allowed_chars = set("0123456789+-*/.() ")
            if not all(c in allowed_chars for c in expression):
                return "Error: Invalid characters in expression"
            
            result = eval(expression, {"__builtins__": {}}, {})
            return str(result)
        except Exception as e:
            return f"Error: {str(e)}"
    
    @tool
    def text_search(text: str, pattern: str) -> dict[str, Any]:
        """
        Search for patterns in text.
        
        Args:
            text: Text to search in
            pattern: Pattern to search for
            
        Returns:
            Search results with positions
        """
        import re
        
        matches = list(re.finditer(pattern, text, re.IGNORECASE))
        return {
            "found": len(matches) > 0,
            "count": len(matches),
            "positions": [m.start() for m in matches],
        }
    
    @tool
    def get_current_time() -> str:
        """Get the current date and time."""
        from datetime import datetime
        return datetime.utcnow().isoformat()
    
    return [calculator, text_search, get_current_time]
