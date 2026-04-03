"""
XinyiAgent Main Application

This is the main entry point for the XinyiAgent server.
It initializes all layers and starts the FastAPI application.
"""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from xinyi_agent.config import settings
from xinyi_agent.logging_config import get_logger, setup_logging
from xinyi_agent.tool_server import ToolServer, create_built_in_tools
from xinyi_agent.worker import LangGraphWorker
from xinyi_agent.bff import create_bff_router, SessionManager, RateLimiter
from xinyi_agent.monitoring import setup_monitoring, HealthChecker

# Setup logging
setup_logging()
logger = get_logger(__name__)


# Global instances
tool_server: ToolServer
worker: LangGraphWorker
session_manager: SessionManager
rate_limiter: RateLimiter
health_checker: HealthChecker


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Application lifespan manager.
    
    Handles startup and shutdown events.
    """
    global tool_server, worker, session_manager, rate_limiter, health_checker
    
    # ===== Startup =====
    logger.info("Starting XinyiAgent...")
    
    # Initialize Tool Server
    logger.info("Initializing Tool Server...")
    tool_server = ToolServer()
    
    # Register built-in tools
    built_in_tools = create_built_in_tools()
    for tool in built_in_tools:
        tool_server.register_tool(tool, categories=["built-in"])
    
    logger.info("Tool Server initialized", tools_count=len(built_in_tools))
    
    # Initialize Worker
    logger.info("Initializing Worker...")
    worker = LangGraphWorker(
        tools=tool_server.registry.get_all(),
        enable_checkpointing=True,
        enable_human_approval=settings.human_approval_required,
        max_iterations=settings.worker_max_iterations,
    )
    logger.info("Worker initialized")
    
    # Initialize Session Manager
    logger.info("Initializing Session Manager...")
    session_manager = SessionManager()
    
    # Initialize Rate Limiter
    logger.info("Initializing Rate Limiter...")
    rate_limiter = RateLimiter(requests_per_minute=settings.bff_rate_limit_per_minute)
    
    # Setup monitoring
    logger.info("Setting up Monitoring...")
    health_checker = setup_monitoring(app)
    
    # Register health checks
    health_checker.register_check("tool_server", lambda: True)
    health_checker.register_check("worker", lambda: True)
    
    logger.info("XinyiAgent started successfully")
    
    yield
    
    # ===== Shutdown =====
    logger.info("Shutting down XinyiAgent...")
    
    # Cleanup resources here
    # e.g., close database connections, stop background tasks, etc.
    
    logger.info("XinyiAgent shutdown completed")


def create_app() -> FastAPI:
    """
    Create and configure the FastAPI application.
    
    Returns:
        Configured FastAPI application
    """
    app = FastAPI(
        title="XinyiAgent",
        description="Enterprise-grade Industrial Agent with LangGraph",
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )
    
    # Add CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # Configure appropriately for production
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # Include BFF router
    bff_router = create_bff_router(worker, session_manager, rate_limiter)
    app.include_router(bff_router)
    
    # Add Tool Server router
    @app.get("/api/v1/tools", tags=["Tools"])
    async def list_tools():
        """List all available tools."""
        return {"tools": tool_server.registry.list_tools()}
    
    @app.post("/api/v1/tools/{tool_name}/execute", tags=["Tools"])
    async def execute_tool(tool_name: str, arguments: dict):
        """Execute a specific tool."""
        result = await tool_server.execute_tool(tool_name, arguments)
        return result
    
    # Root endpoint
    @app.get("/", tags=["Root"])
    async def root():
        """Root endpoint with API information."""
        return {
            "name": "XinyiAgent",
            "version": "1.0.0",
            "description": "Enterprise-grade Industrial Agent",
            "docs": "/docs",
            "health": "/health",
            "metrics": "/metrics",
        }
    
    logger.info("FastAPI application created")
    
    return app


# Create application instance
app = create_app()


def main() -> None:
    """
    Main entry point for running the server.
    
    Can be called from CLI or used programmatically.
    """
    import uvicorn
    
    logger.info(
        "Starting server",
        host=settings.host,
        port=settings.port,
        workers=settings.workers,
    )
    
    uvicorn.run(
        "xinyi_agent.main:app",
        host=settings.host,
        port=settings.port,
        workers=settings.workers,
        reload=settings.is_development,
        log_level=settings.log_level.lower(),
    )


if __name__ == "__main__":
    main()
