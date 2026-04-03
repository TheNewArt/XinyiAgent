"""
Tests for XinyiAgent

Comprehensive test suite covering:
- Worker execution
- Tool server
- BFF layer
- Monitoring
- Integration tests
"""

import asyncio
import pytest
from uuid import uuid4
from unittest.mock import Mock, patch, AsyncMock

from langchain_core.tools import tool

from xinyi_agent.models import (
    Message,
    Session,
    Task,
    TaskStatus,
    AgentState,
    Breakpoint,
    BreakpointType,
)
from xinyi_agent.worker import LangGraphWorker, AgentGraphBuilder
from xinyi_agent.tool_server import ToolServer, ToolRegistry, create_built_in_tools
from xinyi_agent.bff import SessionManager, RateLimiter


# ===== Model Tests =====

class TestMessage:
    """Test Message model."""
    
    def test_message_creation(self):
        """Test creating a message."""
        msg = Message(content="Hello", role="user")
        
        assert msg.content == "Hello"
        assert msg.role == "user"
        assert msg.id is not None
        assert msg.timestamp is not None
    
    def test_message_to_dict(self):
        """Test message serialization."""
        msg = Message(content="Test", role="assistant")
        data = msg.to_dict()
        
        assert data["content"] == "Test"
        assert data["role"] == "assistant"
        assert "id" in data
        assert "timestamp" in data
    
    def test_message_from_dict(self):
        """Test message deserialization."""
        data = {
            "id": str(uuid4()),
            "content": "Test message",
            "role": "system",
            "metadata": {},
            "timestamp": "2024-01-01T00:00:00",
        }
        
        msg = Message.from_dict(data)
        assert msg.content == "Test message"
        assert msg.role == "system"


class TestSession:
    """Test Session model."""
    
    def test_session_creation(self):
        """Test creating a session."""
        session = Session(user_id="user123")
        
        assert session.user_id == "user123"
        assert session.is_active is True
        assert len(session.messages) == 0
    
    def test_add_message(self):
        """Test adding messages to session."""
        session = Session(user_id="user123")
        msg = Message(content="Hello")
        
        session.add_message(msg)
        
        assert len(session.messages) == 1
        assert session.messages[0].content == "Hello"
    
    def test_session_to_dict(self):
        """Test session serialization."""
        session = Session(user_id="user123")
        data = session.to_dict()
        
        assert data["user_id"] == "user123"
        assert "messages" in data
        assert "created_at" in data


class TestTask:
    """Test Task model."""
    
    def test_task_creation(self):
        """Test creating a task."""
        task = Task(input="Test task")
        
        assert task.input == "Test task"
        assert task.status == TaskStatus.PENDING
    
    def test_task_lifecycle(self):
        """Test task state transitions."""
        task = Task(input="Test")
        
        # Start
        task.start()
        assert task.status == TaskStatus.RUNNING
        assert task.started_at is not None
        
        # Complete
        task.complete("Result")
        assert task.status == TaskStatus.COMPLETED
        assert task.result == "Result"
    
    def test_task_failure(self):
        """Test task failure."""
        task = Task(input="Test")
        task.start()
        
        task.fail("Error occurred")
        assert task.status == TaskStatus.FAILED
        assert task.error == "Error occurred"
    
    def test_task_pause_resume(self):
        """Test task pause and resume."""
        task = Task(input="Test")
        task.start()
        
        task.pause()
        assert task.status == TaskStatus.PAUSED
        
        task.resume()
        assert task.status == TaskStatus.RUNNING


# ===== Worker Tests =====

class TestAgentGraphBuilder:
    """Test AgentGraphBuilder."""
    
    def test_builder_creation(self):
        """Test creating a graph builder."""
        builder = AgentGraphBuilder()
        
        assert builder.tools == []
        assert builder.execution_mode == "sequential"
        assert builder.enable_human_approval is False
    
    def test_builder_with_tools(self):
        """Test builder with tools."""
        @tool
        def test_tool(x: str) -> str:
            """Test tool."""
            return x
        
        builder = AgentGraphBuilder(tools=[test_tool])
        
        assert len(builder.tools) == 1
        assert builder.tools[0].name == "test_tool"
    
    def test_builder_configuration(self):
        """Test builder configuration."""
        builder = AgentGraphBuilder()
        
        builder.set_execution_mode("parallel")
        builder.enable_human_in_loop(True)
        builder.enable_retry_mechanism(max_retries=5)
        
        assert builder.execution_mode == "parallel"
        assert builder.enable_human_approval is True
        assert builder.max_retries == 5
    
    def test_build_graph(self):
        """Test building a graph."""
        builder = AgentGraphBuilder()
        graph = builder.build()
        
        assert graph is not None


class TestLangGraphWorker:
    """Test LangGraphWorker."""
    
    def test_worker_creation(self):
        """Test creating a worker."""
        worker = LangGraphWorker(
            tools=[],
            enable_checkpointing=True,
        )
        
        assert worker.tools == []
        assert worker.enable_checkpointing is True
        assert worker.app is not None
    
    def test_worker_with_built_in_tools(self):
        """Test worker with built-in tools."""
        tools = create_built_in_tools()
        worker = LangGraphWorker(tools=tools)
        
        assert len(worker.tools) == len(tools)
    
    @pytest.mark.asyncio
    async def test_worker_execute(self):
        """Test worker execution."""
        tools = create_built_in_tools()
        worker = LangGraphWorker(tools=tools, enable_checkpointing=True)
        
        result = await worker.execute(
            input_message="What is 2 + 2?",
            session_id="test_session",
            thread_id="test_thread",
        )
        
        assert result is not None
        assert len(result.messages) > 0
        assert len(result.visited_nodes) > 0
    
    @pytest.mark.asyncio
    async def test_worker_get_state(self):
        """Test getting worker state."""
        worker = LangGraphWorker(tools=[])
        
        # Execute first to create state
        await worker.execute(
            input_message="Test",
            session_id="test",
            thread_id="state_test",
        )
        
        state = await worker.get_state(thread_id="state_test")
        assert state is not None


# ===== Tool Server Tests =====

class TestToolRegistry:
    """Test ToolRegistry."""
    
    def test_singleton(self):
        """Test registry is singleton."""
        registry1 = ToolRegistry()
        registry2 = ToolRegistry()
        
        assert registry1 is registry2
    
    def test_register_tool(self):
        """Test registering a tool."""
        registry = ToolRegistry()
        
        @tool
        def test_tool(x: str) -> str:
            """Test tool."""
            return x
        
        registry.register(test_tool, categories=["test"])
        
        retrieved = registry.get("test_tool")
        assert retrieved is not None
        assert retrieved.name == "test_tool"
    
    def test_get_all_tools(self):
        """Test getting all tools."""
        registry = ToolRegistry()
        tools = registry.get_all()
        
        assert isinstance(tools, list)
    
    def test_get_by_category(self):
        """Test getting tools by category."""
        registry = ToolRegistry()
        
        @tool
        def cat_tool(x: str) -> str:
            """Categorized tool."""
            return x
        
        registry.register(cat_tool, categories=["category1"])
        
        tools = registry.get_by_category("category1")
        assert len(tools) == 1


class TestToolServer:
    """Test ToolServer."""
    
    def test_server_creation(self):
        """Test creating tool server."""
        server = ToolServer()
        
        assert server.registry is not None
        assert server.metrics["total_calls"] == 0
    
    def test_register_tool(self):
        """Test registering tool with server."""
        server = ToolServer()
        
        @tool
        def server_tool(x: str) -> str:
            """Server tool."""
            return x
        
        server.register_tool(server_tool)
        
        tools = server.registry.get_all()
        assert len(tools) > 0
    
    @pytest.mark.asyncio
    async def test_execute_tool(self):
        """Test executing tool through server."""
        server = ToolServer()
        
        tools = create_built_in_tools()
        for tool in tools:
            server.register_tool(tool)
        
        # Find calculator tool
        calc_tool = server.registry.get("calculator")
        if calc_tool:
            result = await server.execute_tool(
                tool_name="calculator",
                arguments={"expression": "2 + 2"},
            )
            
            assert result["success"] is True
    
    def test_get_metrics(self):
        """Test getting metrics."""
        server = ToolServer()
        metrics = server.get_metrics()
        
        assert "total_calls" in metrics
        assert "successful_calls" in metrics
        assert "failed_calls" in metrics


# ===== BFF Tests =====

class TestSessionManager:
    """Test SessionManager."""
    
    def test_create_session(self):
        """Test creating a session."""
        manager = SessionManager()
        
        session = manager.create_session(user_id="user123")
        
        assert session.user_id == "user123"
        assert session.is_active is True
    
    def test_get_session(self):
        """Test getting a session."""
        manager = SessionManager()
        
        session = manager.create_session(user_id="user123")
        retrieved = manager.get_session(session.id)
        
        assert retrieved is not None
        assert retrieved.id == session.id
    
    def test_close_session(self):
        """Test closing a session."""
        manager = SessionManager()
        
        session = manager.create_session(user_id="user123")
        success = manager.close_session(session.id)
        
        assert success is True
        
        retrieved = manager.get_session(session.id)
        assert retrieved.is_active is False


class TestRateLimiter:
    """Test RateLimiter."""
    
    def test_rate_limit_allowed(self):
        """Test requests under limit are allowed."""
        limiter = RateLimiter(requests_per_minute=10)
        
        for i in range(5):
            assert limiter.is_allowed("client1") is True
    
    def test_rate_limit_exceeded(self):
        """Test requests over limit are blocked."""
        limiter = RateLimiter(requests_per_minute=3)
        
        # Make 3 requests
        for i in range(3):
            limiter.is_allowed("client2")
        
        # 4th should be blocked
        assert limiter.is_allowed("client2") is False
    
    def test_rate_limit_per_client(self):
        """Test rate limit is per client."""
        limiter = RateLimiter(requests_per_minute=2)
        
        # Client 1 uses limit
        limiter.is_allowed("clientA")
        limiter.is_allowed("clientA")
        
        # Client 2 should still be allowed
        assert limiter.is_allowed("clientB") is True


# ===== Integration Tests =====

class TestIntegration:
    """Integration tests for full system."""
    
    @pytest.mark.asyncio
    async def test_full_workflow(self):
        """Test complete workflow from request to response."""
        # Setup
        tools = create_built_in_tools()
        worker = LangGraphWorker(tools=tools, enable_checkpointing=True)
        
        # Execute task
        result = await worker.execute(
            input_message="Calculate 10 * 5",
            session_id="integration_test",
            thread_id="integration_thread",
        )
        
        # Verify
        assert result is not None
        assert len(result.visited_nodes) > 0
        assert result.checkpoint_id is not None
    
    @pytest.mark.asyncio
    async def test_checkpointing(self):
        """Test checkpointing and state persistence."""
        worker = LangGraphWorker(tools=[], enable_checkpointing=True)
        
        # First execution
        result1 = await worker.execute(
            input_message="Test 1",
            session_id="checkpoint_test",
            thread_id="checkpoint_thread",
        )
        
        checkpoint_id = result1.checkpoint_id
        
        # Get state
        state = await worker.get_state(thread_id="checkpoint_thread")
        
        assert state.checkpoint_id == checkpoint_id


# ===== Performance Tests =====

class TestPerformance:
    """Performance tests."""
    
    @pytest.mark.asyncio
    async def test_concurrent_executions(self):
        """Test concurrent task executions."""
        tools = create_built_in_tools()
        worker = LangGraphWorker(tools=tools)
        
        # Run multiple executions concurrently
        tasks = [
            worker.execute(
                input_message=f"Task {i}",
                session_id=f"perf_session_{i}",
                thread_id=f"perf_thread_{i}",
            )
            for i in range(5)
        ]
        
        results = await asyncio.gather(*tasks)
        
        assert len(results) == 5
        assert all(r is not None for r in results)


# Run tests
if __name__ == "__main__":
    pytest.main([__file__, "-v", "--asyncio-mode=auto"])
