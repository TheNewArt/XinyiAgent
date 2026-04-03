"""
Core Data Models for XinyiAgent

Defines the fundamental data structures used throughout the system:
- Messages: Communication between layers
- Sessions: Session management
- Tasks: Task representation and tracking
- State: Agent state for checkpointing
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional
from uuid import UUID, uuid4


# ===== Enums =====

class TaskStatus(str, Enum):
    """Status of a task in the system."""
    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    WAITING_HUMAN = "waiting_human"


class ExecutionMode(str, Enum):
    """Execution mode for tasks."""
    SYNC = "sync"
    ASYNC = "async"
    STREAM = "stream"


class BreakpointType(str, Enum):
    """Types of breakpoints supported."""
    BEFORE_NODE = "before_node"
    AFTER_NODE = "after_node"
    ON_ERROR = "on_error"
    MANUAL = "manual"


# ===== Message Models =====

@dataclass
class Message:
    """
    Base message structure for inter-layer communication.
    
    All messages in the system follow this structure to ensure
    consistent handling across layers.
    """
    id: UUID = field(default_factory=uuid4)
    content: str = ""
    role: str = "user"  # user, assistant, system, tool
    metadata: dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=datetime.utcnow)
    
    def to_dict(self) -> dict[str, Any]:
        """Convert message to dictionary."""
        return {
            "id": str(self.id),
            "content": self.content,
            "role": self.role,
            "metadata": self.metadata,
            "timestamp": self.timestamp.isoformat(),
        }
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Message":
        """Create message from dictionary."""
        return cls(
            id=UUID(data["id"]),
            content=data["content"],
            role=data["role"],
            metadata=data.get("metadata", {}),
            timestamp=datetime.fromisoformat(data["timestamp"]),
        )


@dataclass
class UserMessage(Message):
    """Message from user."""
    role: str = field(default="user", init=False)


@dataclass
class AssistantMessage(Message):
    """Message from assistant."""
    role: str = field(default="assistant", init=False)


@dataclass
class ToolMessage(Message):
    """Message from tool execution."""
    role: str = field(default="tool", init=False)
    tool_call_id: Optional[str] = None


# ===== Session Models =====

@dataclass
class Session:
    """
    Represents a user session in the system.
    
    Sessions track conversation history, state, and metadata
    for multi-turn interactions.
    """
    id: UUID = field(default_factory=uuid4)
    user_id: str = ""
    messages: list[Message] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    is_active: bool = True
    
    def add_message(self, message: Message) -> None:
        """Add a message to the session."""
        self.messages.append(message)
        self.updated_at = datetime.utcnow()
    
    def get_messages(self) -> list[Message]:
        """Get all messages in the session."""
        return self.messages.copy()
    
    def to_dict(self) -> dict[str, Any]:
        """Convert session to dictionary."""
        return {
            "id": str(self.id),
            "user_id": self.user_id,
            "messages": [m.to_dict() for m in self.messages],
            "metadata": self.metadata,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "is_active": self.is_active,
        }


# ===== Task Models =====

@dataclass
class Task:
    """
    Represents a task to be executed by the agent.
    
    Tasks are the primary unit of work in the system.
    They track execution state, progress, and results.
    """
    id: UUID = field(default_factory=uuid4)
    session_id: UUID = field(default_factory=uuid4)
    input: str = ""
    status: TaskStatus = TaskStatus.PENDING
    result: Optional[str] = None
    error: Optional[str] = None
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.utcnow)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    execution_mode: ExecutionMode = ExecutionMode.SYNC
    
    def start(self) -> None:
        """Mark task as started."""
        self.status = TaskStatus.RUNNING
        self.started_at = datetime.utcnow()
    
    def complete(self, result: str) -> None:
        """Mark task as completed with result."""
        self.status = TaskStatus.COMPLETED
        self.result = result
        self.completed_at = datetime.utcnow()
    
    def fail(self, error: str) -> None:
        """Mark task as failed with error."""
        self.status = TaskStatus.FAILED
        self.error = error
        self.completed_at = datetime.utcnow()
    
    def pause(self) -> None:
        """Pause task execution."""
        self.status = TaskStatus.PAUSED
    
    def resume(self) -> None:
        """Resume paused task."""
        if self.status == TaskStatus.PAUSED:
            self.status = TaskStatus.RUNNING
    
    def to_dict(self) -> dict[str, Any]:
        """Convert task to dictionary."""
        return {
            "id": str(self.id),
            "session_id": str(self.session_id),
            "input": self.input,
            "status": self.status.value,
            "result": self.result,
            "error": self.error,
            "metadata": self.metadata,
            "created_at": self.created_at.isoformat(),
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "execution_mode": self.execution_mode.value,
        }


# ===== State Models for Checkpointing =====

@dataclass
class AgentState:
    """
    Complete state of an agent execution.
    
    This is used for checkpointing, allowing the agent to be
    paused, resumed, or rolled back to previous states.
    """
    task_id: UUID
    messages: list[Message] = field(default_factory=list)
    current_node: Optional[str] = None
    visited_nodes: list[str] = field(default_factory=list)
    variables: dict[str, Any] = field(default_factory=dict)
    breakpoints: list["Breakpoint"] = field(default_factory=list)
    checkpoint_id: str = field(default_factory=lambda: str(uuid4()))
    created_at: datetime = field(default_factory=datetime.utcnow)
    
    def add_message(self, message: Message) -> None:
        """Add message to state."""
        self.messages.append(message)
    
    def set_variable(self, key: str, value: Any) -> None:
        """Set a variable in the state."""
        self.variables[key] = value
    
    def get_variable(self, key: str, default: Any = None) -> Any:
        """Get a variable from the state."""
        return self.variables.get(key, default)
    
    def to_dict(self) -> dict[str, Any]:
        """Convert state to dictionary for serialization."""
        return {
            "task_id": str(self.task_id),
            "messages": [m.to_dict() for m in self.messages],
            "current_node": self.current_node,
            "visited_nodes": self.visited_nodes,
            "variables": self.variables,
            "breakpoints": [b.to_dict() for b in self.breakpoints],
            "checkpoint_id": self.checkpoint_id,
            "created_at": self.created_at.isoformat(),
        }
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AgentState":
        """Recreate state from dictionary."""
        return cls(
            task_id=UUID(data["task_id"]),
            messages=[Message.from_dict(m) for m in data["messages"]],
            current_node=data.get("current_node"),
            visited_nodes=data.get("visited_nodes", []),
            variables=data.get("variables", {}),
            breakpoints=[Breakpoint.from_dict(b) for b in data.get("breakpoints", [])],
            checkpoint_id=data.get("checkpoint_id", str(uuid4())),
            created_at=datetime.fromisoformat(data["created_at"]),
        )


@dataclass
class Breakpoint:
    """
    Represents a breakpoint in agent execution.
    
    Breakpoints allow pausing execution at specific points
    for debugging, human approval, or error handling.
    """
    id: UUID = field(default_factory=uuid4)
    type: BreakpointType = BreakpointType.MANUAL
    node_name: Optional[str] = None
    condition: Optional[str] = None
    is_active: bool = True
    hit_count: int = 0
    created_at: datetime = field(default_factory=datetime.utcnow)
    
    def should_break(self, current_node: str) -> bool:
        """Check if execution should break at this point."""
        if not self.is_active:
            return False
        
        if self.type == BreakpointType.BEFORE_NODE and self.node_name == current_node:
            self.hit_count += 1
            return True
        
        return False
    
    def to_dict(self) -> dict[str, Any]:
        """Convert breakpoint to dictionary."""
        return {
            "id": str(self.id),
            "type": self.type.value,
            "node_name": self.node_name,
            "condition": self.condition,
            "is_active": self.is_active,
            "hit_count": self.hit_count,
            "created_at": self.created_at.isoformat(),
        }
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Breakpoint":
        """Create breakpoint from dictionary."""
        return cls(
            id=UUID(data["id"]),
            type=BreakpointType(data["type"]),
            node_name=data.get("node_name"),
            condition=data.get("condition"),
            is_active=data.get("is_active", True),
            hit_count=data.get("hit_count", 0),
            created_at=datetime.fromisoformat(data["created_at"]),
        )


# ===== Tool Models =====

@dataclass
class ToolDefinition:
    """Definition of a tool available to the agent."""
    name: str
    description: str
    parameters: dict[str, Any]
    endpoint: Optional[str] = None
    metadata: dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> dict[str, Any]:
        """Convert tool definition to dictionary."""
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters,
            "endpoint": self.endpoint,
            "metadata": self.metadata,
        }


@dataclass
class ToolCall:
    """Represents a call to a tool."""
    tool_name: str
    arguments: dict[str, Any]
    call_id: str = field(default_factory=lambda: str(uuid4()))
    
    def to_dict(self) -> dict[str, Any]:
        """Convert tool call to dictionary."""
        return {
            "tool_name": self.tool_name,
            "arguments": self.arguments,
            "call_id": self.call_id,
        }


@dataclass
class ToolResult:
    """Result of a tool execution."""
    tool_name: str
    call_id: str
    success: bool
    result: Any = None
    error: Optional[str] = None
    execution_time_ms: int = 0
    
    def to_dict(self) -> dict[str, Any]:
        """Convert tool result to dictionary."""
        return {
            "tool_name": self.tool_name,
            "call_id": self.call_id,
            "success": self.success,
            "result": self.result,
            "error": self.error,
            "execution_time_ms": self.execution_time_ms,
        }
