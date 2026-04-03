"""
Examples for XinyiAgent

This module demonstrates how to use the XinyiAgent framework:
- Basic usage
- Custom tools
- Advanced graph configurations
- Human-in-the-loop scenarios
"""

import asyncio
from typing import Any

from langchain_core.tools import tool


# ===== Example 1: Basic Usage =====

async def example_basic_usage():
    """
    Basic example showing how to use XinyiAgent.
    """
    from xinyi_agent.worker import LangGraphWorker
    from xinyi_agent.tool_server import create_built_in_tools
    
    # Create worker with built-in tools
    tools = create_built_in_tools()
    worker = LangGraphWorker(
        tools=tools,
        enable_checkpointing=True,
    )
    
    # Execute a task
    result = await worker.execute(
        input_message="What is 25 * 42?",
        session_id="example_session",
        thread_id="example_thread_1",
    )
    
    print("Result:", result)
    print("Visited nodes:", result.visited_nodes)


# ===== Example 2: Custom Tools =====

@tool
def weather_lookup(city: str) -> dict[str, Any]:
    """
    Get current weather for a city.
    
    Args:
        city: City name
        
    Returns:
        Weather information
    """
    # Mock weather data
    return {
        "city": city,
        "temperature": 72,
        "condition": "sunny",
        "humidity": 45,
    }


@tool
def currency_converter(amount: float, from_currency: str, to_currency: str) -> dict[str, Any]:
    """
    Convert currency amounts.
    
    Args:
        amount: Amount to convert
        from_currency: Source currency code
        to_currency: Target currency code
        
    Returns:
        Conversion result
    """
    # Mock conversion rate
    rate = 1.1 if from_currency == "USD" and to_currency == "EUR" else 0.9
    
    return {
        "original_amount": amount,
        "from_currency": from_currency,
        "to_currency": to_currency,
        "converted_amount": amount * rate,
        "rate": rate,
    }


async def example_custom_tools():
    """
    Example showing how to add custom tools.
    """
    from xinyi_agent.worker import LangGraphWorker
    
    # Create worker with custom tools
    custom_tools = [weather_lookup, currency_converter]
    worker = LangGraphWorker(
        tools=custom_tools,
        enable_checkpointing=True,
        enable_human_approval=True,
    )
    
    # Execute tasks with custom tools
    result = await worker.execute(
        input_message="What's the weather in New York?",
        session_id="custom_tools_session",
        thread_id="custom_thread_1",
    )
    
    print("Weather result:", result)
    
    # Currency conversion
    result2 = await worker.execute(
        input_message="Convert 100 USD to EUR",
        session_id="custom_tools_session",
        thread_id="custom_thread_2",
    )
    
    print("Currency result:", result2)


# ===== Example 3: Parallel Execution =====

async def example_parallel_execution():
    """
    Example showing parallel tool execution.
    """
    from xinyi_agent.worker import LangGraphWorker, AgentGraphBuilder
    
    # Create multiple tools that can run in parallel
    tools = [weather_lookup, currency_converter]
    
    # Build graph with parallel execution
    builder = AgentGraphBuilder(tools=tools)
    builder.set_execution_mode("parallel")
    builder.enable_human_in_loop(False)
    
    worker = LangGraphWorker(
        tools=tools,
        enable_checkpointing=True,
    )
    
    # Execute with parallel tool calls
    result = await worker.execute(
        input_message="Get weather for NYC and convert 50 USD to EUR",
        session_id="parallel_session",
        thread_id="parallel_thread_1",
    )
    
    print("Parallel execution result:", result)


# ===== Example 4: Human-in-the-Loop =====

async def example_human_in_loop():
    """
    Example showing human approval workflow.
    """
    from xinyi_agent.worker import LangGraphWorker
    
    tools = [currency_converter]
    
    worker = LangGraphWorker(
        tools=tools,
        enable_checkpointing=True,
        enable_human_approval=True,  # Enable human approval
    )
    
    try:
        # This will pause at human approval node
        result = await worker.execute(
            input_message="Convert 1000 USD to EUR",
            session_id="human_loop_session",
            thread_id="human_thread_1",
        )
    except Exception as e:
        # Execution paused for human approval
        print("Paused for approval:", str(e))
        
        # Resume with approval
        resumed_result = await worker.resume(
            thread_id="human_thread_1",
            action="approve",
            action_input={"approved": True},
        )
        
        print("Resumed result:", resumed_result)


# ===== Example 5: Breakpoints and Debugging =====

async def example_breakpoints():
    """
    Example showing how to use breakpoints for debugging.
    """
    from xinyi_agent.worker import LangGraphWorker
    
    tools = [weather_lookup, currency_converter]
    worker = LangGraphWorker(
        tools=tools,
        enable_checkpointing=True,
    )
    
    # Add breakpoint before tool execution
    await worker.add_breakpoint(
        thread_id="debug_thread_1",
        node_name="tools",
        breakpoint_type="before_node",
    )
    
    # Execute - will pause at breakpoint
    try:
        result = await worker.execute(
            input_message="What's the weather in Boston?",
            session_id="debug_session",
            thread_id="debug_thread_1",
        )
    except Exception:
        print("Paused at breakpoint")
        
        # Inspect state
        state = await worker.get_state(thread_id="debug_thread_1")
        print("State at breakpoint:", state)
        
        # Resume
        result = await worker.resume(thread_id="debug_thread_1")
        print("Final result:", result)


# ===== Example 6: Error Handling and Retry =====

async def example_error_handling():
    """
    Example showing error handling with retry.
    """
    from xinyi_agent.worker import LangGraphWorker
    
    @tool
    def flaky_tool(input_text: str) -> str:
        """A tool that sometimes fails."""
        import random
        if random.random() < 0.5:
            raise Exception("Random failure")
        return f"Success: {input_text}"
    
    worker = LangGraphWorker(
        tools=[flaky_tool],
        enable_checkpointing=True,
    )
    
    worker.graph_builder.enable_retry_mechanism(
        enabled=True,
        max_retries=3,
    )
    
    # Execute - will retry on failure
    result = await worker.execute(
        input_message="Test the flaky tool",
        session_id="retry_session",
        thread_id="retry_thread_1",
    )
    
    print("Retry result:", result)


# ===== Example 7: State Management =====

async def example_state_management():
    """
    Example showing state management and checkpointing.
    """
    from xinyi_agent.worker import LangGraphWorker
    
    worker = LangGraphWorker(
        tools=[weather_lookup],
        enable_checkpointing=True,
    )
    
    # First execution
    result1 = await worker.execute(
        input_message="Weather in Chicago",
        session_id="state_session",
        thread_id="state_thread_1",
    )
    
    checkpoint_id = result1.checkpoint_id
    print("Checkpoint ID:", checkpoint_id)
    
    # Get state at checkpoint
    state = await worker.get_state(thread_id="state_thread_1")
    print("Current state:", state)
    
    # Rollback to checkpoint
    rolled_back_state = await worker.rollback(
        thread_id="state_thread_1",
        checkpoint_id=checkpoint_id,
    )
    
    print("Rolled back state:", rolled_back_state)


# ===== Example 8: Graph Visualization =====

async def example_graph_visualization():
    """
    Example showing how to visualize execution graph.
    """
    from xinyi_agent.worker import LangGraphWorker
    
    tools = [weather_lookup, currency_converter]
    worker = LangGraphWorker(tools=tools)
    
    # Get Mermaid diagram
    mermaid = worker.get_graph_visualization()
    
    print("Execution Graph (Mermaid):")
    print(mermaid)
    
    # Can be rendered at: https://mermaid.live/


# ===== Example 9: BFF Integration =====

async def example_bff_integration():
    """
    Example showing BFF layer integration.
    """
    import httpx
    
    # Chat endpoint
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "http://localhost:8000/api/v1/chat",
            json={
                "message": "What is 15 + 27?",
                "execution_mode": "sync",
            },
            timeout=60.0,
        )
        
        result = response.json()
        print("Chat result:", result)
    
    # Get task status
    task_id = result["task_id"]
    status_response = await client.get(
        f"http://localhost:8000/api/v1/tasks/{task_id}/status"
    )
    
    print("Task status:", status_response.json())


# ===== Example 10: Monitoring Integration =====

async def example_monitoring():
    """
    Example showing monitoring and metrics.
    """
    import httpx
    
    async with httpx.AsyncClient() as client:
        # Health check
        health = await client.get("http://localhost:8000/health")
        print("Health:", health.json())
        
        # Metrics (Prometheus format)
        metrics = await client.get("http://localhost:8000/metrics")
        print("Metrics preview:", metrics.text[:500])


# ===== Main Runner =====

async def run_all_examples():
    """Run all examples sequentially."""
    print("=" * 60)
    print("XinyiAgent Examples")
    print("=" * 60)
    
    examples = [
        ("Basic Usage", example_basic_usage),
        ("Custom Tools", example_custom_tools),
        ("Parallel Execution", example_parallel_execution),
        ("Human-in-the-Loop", example_human_in_loop),
        ("Breakpoints", example_breakpoints),
        ("Error Handling", example_error_handling),
        ("State Management", example_state_management),
        ("Graph Visualization", example_graph_visualization),
    ]
    
    for name, example_func in examples:
        print(f"\n{'=' * 60}")
        print(f"Running: {name}")
        print(f"{'=' * 60}\n")
        
        try:
            await example_func()
        except Exception as e:
            print(f"Example failed: {e}")
    
    print("\n" + "=" * 60)
    print("All examples completed!")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(run_all_examples())
