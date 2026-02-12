"""Visualization utilities for PocketFlow graphs."""

from typing import Union, Dict, Any, Set, List, Tuple


def to_mermaid(flow_or_node, title: str = "Flow") -> str:
    """
    Generate Mermaid flowchart syntax from a Flow or Node.

    Args:
        flow_or_node: A Flow instance or Node instance
        title: Title for the flowchart

    Returns:
        Mermaid flowchart markdown string
    """
    from pocketflow import Flow, BaseNode

    # Determine starting point
    if isinstance(flow_or_node, Flow):
        start_node = flow_or_node.start_node
        if start_node is None:
            return f"```mermaid\nflowchart TD\n    START[Empty Flow]\n```"
    elif isinstance(flow_or_node, BaseNode):
        start_node = flow_or_node
    else:
        raise TypeError(f"Expected Flow or BaseNode, got {type(flow_or_node)}")

    # Traverse and build graph
    nodes: Dict[int, BaseNode] = {}
    edges: List[Tuple[int, int, str]] = []
    visited: Set[int] = set()

    def traverse(node: BaseNode):
        node_id = id(node)
        if node_id in visited:
            return
        visited.add(node_id)
        nodes[node_id] = node

        # Handle nested flows
        if isinstance(node, Flow) and node.start_node:
            traverse(node.start_node)

        # Process successors
        for action, successor in node.successors.items():
            edges.append((node_id, id(successor), action))
            traverse(successor)

    traverse(start_node)

    # Generate Mermaid syntax
    lines = ["```mermaid", "flowchart TD"]

    # Add nodes
    for node_id, node in nodes.items():
        node_name = _get_node_label(node)
        node_class = node.__class__.__name__
        lines.append(f"    {node_id}[{node_name}<br/><i>{node_class}</i>]")

    # Add edges
    for src_id, dst_id, action in edges:
        if action == "default":
            lines.append(f"    {src_id} --> {dst_id}")
        else:
            lines.append(f"    {src_id} -->|{action}| {dst_id}")

    lines.append("```")
    return "\n".join(lines)


def to_ascii(flow_or_node) -> str:
    """
    Generate simple ASCII representation of a Flow or Node graph.

    Args:
        flow_or_node: A Flow instance or Node instance

    Returns:
        ASCII art string
    """
    from pocketflow import Flow, BaseNode

    # Determine starting point
    if isinstance(flow_or_node, Flow):
        start_node = flow_or_node.start_node
        if start_node is None:
            return "[Empty Flow]"
    elif isinstance(flow_or_node, BaseNode):
        start_node = flow_or_node
    else:
        raise TypeError(f"Expected Flow or BaseNode, got {type(flow_or_node)}")

    # Traverse and build representation
    lines: List[str] = []
    visited: Set[int] = set()

    def traverse(node: BaseNode, indent: int = 0):
        node_id = id(node)
        prefix = "  " * indent
        node_label = _get_node_label(node)

        # Check for cycles
        if node_id in visited:
            lines.append(f"{prefix}[{node_label}] (cycle)")
            return

        visited.add(node_id)
        lines.append(f"{prefix}[{node_label}]")

        # Handle nested flows
        if isinstance(node, Flow) and node.start_node:
            lines.append(f"{prefix}  └─ nested flow:")
            traverse(node.start_node, indent + 2)

        # Process successors
        successors = list(node.successors.items())
        for i, (action, successor) in enumerate(successors):
            is_last = (i == len(successors) - 1)
            connector = "└─" if is_last else "├─"

            if action == "default":
                lines.append(f"{prefix}  {connector}→")
            else:
                lines.append(f"{prefix}  {connector}─[{action}]→")

            traverse(successor, indent + 1)

    traverse(start_node)
    return "\n".join(lines)


def to_dict(flow_or_node) -> Dict[str, Any]:
    """
    Convert a Flow or Node graph to a JSON-serializable dictionary.

    Args:
        flow_or_node: A Flow instance or Node instance

    Returns:
        Dictionary representation of the graph structure
    """
    from pocketflow import Flow, BaseNode

    # Determine starting point
    if isinstance(flow_or_node, Flow):
        start_node = flow_or_node.start_node
        if start_node is None:
            return {"type": "Flow", "start": None, "nodes": [], "edges": []}
        is_flow = True
    elif isinstance(flow_or_node, BaseNode):
        start_node = flow_or_node
        is_flow = False
    else:
        raise TypeError(f"Expected Flow or BaseNode, got {type(flow_or_node)}")

    # Traverse and build structure
    nodes: Dict[int, Dict[str, Any]] = {}
    edges: List[Dict[str, Any]] = []
    visited: Set[int] = set()

    def traverse(node: BaseNode):
        node_id = id(node)
        if node_id in visited:
            return
        visited.add(node_id)

        # Handle nested flows
        if isinstance(node, Flow) and node.start_node:
            # For nested flows, represent the start node but mark it as type Flow
            start_node_id = id(node.start_node)
            flow_data = {
                "id": start_node_id,
                "type": "Flow",
                "label": _get_node_label(node.start_node),
                "nested_start": start_node_id
            }
            nodes[start_node_id] = flow_data
            visited.add(start_node_id)

            # Traverse nested flow contents (except the start which we just added)
            for action, successor in node.start_node.successors.items():
                edges.append({
                    "from": start_node_id,
                    "to": id(successor),
                    "action": action
                })
                traverse(successor)

            # Also traverse the Flow's own successors (nodes after the flow)
            for action, successor in node.successors.items():
                # Find the end node(s) of the nested flow to connect from
                # For simplicity, we'll connect from the start node
                # (In a more complete implementation, we'd find the actual end nodes)
                if isinstance(successor, Flow) and successor.start_node:
                    target_id = id(successor.start_node)
                else:
                    target_id = id(successor)

                edges.append({
                    "from": start_node_id,
                    "to": target_id,
                    "action": action
                })
                traverse(successor)
        else:
            # Regular node
            node_data = {
                "id": node_id,
                "type": node.__class__.__name__,
                "label": _get_node_label(node),
            }
            nodes[node_id] = node_data

            # Process successors
            for action, successor in node.successors.items():
                # If successor is a Flow, connect to its start node instead
                if isinstance(successor, Flow) and successor.start_node:
                    target_id = id(successor.start_node)
                else:
                    target_id = id(successor)

                edges.append({
                    "from": node_id,
                    "to": target_id,
                    "action": action
                })
                traverse(successor)

    traverse(start_node)

    result = {
        "type": "Flow" if is_flow else "Node",
        "start": id(start_node),
        "nodes": list(nodes.values()),
        "edges": edges
    }

    return result


def _get_node_label(node) -> str:
    """Extract a human-readable label for a node."""
    # Try to get a name attribute
    if hasattr(node, 'name') and node.name:
        return node.name

    # Try to get the class name without the base class prefix
    class_name = node.__class__.__name__

    # Use class name as fallback
    return class_name
