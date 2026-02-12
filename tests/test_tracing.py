import pytest
import time
from pocketflow import Node, Flow
from pocketflow.tracing import TracedNode, TracedFlow, TracingContext, TraceRecord, trace


class SimpleNode(Node):
    """Node that just passes through."""

    def exec(self, prep_res):
        time.sleep(0.01)  # Small delay for timing tests
        return "executed"

    def post(self, shared, prep_res, exec_res):
        return "done"


class PrepNode(Node):
    """Node with prep logic."""

    def prep(self, shared):
        time.sleep(0.01)
        return {"prepared": True}

    def exec(self, prep_res):
        return prep_res

    def post(self, shared, prep_res, exec_res):
        return "prepared_done"


class ErrorNode(Node):
    """Node that raises an error."""

    def exec(self, prep_res):
        raise ValueError("Test error")


class RetryNode(Node):
    """Node that fails then succeeds on retry."""

    def __init__(self, fail_count=2):
        super().__init__(max_retries=3, wait=0.01)
        self.fail_count = fail_count
        self.attempt = 0

    def exec(self, prep_res):
        self.attempt += 1
        if self.attempt < self.fail_count:
            raise ValueError(f"Attempt {self.attempt} failed")
        return "success"

    def post(self, shared, prep_res, exec_res):
        return "retry_done"


class ConditionalNode(Node):
    """Node that returns different actions."""

    def __init__(self, action="next"):
        super().__init__()
        self.action = action

    def exec(self, prep_res):
        return self.action

    def post(self, shared, prep_res, exec_res):
        return exec_res


def test_trace_simple_node():
    """Test tracing a simple node execution."""
    node = SimpleNode()
    traced = TracedNode(node, "TestNode")

    shared = {}
    result = traced._run(shared)

    assert result == "done"
    assert "__traces__" in shared
    traces = shared["__traces__"]
    assert isinstance(traces, TracingContext)
    assert len(traces.records) == 1

    record = traces.records[0]
    assert record.node_name == "TestNode"
    assert record.node_type == "SimpleNode"
    assert record.action_result == "done"
    assert record.error is None
    assert record.retries == 0


def test_trace_timing_accuracy():
    """Test that timing measurements are roughly accurate."""
    node = SimpleNode()
    traced = TracedNode(node, "TimingNode")

    shared = {}
    start = time.time()
    traced._run(shared)
    elapsed = time.time() - start

    traces = shared["__traces__"]
    record = traces.records[0]

    # Total time should be close to actual elapsed time (within 10ms tolerance)
    assert abs(record.total_time - elapsed) < 0.01

    # Exec time should be at least 0.01s (the sleep duration)
    assert record.exec_time >= 0.009  # Small margin for timing precision

    # Prep and post should be minimal but non-zero
    assert record.prep_time >= 0
    assert record.post_time >= 0


def test_trace_error():
    """Test tracing when node raises an error."""
    node = ErrorNode()
    traced = TracedNode(node, "ErrorNode")

    shared = {}
    with pytest.raises(ValueError, match="Test error"):
        traced._run(shared)

    traces = shared["__traces__"]
    assert len(traces.records) == 1

    record = traces.records[0]
    assert record.node_name == "ErrorNode"
    assert record.error == "Test error"
    assert record.action_result == "ERROR"


def test_trace_retry_counting():
    """Test that retries are correctly counted."""
    node = RetryNode(fail_count=2)
    traced = TracedNode(node, "RetryNode")

    shared = {}
    result = traced._run(shared)

    assert result == "retry_done"

    traces = shared["__traces__"]
    record = traces.records[0]

    # Should have retried once (attempt 0 failed, attempt 1 succeeded)
    assert record.retries == 1
    assert record.error is None


def test_trace_max_retries():
    """Test that max retries are tracked."""
    node = RetryNode(fail_count=4)  # Will exhaust retries
    traced = TracedNode(node, "MaxRetryNode")

    shared = {}
    with pytest.raises(ValueError):
        traced._run(shared)

    traces = shared["__traces__"]
    record = traces.records[0]

    # Should have attempted 3 times (max_retries=3)
    assert record.retries == 3
    assert record.error is not None


def test_tracing_context_summary():
    """Test TracingContext summary formatting."""
    ctx = TracingContext()

    # Add some records
    ctx.add(TraceRecord(
        node_name="Node1",
        node_type="SimpleNode",
        action_result="done",
        prep_time=0.01,
        exec_time=0.05,
        post_time=0.01,
        total_time=0.07,
        retries=0,
        error=None,
        timestamp=time.time()
    ))

    ctx.add(TraceRecord(
        node_name="Node2",
        node_type="ErrorNode",
        action_result="ERROR",
        prep_time=0.005,
        exec_time=0.002,
        post_time=0.0,
        total_time=0.007,
        retries=2,
        error="Test error message",
        timestamp=time.time()
    ))

    summary = ctx.summary()

    # Check summary contains key information
    assert "Node1" in summary
    assert "Node2" in summary
    assert "SimpleNode" in summary
    assert "ErrorNode" in summary
    assert "Total time: 0.077s" in summary
    assert "Slowest node: Node1" in summary


def test_tracing_context_to_json():
    """Test TracingContext JSON serialization."""
    ctx = TracingContext()

    ctx.add(TraceRecord(
        node_name="Node1",
        node_type="SimpleNode",
        action_result="done",
        prep_time=0.01,
        exec_time=0.05,
        post_time=0.01,
        total_time=0.07,
        retries=0,
        error=None,
        timestamp=12345.67
    ))

    json_data = ctx.to_json()

    assert len(json_data) == 1
    assert json_data[0]["node_name"] == "Node1"
    assert json_data[0]["node_type"] == "SimpleNode"
    assert json_data[0]["total_time"] == 0.07
    assert json_data[0]["retries"] == 0
    assert json_data[0]["error"] is None


def test_tracing_context_properties():
    """Test TracingContext computed properties."""
    ctx = TracingContext()

    # Empty context
    assert ctx.total_time == 0
    assert ctx.slowest_node is None

    # Add records
    ctx.add(TraceRecord(
        node_name="Fast",
        node_type="Node",
        action_result="done",
        prep_time=0.01,
        exec_time=0.01,
        post_time=0.01,
        total_time=0.03,
        retries=0,
        error=None,
        timestamp=time.time()
    ))

    ctx.add(TraceRecord(
        node_name="Slow",
        node_type="Node",
        action_result="done",
        prep_time=0.05,
        exec_time=0.1,
        post_time=0.02,
        total_time=0.17,
        retries=0,
        error=None,
        timestamp=time.time()
    ))

    assert ctx.total_time == 0.20
    assert ctx.slowest_node.node_name == "Slow"
    assert ctx.slowest_node.total_time == 0.17


def test_traced_flow():
    """Test tracing a simple flow."""
    node1 = SimpleNode()
    node2 = PrepNode()
    node1.next(node2)

    flow = TracedFlow(start=node1)

    shared = {}
    result = flow._run(shared)

    assert "__traces__" in shared
    traces = shared["__traces__"]

    # Should have 2 trace records (one for each node)
    assert len(traces.records) == 2

    # Check both nodes were traced
    node_names = [r.node_name for r in traces.records]
    assert "SimpleNode_1" in node_names
    assert "PrepNode_1" in node_names


def test_traced_flow_with_conditionals():
    """Test tracing a flow with conditional paths."""
    node1 = ConditionalNode("branch_a")
    node2 = SimpleNode()
    node3 = PrepNode()

    node1.next(node2, "branch_a")
    node1.next(node3, "branch_b")

    flow = TracedFlow(start=node1)

    shared = {}
    flow._run(shared)

    traces = shared["__traces__"]

    # Should have 2 nodes (node1 + node2, not node3)
    assert len(traces.records) == 2

    # Check node1 returned "branch_a"
    assert traces.records[0].action_result == "branch_a"


def test_trace_wrapper_on_node():
    """Test trace() wrapper function on a node."""
    node = SimpleNode()
    traced = trace(node)

    assert isinstance(traced, TracedNode)

    shared = {}
    traced._run(shared)

    assert "__traces__" in shared
    assert len(shared["__traces__"].records) == 1


def test_trace_wrapper_on_flow():
    """Test trace() wrapper function on a flow."""
    node1 = SimpleNode()
    node2 = PrepNode()
    node1.next(node2)

    flow = Flow(start=node1)
    traced_flow = trace(flow)

    assert isinstance(traced_flow, TracedFlow)

    shared = {}
    traced_flow._run(shared)

    assert "__traces__" in shared
    traces = shared["__traces__"]
    assert len(traces.records) == 2


def test_trace_decorator_on_class():
    """Test trace() as a decorator on a node class."""

    @trace
    class DecoratedNode(Node):
        def exec(self, prep_res):
            return "decorated"

        def post(self, shared, prep_res, exec_res):
            return "decorated_done"

    node = DecoratedNode()
    assert hasattr(node, "__traced_class__")


def test_traced_flow_multiple_runs():
    """Test that multiple flow runs accumulate traces."""
    node = SimpleNode()
    flow = TracedFlow(start=node)

    shared = {}

    # First run
    flow._run(shared)
    assert len(shared["__traces__"].records) == 1

    # Second run (should add to existing traces)
    flow._run(shared)
    assert len(shared["__traces__"].records) == 2


def test_empty_tracing_context():
    """Test empty TracingContext behavior."""
    ctx = TracingContext()

    summary = ctx.summary()
    assert summary == "No traces recorded."

    assert ctx.to_json() == []
    assert ctx.total_time == 0
    assert ctx.slowest_node is None


def test_traced_node_preserves_attributes():
    """Test that TracedNode preserves wrapped node attributes."""
    node = RetryNode(fail_count=1)
    node.custom_attr = "test_value"

    traced = TracedNode(node, "PreserveNode")

    assert traced.max_retries == 3
    assert traced.wait == 0.01

    # Successors should be preserved
    next_node = SimpleNode()
    node.next(next_node)
    assert "default" in traced.successors


def test_trace_with_prep_data():
    """Test tracing node with prep data flow."""
    node = PrepNode()
    traced = TracedNode(node, "PrepDataNode")

    shared = {}
    result = traced._run(shared)

    assert result == "prepared_done"

    record = shared["__traces__"].records[0]
    assert record.prep_time > 0
    assert record.node_type == "PrepNode"
