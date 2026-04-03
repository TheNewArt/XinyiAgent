"""
Command Line Interface for XinyiAgent

Provides CLI commands for:
- Starting the server
- Managing sessions
- Executing tasks
- Monitoring system health
"""

import asyncio
import sys
from typing import Optional

import click
import httpx
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

console = Console()


@click.group()
@click.version_option(version="1.0.0", prog_name="XinyiAgent")
def main() -> None:
    """
    XinyiAgent - Enterprise-grade Industrial Agent CLI
    
    A production-ready agent framework with layered architecture
    powered by LangGraph.
    """
    pass


@main.command()
@click.option("--host", default="0.0.0.0", help="Host to bind to")
@click.option("--port", default=8000, help="Port to bind to")
@click.option("--workers", default=4, help="Number of worker processes")
@click.option("--reload", is_flag=True, help="Enable auto-reload")
def start(host: str, port: int, workers: int, reload: bool) -> None:
    """Start the XinyiAgent server."""
    import uvicorn
    
    console.print(Panel.fit(
        f"[bold blue]Starting XinyiAgent Server[/bold blue]\n\n"
        f"Host: [cyan]{host}[/cyan]\n"
        f"Port: [cyan]{port}[/cyan]\n"
        f"Workers: [cyan]{workers}[/cyan]\n"
        f"Reload: [cyan]{reload}[/cyan]",
        title="Server Configuration",
    ))
    
    try:
        uvicorn.run(
            "xinyi_agent.main:app",
            host=host,
            port=port,
            workers=workers,
            reload=reload,
        )
    except Exception as e:
        console.print(f"[red]Error starting server:[/red] {e}")
        sys.exit(1)


@main.command()
@click.option("--url", default="http://localhost:8000", help="Server URL")
def health(url: str) -> None:
    """Check server health status."""
    try:
        response = httpx.get(f"{url}/health")
        response.raise_for_status()
        
        health_data = response.json()
        
        table = Table(title="Health Status")
        table.add_column("Check", style="cyan")
        table.add_column("Status", style="green")
        
        overall_status = health_data.get("status", "unknown")
        
        for check_name, check_data in health_data.get("checks", {}).items():
            status = check_data.get("status", "unknown")
            table.add_row(check_name, f"[{'green' if status == 'healthy' else 'red'}]{status}[/{'green' if status == 'healthy' else 'red'}]")
        
        console.print(table)
        console.print(f"\nOverall Status: [bold {'green' if overall_status == 'healthy' else 'red'}]{overall_status}[/{'green' if overall_status == 'healthy' else 'red'}]")
        
    except httpx.HTTPError as e:
        console.print(f"[red]Error checking health:[/red] {e}")
        sys.exit(1)


@main.command()
@click.option("--url", default="http://localhost:8000", help="Server URL")
def metrics(url: str) -> None:
    """Display Prometheus metrics."""
    try:
        response = httpx.get(f"{url}/metrics")
        response.raise_for_status()
        
        console.print(Panel(
            response.text[:2000] + "..." if len(response.text) > 2000 else response.text,
            title="Prometheus Metrics",
            subtitle="Truncated to 2000 characters",
        ))
        
    except httpx.HTTPError as e:
        console.print(f"[red]Error fetching metrics:[/red] {e}")
        sys.exit(1)


@main.command()
@click.option("--url", default="http://localhost:8000", help="Server URL")
@click.option("--message", prompt="Your message", help="Message to send")
@click.option("--session-id", default=None, help="Session ID")
def chat(url: str, message: str, session_id: Optional[str]) -> None:
    """Send a chat message to the agent."""
    try:
        payload = {
            "message": message,
            "session_id": session_id,
        }
        
        console.print(f"\n[bold blue]You:[/bold blue] {message}\n")
        
        response = httpx.post(f"{url}/api/v1/chat", json=payload, timeout=60.0)
        response.raise_for_status()
        
        result = response.json()
        
        console.print(f"[bold green]Agent:[/bold green] {result['message']}\n")
        console.print(f"Session ID: [cyan]{result['session_id']}[/cyan]")
        console.print(f"Task ID: [cyan]{result['task_id']}[/cyan]")
        console.print(f"Status: [green]{result['status']}[/green]")
        
        if result.get("metadata"):
            console.print(f"Visited Nodes: {result['metadata'].get('visited_nodes', [])}")
        
    except httpx.HTTPError as e:
        console.print(f"[red]Error:[/red] {e}")
        sys.exit(1)


@main.command()
@click.option("--url", default="http://localhost:8000", help="Server URL")
def tools(url: str) -> None:
    """List available tools."""
    try:
        response = httpx.get(f"{url}/api/v1/tools")
        response.raise_for_status()
        
        tools_data = response.json()
        
        table = Table(title="Available Tools")
        table.add_column("Name", style="cyan")
        table.add_column("Description", style="white")
        
        for tool in tools_data.get("tools", []):
            table.add_row(tool["name"], tool["description"][:80] + "..." if len(tool["description"]) > 80 else tool["description"])
        
        console.print(table)
        
    except httpx.HTTPError as e:
        console.print(f"[red]Error fetching tools:[/red] {e}")
        sys.exit(1)


@main.command()
@click.argument("message")
@click.option("--output", "-o", default=None, help="Output file")
def analyze(message: str, output: Optional[str]) -> None:
    """
    Analyze a message without sending to server.
    
    This is useful for testing and development.
    """
    from xinyi_agent.worker import AgentGraphBuilder, LangGraphWorker
    from xinyi_agent.tool_server import create_built_in_tools
    
    console.print("[bold blue]Analyzing message locally...[/bold blue]\n")
    
    # Create worker with built-in tools
    tools = create_built_in_tools()
    worker = LangGraphWorker(tools=tools, enable_checkpointing=True)
    
    # Display graph structure
    console.print("[bold]Execution Graph Structure:[/bold]")
    console.print(worker.get_graph_visualization())
    console.print()
    
    console.print(f"[bold]Message:[/bold] {message}\n")
    console.print("[yellow]Note: Full execution requires running server[/yellow]")


@main.group()
def session() -> None:
    """Session management commands."""
    pass


@session.command("create")
@click.option("--url", default="http://localhost:8000", help="Server URL")
@click.option("--user-id", required=True, help="User ID")
def session_create(url: str, user_id: str) -> None:
    """Create a new session."""
    try:
        response = httpx.post(
            f"{url}/api/v1/sessions",
            json={"user_id": user_id},
        )
        response.raise_for_status()
        
        session_data = response.json()
        
        console.print(Panel.fit(
            f"Session ID: [cyan]{session_data['id']}[/cyan]\n"
            f"User ID: [white]{session_data['user_id']}[/white]\n"
            f"Created: [green]{session_data['created_at']}[/green]",
            title="Session Created",
        ))
        
    except httpx.HTTPError as e:
        console.print(f"[red]Error creating session:[/red] {e}")
        sys.exit(1)


@main.group()
def task() -> None:
    """Task management commands."""
    pass


@task.command("status")
@click.option("--url", default="http://localhost:8000", help="Server URL")
@click.option("--task-id", required=True, help="Task ID")
def task_status(url: str, task_id: str) -> None:
    """Get task status."""
    try:
        response = httpx.get(f"{url}/api/v1/tasks/{task_id}/status")
        response.raise_for_status()
        
        task_data = response.json()
        
        table = Table(title=f"Task Status: {task_id}")
        table.add_column("Property", style="cyan")
        table.add_column("Value", style="white")
        
        table.add_row("Status", task_data["status"])
        table.add_row("Session ID", task_data["session_id"])
        table.add_row("Created At", task_data["created_at"])
        
        if task_data.get("result"):
            table.add_row("Result", task_data["result"])
        
        if task_data.get("error"):
            table.add_row("Error", f"[red]{task_data['error']}[/red]")
        
        console.print(table)
        
    except httpx.HTTPError as e:
        console.print(f"[red]Error getting task status:[/red] {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
