# PocketFlow Enhanced

**Visualization, Tracing & Caching extensions for [PocketFlow](https://github.com/The-Pocket/PocketFlow)** — the 100-line minimalist LLM framework.

PocketFlow Enhanced keeps the original 100-line core **untouched** and adds three zero-dependency extension modules that solve the most common pain points when building LLM workflows.

## Why?

PocketFlow is brilliant in its simplicity — 100 lines, zero dependencies, zero bloat. But when you start building real applications, you quickly need:

- **"What does my flow look like?"** → Visualization
- **"Why is this node slow?"** → Tracing
- **"I'm burning API credits on repeated calls"** → Caching

This project adds all three while staying true to PocketFlow's minimalist philosophy.

## Installation

```bash
pip install pocketflow-enhanced
```

Or just copy the files you need — each module is standalone.

## Modules

### 1. Flow Visualization (`pocketflow.visualization`)

Generate Mermaid diagrams from your flow definitions. Perfect for documentation and debugging.

```python
from pocketflow import Node, Flow
from pocketflow.visualization import to_mermaid, to_ascii, to_dict

# Define your flow
class Start(Node):
    def exec(self, _): return "check"
    def post(self, shared, _, __): return "valid" if shared.get("ok") else "invalid"

class Process(Node):
    def exec(self, _): return "done"

class Reject(Node):
    def exec(self, _): return "rejected"

start = Start()
process = Process()
reject = Reject()

start - "valid" >> process
start - "invalid" >> reject

flow = Flow(start=start)

# Generate Mermaid diagram
print(to_mermaid(flow, title="Validation Flow"))
```

Output:
```mermaid
graph TD
    Start -->|valid| Process
    Start -->|invalid| Reject
```

Also supports:
- `to_ascii(flow)` — Terminal-friendly ASCII diagrams
- `to_dict(flow)` — JSON-serializable structure for custom rendering

### 2. Execution Tracing (`pocketflow.tracing`)

Track execution time, retries, and errors for every node in your flow.

```python
from pocketflow import Node, Flow
from pocketflow.tracing import TracedNode, TracedFlow, TracingContext

class FetchData(TracedNode):
    def prep(self, shared): return shared["url"]
    def exec(self, url): return fetch(url)  # your logic here

class Transform(TracedNode):
    def exec(self, data): return process(data)

fetch_node = FetchData()
transform = Transform()
fetch_node >> transform

flow = TracedFlow(start=fetch_node)
shared = {"url": "https://api.example.com"}
flow.run(shared)

# Access traces
traces = shared["__traces__"]
print(traces.summary())    # Formatted table
print(traces.total_time)   # Total execution time
print(traces.slowest_node) # Bottleneck identification
```

### 3. Node Caching (`pocketflow.caching`)

LRU caching with optional TTL for expensive node operations. Saves LLM API costs.

```python
from pocketflow.caching import CachedNode, SharedCache

class LLMCall(CachedNode):
    def __init__(self):
        super().__init__(cache_maxsize=256, cache_ttl=3600)  # 1 hour TTL

    def prep(self, shared): return shared["prompt"]
    def exec(self, prompt): return call_llm(prompt)  # cached!

# Or use SharedCache across nodes
shared = {"__cache__": SharedCache(maxsize=1000)}
```

Features:
- Per-node LRU cache with configurable size
- TTL (time-to-live) expiry support
- Cache statistics (hits, misses, hit rate)
- `SharedCache` for cross-node caching
- `AsyncCachedNode` for async workflows
- `@cached` decorator for quick setup

## Running Tests

```bash
pip install pytest pytest-asyncio
pytest tests/ -v
```

## Architecture

```
pocketflow/
  __init__.py          # Original 100-line core (UNTOUCHED)
  visualization.py     # Mermaid/ASCII/dict flow visualization
  tracing.py           # Execution tracing with timing
  caching.py           # LRU caching with TTL support
tests/
  test_core.py         # Core framework tests
  test_visualization.py
  test_tracing.py
  test_caching.py
```

## Credits

- Original [PocketFlow](https://github.com/The-Pocket/PocketFlow) by [Zachary Huang](https://github.com/The-Pocket) (MIT License)
- Enhanced by [Rlin1027](https://github.com/Rlin1027)

## License

MIT — Same as the original PocketFlow.
