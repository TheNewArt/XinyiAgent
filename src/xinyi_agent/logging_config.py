"""
Logging Configuration for XinyiAgent

Structured logging with OpenTelemetry integration for distributed tracing.
Uses structlog for high-performance structured logging.
"""

import logging
import sys
from typing import Any

import structlog
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.logging import LoggingInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter

from xinyi_agent.config import settings


def setup_logging() -> None:
    """
    Configure structured logging and OpenTelemetry tracing.
    
    This function sets up:
    - Structured logging with JSON output
    - OpenTelemetry tracing for distributed tracing
    - Correlation between logs and traces
    """
    
    # Configure standard library logging
    logging.basicConfig(
        format="%(message)s",
        level=getattr(logging, settings.log_level.upper()),
        stream=sys.stdout,
    )
    
    # Configure OpenTelemetry tracing
    if settings.enable_tracing:
        resource = Resource.create({
            "service.name": "xinyi-agent",
            "service.version": "1.0.0",
            "deployment.environment": settings.env,
        })
        
        tracer_provider = TracerProvider(resource=resource)
        
        # Add exporters
        tracer_provider.add_span_processor(BatchSpanProcessor(
            OTLPSpanExporter(endpoint=settings.tracing_endpoint)
        ))
        tracer_provider.add_span_processor(BatchSpanProcessor(
            ConsoleSpanExporter()
        ))
        
        trace.set_tracer_provider(tracer_provider)
        
        # Instrument logging with OpenTelemetry
        LoggingInstrumentor().instrument(set_logging_format=False)
    
    # Configure structlog
    structlog.configure(
        processors=[
            # Add OpenTelemetry context to logs
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.CallsiteParameterAdder(
                {
                    structlog.processors.CallsiteParameter.FILENAME,
                    structlog.processors.CallsiteParameter.FUNC_NAME,
                    structlog.processors.CallsiteParameter.LINENO,
                }
            ),
            # Add trace context if available
            add_trace_context,
            # Format output
            structlog.processors.JSONRenderer() if settings.is_production else 
            structlog.dev.ConsoleRenderer(colors=True),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, settings.log_level.upper())
        ),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


def add_trace_context(
    logger: logging.Logger,
    method_name: str,
    event_dict: dict[str, Any],
) -> dict[str, Any]:
    """
    Add OpenTelemetry trace context to log entries.
    
    This enables correlation between logs and traces for better debugging.
    """
    span = trace.get_current_span()
    if span.is_recording():
        ctx = span.get_span_context()
        event_dict["trace_id"] = format_trace_id(ctx.trace_id)
        event_dict["span_id"] = format_span_id(ctx.span_id)
    return event_dict


def format_trace_id(trace_id: int) -> str:
    """Format trace ID as hex string."""
    return format(trace_id, "032x")


def format_span_id(span_id: int) -> str:
    """Format span ID as hex string."""
    return format(span_id, "016x")


def get_logger(name: str = __name__) -> structlog.BoundLogger:
    """
    Get a structured logger instance.
    
    Args:
        name: Logger name, typically __name__
        
    Returns:
        Configured structlog logger
    """
    return structlog.get_logger(name)
