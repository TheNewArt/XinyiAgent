"""
XinyiAgent - Enterprise-grade Industrial Agent Framework

A production-ready agent framework with layered architecture:
- Client Layer: User/System entry point
- BFF Layer: Backend for Frontend - unified access, session management, routing
- Tool Server Layer: Unified middleware for all external capabilities
- Worker Layer: Agent brain powered by LangGraph with controllable graph execution

Features:
- Breakpoint support
- Pause/Resume capabilities
- Rollback mechanism
- Monitoring and logging
- Full traceability
- Graph-based execution (parallel, conditional, sub-workflows, human-in-loop, retry)
"""

__version__ = "1.0.0"
__author__ = "XinyiAgent Team"

from xinyi_agent.config import settings
from xinyi_agent.logging_config import setup_logging

# Setup logging on import
setup_logging()

__all__ = ["settings", "setup_logging"]
