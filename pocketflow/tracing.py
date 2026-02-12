import copy
import time
from dataclasses import dataclass, asdict
from typing import Optional, List, Dict, Any
from . import Node, Flow, BaseNode


@dataclass
class TraceRecord:
    """Record of a single node execution."""
    node_name: str
    node_type: str
    action_result: str
    prep_time: float
    exec_time: float
    post_time: float
    total_time: float
    retries: int
    error: Optional[str]
    timestamp: float


class TracingContext:
    """Context for collecting and analyzing trace records."""

    def __init__(self):
        self.records: List[TraceRecord] = []

    def add(self, record: TraceRecord):
        """Add a trace record."""
        self.records.append(record)

    def summary(self) -> str:
        """Return formatted table summary of traces."""
        if not self.records:
            return "No traces recorded."

        lines = []
        lines.append("=" * 100)
        lines.append(f"{'Node':<20} {'Type':<15} {'Action':<10} {'Prep':<8} {'Exec':<8} {'Post':<8} {'Total':<8} {'Retries':<7} {'Error':<10}")
        lines.append("=" * 100)

        for rec in self.records:
            error_str = (rec.error[:8] + "..") if rec.error and len(rec.error) > 10 else (rec.error or "")
            lines.append(
                f"{rec.node_name:<20} {rec.node_type:<15} {rec.action_result:<10} "
                f"{rec.prep_time:>7.3f}s {rec.exec_time:>7.3f}s {rec.post_time:>7.3f}s "
                f"{rec.total_time:>7.3f}s {rec.retries:>7} {error_str:<10}"
            )

        lines.append("=" * 100)
        lines.append(f"Total time: {self.total_time:.3f}s")
        if self.slowest_node:
            lines.append(f"Slowest node: {self.slowest_node.node_name} ({self.slowest_node.total_time:.3f}s)")
        lines.append("=" * 100)

        return "\n".join(lines)

    def to_json(self) -> List[Dict[str, Any]]:
        """Convert trace records to JSON-serializable format."""
        return [asdict(rec) for rec in self.records]

    @property
    def total_time(self) -> float:
        """Total execution time across all nodes."""
        return sum(rec.total_time for rec in self.records)

    @property
    def slowest_node(self) -> Optional[TraceRecord]:
        """Node with longest execution time."""
        if not self.records:
            return None
        return max(self.records, key=lambda r: r.total_time)


class TracedNode(Node):
    """Node wrapper that records execution traces."""

    def __init__(self, wrapped_node: BaseNode, node_name: Optional[str] = None):
        super().__init__()
        self.wrapped = wrapped_node
        self.node_name = node_name or wrapped_node.__class__.__name__
        # Copy relevant attributes from wrapped node
        if hasattr(wrapped_node, 'max_retries'):
            self.max_retries = wrapped_node.max_retries
        if hasattr(wrapped_node, 'wait'):
            self.wait = wrapped_node.wait
        self.params = wrapped_node.params
        # Share successors dict with wrapped node (not a copy)
        self.successors = wrapped_node.successors

    def prep(self, shared):
        """Delegate to wrapped node."""
        return self.wrapped.prep(shared)

    def exec(self, prep_res):
        """Delegate to wrapped node."""
        return self.wrapped.exec(prep_res)

    def post(self, shared, prep_res, exec_res):
        """Delegate to wrapped node, normalizing action for flow routing."""
        action = self.wrapped.post(shared, prep_res, exec_res)
        # If the action doesn't exist in successors and there's a default, use None to trigger default
        if action is not None and action not in self.successors and "default" in self.successors:
            return None
        return action

    def exec_fallback(self, prep_res, exc):
        """Delegate to wrapped node."""
        if hasattr(self.wrapped, 'exec_fallback'):
            return self.wrapped.exec_fallback(prep_res, exc)
        raise exc

    def _run(self, shared):
        """Override to add timing and tracing."""
        # Initialize tracing context if not present
        if "__traces__" not in shared:
            shared["__traces__"] = TracingContext()

        trace_ctx = shared["__traces__"]

        # Track times
        start_time = time.time()
        prep_start = time.time()
        error = None
        action_result = None
        retries = 0

        try:
            # Prep phase
            prep_res = self.prep(shared)
            prep_time = time.time() - prep_start

            # Exec phase with retry tracking
            exec_start = time.time()
            if hasattr(self, 'max_retries'):
                # Track retries by wrapping _exec
                for self.cur_retry in range(self.max_retries):
                    try:
                        exec_res = self.exec(prep_res)
                        retries = self.cur_retry
                        break
                    except Exception as e:
                        retries = self.cur_retry + 1
                        if self.cur_retry == self.max_retries - 1:
                            exec_res = self.exec_fallback(prep_res, e)
                        elif self.wait > 0:
                            time.sleep(self.wait)
            else:
                exec_res = self.exec(prep_res)

            exec_time = time.time() - exec_start

            # Post phase
            post_start = time.time()
            action_result = self.post(shared, prep_res, exec_res)
            post_time = time.time() - post_start

        except Exception as e:
            # Record error
            error = str(e)
            prep_time = time.time() - prep_start if 'prep_time' not in locals() else prep_time
            exec_time = time.time() - exec_start if 'exec_start' in locals() else 0
            post_time = 0
            action_result = "ERROR"
            raise

        finally:
            total_time = time.time() - start_time

            # Create trace record
            record = TraceRecord(
                node_name=self.node_name,
                node_type=self.wrapped.__class__.__name__,
                action_result=str(action_result) if action_result is not None else "None",
                prep_time=prep_time,
                exec_time=exec_time,
                post_time=post_time,
                total_time=total_time,
                retries=retries,
                error=error,
                timestamp=start_time
            )

            trace_ctx.add(record)

        return action_result


class TracedFlow(Flow):
    """Flow that automatically traces all node executions."""

    def __init__(self, start=None, node_name: Optional[str] = None):
        # Wrap the entire node graph with tracing before passing to Flow.__init__
        wrapped_start = self._wrap_graph(start) if start else None
        super().__init__(wrapped_start)
        self.node_name = node_name or "TracedFlow"
        self._node_counter = {}

    def _wrap_graph(self, node: BaseNode) -> BaseNode:
        """Recursively wrap all nodes in the graph with tracing."""
        if node is None:
            return None

        # Track visited nodes to avoid infinite loops
        if not hasattr(self, '_visited'):
            self._visited = {}

        # Use id to track actual object instances
        node_id = id(node)
        if node_id in self._visited:
            return self._visited[node_id]

        # Don't wrap flows or already traced nodes
        if isinstance(node, (TracedNode, Flow)):
            self._visited[node_id] = node
            return node

        # Generate unique name
        node_type = node.__class__.__name__
        if not hasattr(self, '_node_counter'):
            self._node_counter = {}
        self._node_counter[node_type] = self._node_counter.get(node_type, 0) + 1
        node_name = f"{node_type}_{self._node_counter[node_type]}"

        # Wrap this node
        wrapped = TracedNode(node, node_name)
        self._visited[node_id] = wrapped

        # Recursively wrap successors and update in place
        # Note: wrapped.successors is a reference to node.successors, so updating
        # wrapped.successors also updates node.successors (they share the same dict)
        for action in list(wrapped.successors.keys()):
            successor = wrapped.successors[action]
            wrapped_successor = self._wrap_graph(successor)
            wrapped.successors[action] = wrapped_successor

        return wrapped

    def _run(self, shared):
        """Override to initialize tracing context."""
        if "__traces__" not in shared:
            shared["__traces__"] = TracingContext()
        return super()._run(shared)


def trace(node_or_flow):
    """Decorator/wrapper to add tracing to any node or flow.

    Usage:
        traced_node = trace(my_node)
        traced_flow = trace(my_flow)

    Or as a decorator:
        @trace
        class MyNode(Node):
            ...
    """
    if isinstance(node_or_flow, type):
        # Used as a decorator on a class
        original_init = node_or_flow.__init__

        def traced_init(self, *args, **kwargs):
            original_init(self, *args, **kwargs)
            # Store original for wrapping later
            self.__traced_class__ = True

        node_or_flow.__init__ = traced_init
        return node_or_flow

    elif isinstance(node_or_flow, Flow):
        # Wrap flow instance
        return TracedFlow(node_or_flow.start_node, node_name=node_or_flow.__class__.__name__)

    elif isinstance(node_or_flow, BaseNode):
        # Wrap node instance
        return TracedNode(node_or_flow, node_name=node_or_flow.__class__.__name__)

    else:
        raise TypeError(f"trace() requires a Node, Flow, or node/flow class, got {type(node_or_flow)}")
