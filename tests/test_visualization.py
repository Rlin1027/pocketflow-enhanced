"""Tests for PocketFlow visualization module."""

import pytest
from pocketflow import Node, Flow, BatchNode, AsyncNode, AsyncFlow


class NamedNode(Node):
    """Node with a name for testing."""
    def __init__(self, name, **kwargs):
        super().__init__(**kwargs)
        self.name = name

    def exec(self, prep_res):
        return "default"


class ConditionalNode(Node):
    """Node that returns different actions."""
    def __init__(self, name, **kwargs):
        super().__init__(**kwargs)
        self.name = name

    def exec(self, prep_res):
        return prep_res.get("action", "default")


def test_single_node_mermaid():
    """Test Mermaid output for a single node."""
    from pocketflow.visualization import to_mermaid

    node = NamedNode("TestNode")
    result = to_mermaid(node)

    assert "```mermaid" in result
    assert "flowchart TD" in result
    assert "TestNode" in result
    assert "NamedNode" in result
    assert "```" in result


def test_single_node_ascii():
    """Test ASCII output for a single node."""
    from pocketflow.visualization import to_ascii

    node = NamedNode("TestNode")
    result = to_ascii(node)

    assert "[TestNode]" in result


def test_single_node_dict():
    """Test dict output for a single node."""
    from pocketflow.visualization import to_dict

    node = NamedNode("TestNode")
    result = to_dict(node)

    assert result["type"] == "Node"
    assert result["start"] == id(node)
    assert len(result["nodes"]) == 1
    assert result["nodes"][0]["label"] == "TestNode"
    assert result["nodes"][0]["type"] == "NamedNode"
    assert len(result["edges"]) == 0


def test_linear_flow_mermaid():
    """Test Mermaid output for linear flow A >> B >> C."""
    from pocketflow.visualization import to_mermaid

    a = NamedNode("A")
    b = NamedNode("B")
    c = NamedNode("C")
    a >> b >> c

    flow = Flow(start=a)
    result = to_mermaid(flow)

    assert "A" in result
    assert "B" in result
    assert "C" in result
    assert "-->" in result
    assert result.count("-->") == 2


def test_linear_flow_ascii():
    """Test ASCII output for linear flow A >> B >> C."""
    from pocketflow.visualization import to_ascii

    a = NamedNode("A")
    b = NamedNode("B")
    c = NamedNode("C")
    a >> b >> c

    flow = Flow(start=a)
    result = to_ascii(flow)

    assert "[A]" in result
    assert "[B]" in result
    assert "[C]" in result
    assert "→" in result


def test_linear_flow_dict():
    """Test dict output for linear flow A >> B >> C."""
    from pocketflow.visualization import to_dict

    a = NamedNode("A")
    b = NamedNode("B")
    c = NamedNode("C")
    a >> b >> c

    flow = Flow(start=a)
    result = to_dict(flow)

    assert result["type"] == "Flow"
    assert len(result["nodes"]) == 3
    assert len(result["edges"]) == 2

    # Verify edge connections
    edge_pairs = [(e["from"], e["to"]) for e in result["edges"]]
    assert (id(a), id(b)) in edge_pairs
    assert (id(b), id(c)) in edge_pairs


def test_conditional_branching_mermaid():
    """Test Mermaid output for conditional branching."""
    from pocketflow.visualization import to_mermaid

    a = ConditionalNode("A")
    b = NamedNode("B")
    c = NamedNode("C")

    a - "yes" >> b
    a - "no" >> c

    flow = Flow(start=a)
    result = to_mermaid(flow)

    assert "A" in result
    assert "B" in result
    assert "C" in result
    assert "|yes|" in result
    assert "|no|" in result


def test_conditional_branching_ascii():
    """Test ASCII output for conditional branching."""
    from pocketflow.visualization import to_ascii

    a = ConditionalNode("A")
    b = NamedNode("B")
    c = NamedNode("C")

    a - "yes" >> b
    a - "no" >> c

    flow = Flow(start=a)
    result = to_ascii(flow)

    assert "[A]" in result
    assert "[B]" in result
    assert "[C]" in result
    assert "[yes]" in result
    assert "[no]" in result


def test_conditional_branching_dict():
    """Test dict output for conditional branching."""
    from pocketflow.visualization import to_dict

    a = ConditionalNode("A")
    b = NamedNode("B")
    c = NamedNode("C")

    a - "yes" >> b
    a - "no" >> c

    flow = Flow(start=a)
    result = to_dict(flow)

    assert len(result["nodes"]) == 3
    assert len(result["edges"]) == 2

    # Verify actions
    actions = [e["action"] for e in result["edges"]]
    assert "yes" in actions
    assert "no" in actions


def test_cycle_detection_mermaid():
    """Test cycle handling in Mermaid output."""
    from pocketflow.visualization import to_mermaid

    a = NamedNode("A")
    b = NamedNode("B")
    a >> b
    b >> a  # Create cycle

    flow = Flow(start=a)
    result = to_mermaid(flow)

    # Should handle cycle without infinite loop
    assert "A" in result
    assert "B" in result
    assert result.count(str(id(a))) >= 1
    assert result.count(str(id(b))) >= 1


def test_cycle_detection_ascii():
    """Test cycle handling in ASCII output."""
    from pocketflow.visualization import to_ascii

    a = NamedNode("A")
    b = NamedNode("B")
    a >> b
    b >> a  # Create cycle

    flow = Flow(start=a)
    result = to_ascii(flow)

    # Should detect and mark cycle
    assert "[A]" in result
    assert "[B]" in result
    assert "(cycle)" in result


def test_cycle_detection_dict():
    """Test cycle handling in dict output."""
    from pocketflow.visualization import to_dict

    a = NamedNode("A")
    b = NamedNode("B")
    a >> b
    b >> a  # Create cycle

    flow = Flow(start=a)
    result = to_dict(flow)

    # Should include both nodes but visit each only once
    assert len(result["nodes"]) == 2
    # Two edges: a->b and b->a
    assert len(result["edges"]) == 2


def test_nested_flow_mermaid():
    """Test Mermaid output for nested flows."""
    from pocketflow.visualization import to_mermaid

    # Inner flow
    inner_a = NamedNode("InnerA")
    inner_b = NamedNode("InnerB")
    inner_a >> inner_b
    inner_flow = Flow(start=inner_a)

    # Outer flow
    outer_a = NamedNode("OuterA")
    outer_b = NamedNode("OuterB")
    outer_a >> inner_flow >> outer_b

    outer_flow = Flow(start=outer_a)
    result = to_mermaid(outer_flow)

    assert "OuterA" in result
    assert "OuterB" in result
    assert "InnerA" in result
    assert "InnerB" in result


def test_nested_flow_ascii():
    """Test ASCII output for nested flows."""
    from pocketflow.visualization import to_ascii

    # Inner flow
    inner_a = NamedNode("InnerA")
    inner_b = NamedNode("InnerB")
    inner_a >> inner_b
    inner_flow = Flow(start=inner_a)

    # Outer flow
    outer_a = NamedNode("OuterA")
    outer_b = NamedNode("OuterB")
    outer_a >> inner_flow >> outer_b

    outer_flow = Flow(start=outer_a)
    result = to_ascii(outer_flow)

    assert "[OuterA]" in result
    assert "[OuterB]" in result
    assert "[InnerA]" in result
    assert "[InnerB]" in result
    assert "nested flow" in result


def test_nested_flow_dict():
    """Test dict output for nested flows."""
    from pocketflow.visualization import to_dict

    # Inner flow
    inner_a = NamedNode("InnerA")
    inner_b = NamedNode("InnerB")
    inner_a >> inner_b
    inner_flow = Flow(start=inner_a)

    # Outer flow
    outer_a = NamedNode("OuterA")
    outer_b = NamedNode("OuterB")
    outer_a >> inner_flow >> outer_b

    outer_flow = Flow(start=outer_a)
    result = to_dict(outer_flow)

    # Should include all nodes
    assert len(result["nodes"]) == 4

    # Find the nested flow node
    flow_nodes = [n for n in result["nodes"] if n["type"] == "Flow"]
    assert len(flow_nodes) == 1
    assert "nested_start" in flow_nodes[0]


def test_empty_flow_mermaid():
    """Test Mermaid output for empty flow."""
    from pocketflow.visualization import to_mermaid

    flow = Flow()
    result = to_mermaid(flow)

    assert "Empty Flow" in result


def test_empty_flow_ascii():
    """Test ASCII output for empty flow."""
    from pocketflow.visualization import to_ascii

    flow = Flow()
    result = to_ascii(flow)

    assert "Empty Flow" in result


def test_empty_flow_dict():
    """Test dict output for empty flow."""
    from pocketflow.visualization import to_dict

    flow = Flow()
    result = to_dict(flow)

    assert result["type"] == "Flow"
    assert result["start"] is None
    assert len(result["nodes"]) == 0
    assert len(result["edges"]) == 0


def test_complex_graph_mermaid():
    """Test Mermaid output for complex graph with multiple patterns."""
    from pocketflow.visualization import to_mermaid

    # Create a diamond pattern
    a = ConditionalNode("Start")
    b = NamedNode("PathB")
    c = NamedNode("PathC")
    d = NamedNode("End")

    a - "left" >> b >> d
    a - "right" >> c >> d

    flow = Flow(start=a)
    result = to_mermaid(flow)

    assert "Start" in result
    assert "PathB" in result
    assert "PathC" in result
    assert "End" in result
    assert "|left|" in result
    assert "|right|" in result


def test_complex_graph_ascii():
    """Test ASCII output for complex graph with multiple patterns."""
    from pocketflow.visualization import to_ascii

    # Create a diamond pattern
    a = ConditionalNode("Start")
    b = NamedNode("PathB")
    c = NamedNode("PathC")
    d = NamedNode("End")

    a - "left" >> b >> d
    a - "right" >> c >> d

    flow = Flow(start=a)
    result = to_ascii(flow)

    assert "[Start]" in result
    assert "[PathB]" in result
    assert "[PathC]" in result
    assert "[End]" in result
    assert "[left]" in result
    assert "[right]" in result


def test_complex_graph_dict():
    """Test dict output for complex graph with multiple patterns."""
    from pocketflow.visualization import to_dict

    # Create a diamond pattern
    a = ConditionalNode("Start")
    b = NamedNode("PathB")
    c = NamedNode("PathC")
    d = NamedNode("End")

    a - "left" >> b >> d
    a - "right" >> c >> d

    flow = Flow(start=a)
    result = to_dict(flow)

    assert len(result["nodes"]) == 4
    assert len(result["edges"]) == 4  # a->b, a->c, b->d, c->d


def test_batch_node_types():
    """Test visualization handles different node types."""
    from pocketflow.visualization import to_dict

    batch_node = BatchNode()
    batch_node.name = "BatchProcess"

    result = to_dict(batch_node)

    assert result["nodes"][0]["type"] == "BatchNode"
    assert result["nodes"][0]["label"] == "BatchProcess"


def test_async_node_types():
    """Test visualization handles async node types."""
    from pocketflow.visualization import to_dict

    async_node = AsyncNode()
    async_node.name = "AsyncProcess"

    result = to_dict(async_node)

    assert result["nodes"][0]["type"] == "AsyncNode"
    assert result["nodes"][0]["label"] == "AsyncProcess"


def test_invalid_input_type():
    """Test that invalid input types raise appropriate errors."""
    from pocketflow.visualization import to_mermaid, to_ascii, to_dict

    with pytest.raises(TypeError):
        to_mermaid("not a node or flow")

    with pytest.raises(TypeError):
        to_ascii(42)

    with pytest.raises(TypeError):
        to_dict([])


def test_node_without_name():
    """Test visualization of nodes without name attribute."""
    from pocketflow.visualization import to_dict

    node = Node()
    result = to_dict(node)

    # Should fall back to class name
    assert result["nodes"][0]["label"] == "Node"
    assert result["nodes"][0]["type"] == "Node"
