"""
Worker Layer - LangGraph-based Agent Execution Engine

This is the brain of the agent, responsible for:
- Reasoning and planning
- Graph-based execution (parallel, conditional, sub-workflows)
- Human-in-the-loop interactions
- Exception handling and retry logic
- Checkpointing for pause/resume/rollback

The worker uses LangGraph to create controllable, observable execution graphs.
"""

from typing import Annotated, Any, Literal, Optional, Sequence
from uuid import uuid4

from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command, Interrupt

from xinyi_agent.logging_config import get_logger

logger = get_logger(__name__)


# ===== Agent State Definition =====

class AgentState(dict):
    """
    State container for LangGraph agent execution.
    
    This state is threaded through all nodes in the graph and
    supports checkpointing for pause/resume capabilities.
    """
    
    def __init__(
        self,
        messages: Sequence[BaseMessage] = [],
        current_node: Optional[str] = None,
        visited_nodes: list[str] = [],
        variables: Optional[dict[str, Any]] = None,
        breakpoints: Optional[list[dict[str, Any]]] = None,
        checkpoint_id: str = "",
        metadata: Optional[dict[str, Any]] = None,
        **kwargs: Any,
    ):
        super().__init__(
            messages=messages,
            current_node=current_node,
            visited_nodes=visited_nodes,
            variables=variables or {},
            breakpoints=breakpoints or [],
            checkpoint_id=checkpoint_id or str(uuid4()),
            metadata=metadata or {},
            **kwargs,
        )
    
    @property
    def messages(self) -> list[BaseMessage]:
        return self.get("messages", [])
    
    @messages.setter
    def messages(self, value: list[BaseMessage]) -> None:
        self["messages"] = value
    
    @property
    def current_node(self) -> Optional[str]:
        return self.get("current_node")
    
    @current_node.setter
    def current_node(self, value: Optional[str]) -> None:
        self["current_node"] = value
    
    @property
    def visited_nodes(self) -> list[str]:
        return self.get("visited_nodes", [])
    
    @visited_nodes.setter
    def visited_nodes(self, value: list[str]) -> None:
        self["visited_nodes"] = value
    
    @property
    def variables(self) -> dict[str, Any]:
        return self.get("variables", {})
    
    @variables.setter
    def variables(self, value: dict[str, Any]) -> None:
        self["variables"] = value
    
    @property
    def breakpoints(self) -> list[dict[str, Any]]:
        return self.get("breakpoints", [])
    
    @breakpoints.setter
    def breakpoints(self, value: list[dict[str, Any]]) -> None:
        self["breakpoints"] = value
    
    @property
    def checkpoint_id(self) -> str:
        return self.get("checkpoint_id", str(uuid4()))
    
    @checkpoint_id.setter
    def checkpoint_id(self, value: str) -> None:
        self["checkpoint_id"] = value
    
    @property
    def metadata(self) -> dict[str, Any]:
        return self.get("metadata", {})
    
    @metadata.setter
    def metadata(self, value: dict[str, Any]) -> None:
        self["metadata"] = value


# ===== Node Implementations =====

def planner_node(state: AgentState) -> AgentState:
    """
    Planner node: Analyzes input and creates execution plan.
    
    This node uses LLM to understand the task and break it down
    into subtasks that can be executed in parallel or sequence.
    """
    logger.info("planner_node", current_node="planner", state_checkpoint=state.checkpoint_id)
    
    # Add planner marker to state
    state.current_node = "planner"
    state.visited_nodes = state.visited_nodes + ["planner"]
    
    # In production, this would use LLM to create a plan
    # For now, we'll add a system message
    plan_message = AIMessage(
        content="Planning phase: Analyzing task requirements and creating execution strategy.",
        additional_kwargs={"node_type": "planner"},
    )
    
    state.messages = state.messages + [plan_message]
    
    return state


def reasoning_node(state: AgentState) -> AgentState:
    """
    Reasoning node: Performs deep analysis and reasoning.
    
    This node handles complex reasoning tasks that require
    multiple steps of logical deduction.
    """
    logger.info("reasoning_node", current_node="reasoning", state_checkpoint=state.checkpoint_id)
    
    state.current_node = "reasoning"
    state.visited_nodes = state.visited_nodes + ["reasoning"]
    
    reasoning_message = AIMessage(
        content="Reasoning phase: Performing analysis and drawing conclusions.",
        additional_kwargs={"node_type": "reasoning"},
    )
    
    state.messages = state.messages + [reasoning_message]
    
    return state


def tool_execution_node(state: AgentState, tools: list[BaseTool]) -> AgentState:
    """
    Tool execution node: Executes external tools.
    
    This node handles calling external tools and APIs,
    collecting results for further processing.
    """
    logger.info("tool_execution_node", current_node="tools", state_checkpoint=state.checkpoint_id)
    
    state.current_node = "tools"
    state.visited_nodes = state.visited_nodes + ["tools"]
    
    # Create ToolNode for execution
    tool_node = ToolNode(tools)
    
    # Tool execution happens through the tool_node
    # Results will be added to messages as ToolMessages
    
    return state


def human_approval_node(state: AgentState) -> AgentState:
    """
    Human approval node: Requests human intervention.
    
    This node pauses execution and waits for human approval
    before proceeding with critical operations.
    """
    logger.info("human_approval_node", current_node="human_approval", state_checkpoint=state.checkpoint_id)
    
    state.current_node = "human_approval"
    state.visited_nodes = state.visited_nodes + ["human_approval"]
    
    # Interrupt execution to wait for human input
    # This creates a pause point that can be resumed
    interrupt_value = Interrupt(
        value={
            "type": "human_approval",
            "message": "Human approval required for next step",
            "state": state,
        },
        resumable=True,
        ns=["human_approval"],
    )
    
    # Raise interrupt to pause execution
    raise interrupt_value


def error_handler_node(state: AgentState) -> AgentState:
    """
    Error handler node: Handles exceptions and failures.
    
    This node implements retry logic and error recovery strategies.
    """
    logger.warning("error_handler_node", current_node="error_handler", state_checkpoint=state.checkpoint_id)
    
    state.current_node = "error_handler"
    state.visited_nodes = state.visited_nodes + ["error_handler"]
    
    error_message = AIMessage(
        content="Error handling phase: Analyzing failure and determining recovery strategy.",
        additional_kwargs={"node_type": "error_handler"},
    )
    
    state.messages = state.messages + [error_message]
    
    return state


def aggregator_node(state: AgentState) -> AgentState:
    """
    Aggregator node: Combines results from parallel executions.
    
    This node collects and merges results from multiple
    parallel tool calls or sub-tasks.
    """
    logger.info("aggregator_node", current_node="aggregator", state_checkpoint=state.checkpoint_id)
    
    state.current_node = "aggregator"
    state.visited_nodes = state.visited_nodes + ["aggregator"]
    
    aggregator_message = AIMessage(
        content="Aggregation phase: Combining results from parallel executions.",
        additional_kwargs={"node_type": "aggregator"},
    )
    
    state.messages = state.messages + [aggregator_message]
    
    return state


def finalizer_node(state: AgentState) -> AgentState:
    """
    Finalizer node: Prepares final output.
    
    This node formats and validates the final response
    before returning to the client.
    """
    logger.info("finalizer_node", current_node="finalizer", state_checkpoint=state.checkpoint_id)
    
    state.current_node = "finalizer"
    state.visited_nodes = state.visited_nodes + ["finalizer"]
    
    final_message = AIMessage(
        content="Finalization phase: Preparing and validating final output.",
        additional_kwargs={"node_type": "finalizer"},
    )
    
    state.messages = state.messages + [final_message]
    
    return state


# ===== Graph Builder =====

class AgentGraphBuilder:
    """
    Builder for creating configurable agent execution graphs.
    
    Supports:
    - Sequential execution
    - Parallel execution
    - Conditional branching
    - Sub-workflows
    - Human-in-the-loop
    - Error handling with retry
    """
    
    def __init__(self, tools: Optional[list[BaseTool]] = None):
        self.tools = tools or []
        self.graph: Optional[StateGraph] = None
        self.execution_mode: str = "sequential"
        self.enable_human_approval: bool = False
        self.enable_retry: bool = True
        self.max_retries: int = 3
    
    def set_execution_mode(self, mode: Literal["sequential", "parallel", "hybrid"]) -> "AgentGraphBuilder":
        """Set the execution mode for the graph."""
        self.execution_mode = mode
        return self
    
    def enable_human_in_loop(self, enabled: bool = True) -> "AgentGraphBuilder":
        """Enable human approval checkpoints."""
        self.enable_human_approval = enabled
        return self
    
    def enable_retry_mechanism(self, enabled: bool = True, max_retries: int = 3) -> "AgentGraphBuilder":
        """Enable automatic retry on failures."""
        self.enable_retry = enabled
        self.max_retries = max_retries
        return self
    
    def build(self) -> StateGraph:
        """
        Build the execution graph based on configuration.
        
        Returns:
            Configured StateGraph ready for compilation
        """
        # Initialize graph with AgentState
        self.graph = StateGraph(AgentState)
        
        # Add all nodes
        self.graph.add_node("planner", planner_node)
        self.graph.add_node("reasoning", reasoning_node)
        
        if self.tools:
            self.graph.add_node("tools", lambda state: tool_execution_node(state, self.tools))
        
        if self.enable_human_approval:
            self.graph.add_node("human_approval", human_approval_node)
        
        if self.enable_retry:
            self.graph.add_node("error_handler", error_handler_node)
        
        if self.execution_mode in ["parallel", "hybrid"]:
            self.graph.add_node("aggregator", aggregator_node)
        
        self.graph.add_node("finalizer", finalizer_node)
        
        # Set entry point
        self.graph.set_entry_point("planner")
        
        # Build edges based on execution mode
        if self.execution_mode == "sequential":
            self._build_sequential_graph()
        elif self.execution_mode == "parallel":
            self._build_parallel_graph()
        elif self.execution_mode == "hybrid":
            self._build_hybrid_graph()
        
        return self.graph
    
    def _build_sequential_graph(self) -> None:
        """Build sequential execution graph."""
        # planner -> reasoning -> tools -> finalizer
        self.graph.add_edge("planner", "reasoning")
        
        if self.tools:
            if self.enable_human_approval:
                self.graph.add_edge("reasoning", "human_approval")
                self.graph.add_edge("human_approval", "tools")
            else:
                self.graph.add_edge("reasoning", "tools")
            
            self.graph.add_edge("tools", "finalizer")
        else:
            self.graph.add_edge("reasoning", "finalizer")
    
    def _build_parallel_graph(self) -> None:
        """Build parallel execution graph with fan-out/fan-in."""
        self.graph.add_edge("planner", "reasoning")
        
        # Fan-out to tools (parallel execution)
        if self.tools:
            # In LangGraph, parallel execution is handled by the ToolNode
            if self.enable_human_approval:
                self.graph.add_edge("reasoning", "human_approval")
                self.graph.add_edge("human_approval", "tools")
            else:
                self.graph.add_edge("reasoning", "tools")
            
            # Fan-in through aggregator
            self.graph.add_edge("tools", "aggregator")
            self.graph.add_edge("aggregator", "finalizer")
        else:
            self.graph.add_edge("reasoning", "finalizer")
    
    def _build_hybrid_graph(self) -> None:
        """Build hybrid graph with both sequential and parallel paths."""
        # Similar to parallel but with conditional branches
        self.graph.add_edge("planner", "reasoning")
        
        # Conditional routing would be implemented here
        # based on the task requirements
        if self.tools:
            if self.enable_human_approval:
                self.graph.add_edge("reasoning", "human_approval")
                self.graph.add_edge("human_approval", "tools")
            else:
                self.graph.add_edge("reasoning", "tools")
            
            self.graph.add_edge("tools", "aggregator")
            self.graph.add_edge("aggregator", "finalizer")
        else:
            self.graph.add_edge("reasoning", "finalizer")
    
    def add_conditional_edge(
        self,
        source: str,
        condition_key: str,
        branches: dict[str, str],
        default: str = "finalizer",
    ) -> "AgentGraphBuilder":
        """
        Add conditional branching to the graph.
        
        Args:
            source: Source node
            condition_key: Key in state to check for condition
            branches: Mapping of condition values to target nodes
            default: Default target if no condition matches
        """
        def route_by_condition(state: AgentState) -> str:
            """Routing function based on state."""
            value = state.variables.get(condition_key)
            return branches.get(value, default)
        
        self.graph.add_conditional_edges(source, route_by_condition)
        return self


# ===== Main Worker Class =====

class LangGraphWorker:
    """
    Main worker class that executes agent tasks using LangGraph.
    
    Features:
    - Checkpointing for pause/resume
    - Breakpoint support
    - Execution tracing
    - Error handling with retry
    """
    
    def __init__(
        self,
        tools: Optional[list[BaseTool]] = None,
        enable_checkpointing: bool = True,
        enable_human_approval: bool = False,
        max_iterations: int = 50,
    ):
        self.tools = tools or []
        self.enable_checkpointing = enable_checkpointing
        self.enable_human_approval = enable_human_approval
        self.max_iterations = max_iterations
        
        # Build the execution graph
        self.graph_builder = AgentGraphBuilder(tools=self.tools)
        self.graph_builder.enable_human_in_loop(enable_human_approval)
        self.graph_builder.enable_retry_mechanism()
        
        # Compile graph with checkpointing
        self.checkpointer = MemorySaver() if enable_checkpointing else None
        self.app = self.graph_builder.build().compile(checkpointer=self.checkpointer)
        
        logger.info("LangGraphWorker initialized", tools=len(tools), checkpointing=enable_checkpointing)
    
    async def execute(
        self,
        input_message: str,
        session_id: str = "",
        thread_id: Optional[str] = None,
        config: Optional[dict[str, Any]] = None,
    ) -> AgentState:
        """
        Execute an agent task.
        
        Args:
            input_message: Input message to process
            session_id: Session identifier
            thread_id: Thread identifier for checkpointing
            config: Additional configuration
            
        Returns:
            Final agent state after execution
        """
        # Prepare initial state
        initial_state = AgentState(
            messages=[HumanMessage(content=input_message)],
            metadata={
                "session_id": session_id,
                "thread_id": thread_id,
                "started_at": str(__import__("datetime").datetime.utcnow()),
            },
        )
        
        # Configure execution
        exec_config = config or {}
        if thread_id and self.enable_checkpointing:
            exec_config["configurable"] = {"thread_id": thread_id}
        
        logger.info(
            "Executing task",
            session_id=session_id,
            thread_id=thread_id,
            input_length=len(input_message),
        )
        
        # Execute the graph
        try:
            final_state = await self.app.ainvoke(initial_state, config=exec_config)
            
            logger.info(
                "Task completed successfully",
                session_id=session_id,
                visited_nodes=final_state.visited_nodes,
            )
            
            return final_state
            
        except Interrupt as interrupt:
            # Execution was interrupted (e.g., human approval)
            logger.info(
                "Execution interrupted",
                session_id=session_id,
                interrupt_value=interrupt.value,
            )
            raise
            
        except Exception as e:
            logger.error(
                "Task execution failed",
                session_id=session_id,
                error=str(e),
            )
            raise
    
    async def resume(
        self,
        thread_id: str,
        action: Optional[str] = None,
        action_input: Optional[Any] = None,
    ) -> AgentState:
        """
        Resume a paused execution.
        
        Args:
            thread_id: Thread identifier to resume
            action: Action to take (e.g., "approve", "reject")
            action_input: Input for the action
            
        Returns:
            Updated agent state
        """
        logger.info("Resuming execution", thread_id=thread_id, action=action)
        
        # Prepare resume command
        if action:
            # Resume with human action
            config = {"configurable": {"thread_id": thread_id}}
            
            # Stream the resumption
            async for event in self.app.astream(
                {"action": action, "input": action_input},
                config=config,
            ):
                logger.debug("Resume event", event=event)
            
            # Get final state
            state = await self.app.aget_state(config=config)
            return state.value
            
        else:
            # Simple resume without action
            config = {"configurable": {"thread_id": thread_id}}
            state = await self.app.aget_state(config=config)
            return state.value
    
    async def get_state(self, thread_id: str) -> AgentState:
        """Get current state for a thread."""
        config = {"configurable": {"thread_id": thread_id}}
        state = await self.app.aget_state(config=config)
        return state.value
    
    async def add_breakpoint(
        self,
        thread_id: str,
        node_name: str,
        breakpoint_type: str = "before_node",
    ) -> None:
        """Add a breakpoint to the execution."""
        config = {"configurable": {"thread_id": thread_id}}
        state = await self.app.aget_state(config=config)
        
        state_value: AgentState = state.value
        breakpoint = {
            "id": str(uuid4()),
            "type": breakpoint_type,
            "node_name": node_name,
            "is_active": True,
        }
        
        state_value.breakpoints = state_value.breakpoints + [breakpoint]
        
        # Update state
        await self.app.aupdate_state(config, state_value)
        
        logger.info("Breakpoint added", thread_id=thread_id, node_name=node_name)
    
    async def rollback(
        self,
        thread_id: str,
        checkpoint_id: str,
    ) -> AgentState:
        """
        Rollback to a previous checkpoint.
        
        Args:
            thread_id: Thread identifier
            checkpoint_id: Checkpoint to rollback to
            
        Returns:
            State at the checkpoint
        """
        logger.info("Rolling back", thread_id=thread_id, checkpoint_id=checkpoint_id)
        
        # Get the checkpoint
        config = {"configurable": {"thread_id": thread_id}}
        
        # In production, this would load from checkpoint storage
        # For now, we'll just get current state
        state = await self.app.aget_state(config=config)
        
        # Update checkpoint_id to trigger reload
        state_value: AgentState = state.value
        state_value.checkpoint_id = checkpoint_id
        
        logger.info("Rollback completed", thread_id=thread_id)
        
        return state_value
    
    def get_graph_visualization(self) -> str:
        """Get Mermaid diagram of the execution graph."""
        # Generate Mermaid diagram
        mermaid = """
graph TD
    A[planner] --> B[reasoning]
"""
        
        if self.enable_human_approval:
            mermaid += "    B --> C[human_approval]\n"
            mermaid += "    C --> D[tools]\n"
        elif self.tools:
            mermaid += "    B --> D[tools]\n"
        else:
            mermaid += "    B --> E[finalizer]\n"
        
        if self.tools:
            mermaid += "    D --> F[aggregator]\n"
            mermaid += "    F --> E[finalizer]\n"
        
        return mermaid
