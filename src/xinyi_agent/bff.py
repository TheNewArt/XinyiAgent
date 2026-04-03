"""
BFF Layer - Backend for Frontend

This layer provides:
- Unified API gateway
- Session management
- Request routing
- Authentication & Authorization
- Rate limiting
- Protocol conversion (REST/WebSocket)
- Request/Response transformation
"""

import time
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, status, WebSocket, WebSocketDisconnect
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel, Field

from xinyi_agent.config import settings
from xinyi_agent.logging_config import get_logger
from xinyi_agent.models import (
    Message,
    Session,
    Task,
    TaskStatus,
    ExecutionMode,
    UserMessage,
    AssistantMessage,
)
from xinyi_agent.worker import LangGraphWorker

logger = get_logger(__name__)

# Security utilities
security = HTTPBearer()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


# ===== Data Transfer Objects =====

class ChatRequest(BaseModel):
    """Request model for chat endpoint."""
    message: str
    session_id: Optional[str] = None
    execution_mode: ExecutionMode = ExecutionMode.SYNC
    metadata: dict[str, Any] = Field(default_factory=dict)


class ChatResponse(BaseModel):
    """Response model for chat endpoint."""
    session_id: str
    task_id: str
    message: str
    status: TaskStatus
    metadata: dict[str, Any] = Field(default_factory=dict)


class SessionCreateRequest(BaseModel):
    """Request to create a new session."""
    user_id: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class SessionResponse(BaseModel):
    """Session response model."""
    id: str
    user_id: str
    message_count: int
    created_at: str
    updated_at: str
    is_active: bool


class TaskStatusResponse(BaseModel):
    """Task status response."""
    task_id: str
    session_id: str
    status: TaskStatus
    result: Optional[str] = None
    error: Optional[str] = None
    created_at: str
    completed_at: Optional[str] = None


class PauseRequest(BaseModel):
    """Request to pause task execution."""
    reason: Optional[str] = None


class ResumeRequest(BaseModel):
    """Request to resume paused task."""
    action: Optional[str] = None
    action_input: Optional[Any] = None


class BreakpointRequest(BaseModel):
    """Request to add a breakpoint."""
    node_name: str
    breakpoint_type: str = "before_node"


class RollbackRequest(BaseModel):
    """Request to rollback to a checkpoint."""
    checkpoint_id: str


# ===== Authentication =====

class Token(BaseModel):
    """JWT Token model."""
    access_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    """Token payload data."""
    user_id: Optional[str] = None
    session_id: Optional[str] = None


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify password against hash."""
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """Hash a password."""
    return pwd_context.hash(password)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Create JWT access token."""
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=settings.bff_access_token_expire_minutes))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.bff_secret_key, algorithm=settings.bff_algorithm)


def decode_access_token(token: str) -> Optional[TokenData]:
    """Decode JWT access token."""
    try:
        payload = jwt.decode(token, settings.bff_secret_key, algorithms=[settings.bff_algorithm])
        return TokenData(user_id=payload.get("sub"), session_id=payload.get("session_id"))
    except JWTError:
        return None


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> TokenData:
    """Get current user from JWT token."""
    token_data = decode_access_token(credentials.credentials)
    if not token_data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
        )
    return token_data


# ===== Rate Limiter =====

class RateLimiter:
    """
    In-memory rate limiter using sliding window.
    
    For production, use Redis-based rate limiting.
    """
    
    def __init__(self, requests_per_minute: int = 100):
        self.requests_per_minute = requests_per_minute
        self.requests: dict[str, list[float]] = defaultdict(list)
    
    def is_allowed(self, client_id: str) -> bool:
        """Check if request is allowed for client."""
        now = time.time()
        window_start = now - 60
        
        # Remove old requests
        self.requests[client_id] = [
            req_time for req_time in self.requests[client_id]
            if req_time > window_start
        ]
        
        # Check if under limit
        if len(self.requests[client_id]) < self.requests_per_minute:
            self.requests[client_id].append(now)
            return True
        
        return False
    
    def get_remaining(self, client_id: str) -> int:
        """Get remaining requests for client."""
        now = time.time()
        window_start = now - 60
        
        current_requests = [
            req_time for req_time in self.requests[client_id]
            if req_time > window_start
        ]
        
        return max(0, self.requests_per_minute - len(current_requests))


# ===== Session Manager =====

class SessionManager:
    """
    Manages user sessions with in-memory storage.
    
    For production, use Redis or database-backed storage.
    """
    
    def __init__(self):
        self.sessions: dict[UUID, Session] = {}
        self.user_sessions: dict[str, list[UUID]] = defaultdict(list)
    
    def create_session(self, user_id: str, metadata: Optional[dict[str, Any]] = None) -> Session:
        """Create a new session."""
        session = Session(
            user_id=user_id,
            metadata=metadata or {},
        )
        
        self.sessions[session.id] = session
        self.user_sessions[user_id].append(session.id)
        
        logger.info("Session created", session_id=str(session.id), user_id=user_id)
        return session
    
    def get_session(self, session_id: UUID) -> Optional[Session]:
        """Get session by ID."""
        return self.sessions.get(session_id)
    
    def update_session(self, session_id: UUID, **kwargs: Any) -> Optional[Session]:
        """Update session fields."""
        session = self.sessions.get(session_id)
        if session:
            for key, value in kwargs.items():
                if hasattr(session, key):
                    setattr(session, key, value)
            session.updated_at = datetime.utcnow()
        return session
    
    def add_message_to_session(self, session_id: UUID, message: Message) -> None:
        """Add message to session."""
        session = self.sessions.get(session_id)
        if session:
            session.add_message(message)
    
    def close_session(self, session_id: UUID) -> bool:
        """Close a session."""
        session = self.sessions.get(session_id)
        if session:
            session.is_active = False
            session.updated_at = datetime.utcnow()
            logger.info("Session closed", session_id=str(session_id))
            return True
        return False
    
    def get_user_sessions(self, user_id: str) -> list[Session]:
        """Get all sessions for a user."""
        session_ids = self.user_sessions.get(user_id, [])
        return [self.sessions[sid] for sid in session_ids if sid in self.sessions]


# ===== BFF Router =====

def create_bff_router(
    worker: LangGraphWorker,
    session_manager: SessionManager,
    rate_limiter: RateLimiter,
) -> APIRouter:
    """
    Create BFF API router with all endpoints.
    
    Args:
        worker: LangGraph worker instance
        session_manager: Session manager instance
        rate_limiter: Rate limiter instance
        
    Returns:
        Configured FastAPI router
    """
    
    router = APIRouter(prefix="/api/v1", tags=["BFF"])
    
    @router.post("/auth/login")
    async def login(user_id: str, password: str) -> Token:
        """Authenticate user and return JWT token."""
        # In production, verify against database
        # This is a simplified example
        access_token = create_access_token(
            data={"sub": user_id}
        )
        return Token(access_token=access_token)
    
    @router.post("/sessions", response_model=SessionResponse)
    async def create_session(
        request: SessionCreateRequest,
        current_user: TokenData = Depends(get_current_user),
    ) -> SessionResponse:
        """Create a new session."""
        session = session_manager.create_session(
            user_id=request.user_id,
            metadata=request.metadata,
        )
        
        return SessionResponse(
            id=str(session.id),
            user_id=session.user_id,
            message_count=len(session.messages),
            created_at=session.created_at.isoformat(),
            updated_at=session.updated_at.isoformat(),
            is_active=session.is_active,
        )
    
    @router.get("/sessions/{session_id}", response_model=SessionResponse)
    async def get_session(
        session_id: UUID,
        current_user: TokenData = Depends(get_current_user),
    ) -> SessionResponse:
        """Get session details."""
        session = session_manager.get_session(session_id)
        if not session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Session not found",
            )
        
        return SessionResponse(
            id=str(session.id),
            user_id=session.user_id,
            message_count=len(session.messages),
            created_at=session.created_at.isoformat(),
            updated_at=session.updated_at.isoformat(),
            is_active=session.is_active,
        )
    
    @router.post("/sessions/{session_id}/close")
    async def close_session(
        session_id: UUID,
        current_user: TokenData = Depends(get_current_user),
    ) -> dict[str, Any]:
        """Close a session."""
        success = session_manager.close_session(session_id)
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Session not found",
            )
        
        return {"status": "success", "message": "Session closed"}
    
    @router.post("/chat", response_model=ChatResponse)
    async def chat(
        request: ChatRequest,
        current_user: TokenData = Depends(get_current_user),
    ) -> ChatResponse:
        """
        Send a message and get agent response.
        
        This is the main endpoint for interacting with the agent.
        """
        # Check rate limit
        client_id = current_user.user_id or "anonymous"
        if not rate_limiter.is_allowed(client_id):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded",
                headers={
                    "X-RateLimit-Remaining": str(rate_limiter.get_remaining(client_id))
                },
            )
        
        # Get or create session
        session_id = UUID(request.session_id) if request.session_id else uuid4()
        session = session_manager.get_session(session_id)
        
        if not session:
            session = session_manager.create_session(
                user_id=current_user.user_id or "anonymous",
            )
        
        # Create task
        task = Task(
            session_id=session_id,
            input=request.message,
            execution_mode=request.execution_mode,
        )
        task.start()
        
        # Add user message to session
        user_message = UserMessage(content=request.message)
        session_manager.add_message_to_session(session_id, user_message)
        
        try:
            # Execute agent
            thread_id = f"{session_id}_{task.id}"
            final_state = await worker.execute(
                input_message=request.message,
                session_id=str(session_id),
                thread_id=thread_id,
            )
            
            # Get assistant response from final state
            assistant_messages = [
                m for m in final_state.messages
                if isinstance(m, dict) or hasattr(m, "content")
            ]
            
            last_message = assistant_messages[-1] if assistant_messages else None
            response_content = (
                last_message.content if last_message else "No response generated"
            )
            
            # Complete task
            task.complete(response_content)
            
            # Add assistant message to session
            assistant_message = AssistantMessage(content=response_content)
            session_manager.add_message_to_session(session_id, assistant_message)
            
            return ChatResponse(
                session_id=str(session_id),
                task_id=str(task.id),
                message=response_content,
                status=task.status,
                metadata={
                    "visited_nodes": final_state.visited_nodes,
                    "checkpoint_id": final_state.checkpoint_id,
                },
            )
            
        except Exception as e:
            logger.error("Chat execution failed", error=str(e))
            task.fail(str(e))
            
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Execution failed: {str(e)}",
            )
    
    @router.post("/tasks/{task_id}/pause", response_model=TaskStatusResponse)
    async def pause_task(
        task_id: UUID,
        request: PauseRequest,
        current_user: TokenData = Depends(get_current_user),
    ) -> TaskStatusResponse:
        """Pause a running task."""
        # In production, this would signal the worker to pause
        # For now, we'll just update task status
        
        return TaskStatusResponse(
            task_id=str(task_id),
            session_id="",
            status=TaskStatus.PAUSED,
            created_at=datetime.utcnow().isoformat(),
        )
    
    @router.post("/tasks/{task_id}/resume", response_model=TaskStatusResponse)
    async def resume_task(
        task_id: UUID,
        request: ResumeRequest,
        current_user: TokenData = Depends(get_current_user),
    ) -> TaskStatusResponse:
        """Resume a paused task."""
        # Resume execution
        thread_id = str(task_id)
        
        try:
            final_state = await worker.resume(
                thread_id=thread_id,
                action=request.action,
                action_input=request.action_input,
            )
            
            return TaskStatusResponse(
                task_id=str(task_id),
                session_id="",
                status=TaskStatus.RUNNING,
                created_at=datetime.utcnow().isoformat(),
            )
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Resume failed: {str(e)}",
            )
    
    @router.post("/tasks/{task_id}/breakpoint")
    async def add_breakpoint(
        task_id: UUID,
        request: BreakpointRequest,
        current_user: TokenData = Depends(get_current_user),
    ) -> dict[str, Any]:
        """Add a breakpoint to task execution."""
        thread_id = str(task_id)
        
        await worker.add_breakpoint(
            thread_id=thread_id,
            node_name=request.node_name,
            breakpoint_type=request.breakpoint_type,
        )
        
        return {
            "status": "success",
            "message": f"Breakpoint added at node: {request.node_name}",
        }
    
    @router.post("/tasks/{task_id}/rollback", response_model=TaskStatusResponse)
    async def rollback_task(
        task_id: UUID,
        request: RollbackRequest,
        current_user: TokenData = Depends(get_current_user),
    ) -> TaskStatusResponse:
        """Rollback task to a previous checkpoint."""
        thread_id = str(task_id)
        
        state = await worker.rollback(
            thread_id=thread_id,
            checkpoint_id=request.checkpoint_id,
        )
        
        return TaskStatusResponse(
            task_id=str(task_id),
            session_id="",
            status=TaskStatus.RUNNING,
            created_at=datetime.utcnow().isoformat(),
        )
    
    @router.get("/tasks/{task_id}/status", response_model=TaskStatusResponse)
    async def get_task_status(
        task_id: UUID,
        current_user: TokenData = Depends(get_current_user),
    ) -> TaskStatusResponse:
        """Get current task status."""
        # In production, fetch from worker state
        return TaskStatusResponse(
            task_id=str(task_id),
            session_id="",
            status=TaskStatus.RUNNING,
            created_at=datetime.utcnow().isoformat(),
        )
    
    @router.websocket("/ws/{session_id}")
    async def websocket_endpoint(
        websocket: WebSocket,
        session_id: UUID,
    ):
        """WebSocket endpoint for real-time communication."""
        await websocket.accept()
        
        try:
            while True:
                data = await websocket.receive_text()
                
                # Process message through worker
                # This is simplified - in production, add proper error handling
                final_state = await worker.execute(
                    input_message=data,
                    session_id=str(session_id),
                    thread_id=str(session_id),
                )
                
                # Send response
                response = final_state.messages[-1].content if final_state.messages else "No response"
                await websocket.send_text(response)
                
        except WebSocketDisconnect:
            logger.info("WebSocket disconnected", session_id=str(session_id))
    
    return router
