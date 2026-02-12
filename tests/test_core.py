"""Comprehensive tests for PocketFlow core functionality."""
import pytest
import asyncio
import time
import warnings
from pocketflow import (
    BaseNode, Node, BatchNode, Flow, BatchFlow,
    AsyncNode, AsyncBatchNode, AsyncParallelBatchNode,
    AsyncFlow, AsyncBatchFlow, AsyncParallelBatchFlow
)


# =============================================================================
# 1. BaseNode Basics
# =============================================================================

class TestBaseNode:
    """Tests for BaseNode lifecycle and chaining."""

    def test_lifecycle_execution_order(self, shared_state):
        """Test prep -> exec -> post lifecycle."""
        class LifecycleNode(BaseNode):
            def prep(self, shared):
                shared_state["execution_log"].append("prep")
                return "prep_result"

            def exec(self, prep_res):
                shared_state["execution_log"].append(f"exec({prep_res})")
                return "exec_result"

            def post(self, shared, prep_res, exec_res):
                shared_state["execution_log"].append(f"post({prep_res},{exec_res})")
                return "final"

        node = LifecycleNode()
        result = node.run(shared_state)

        assert shared_state["execution_log"] == [
            "prep",
            "exec(prep_result)",
            "post(prep_result,exec_result)"
        ]
        assert result == "final"

    def test_successor_registration_with_next(self):
        """Test successor registration using next() method."""
        node1 = BaseNode()
        node2 = BaseNode()
        node3 = BaseNode()

        node1.next(node2)
        node1.next(node3, "error")

        assert node1.successors["default"] is node2
        assert node1.successors["error"] is node3

    def test_rshift_operator_chaining(self):
        """Test >> operator for chaining nodes."""
        node1 = BaseNode()
        node2 = BaseNode()
        node3 = BaseNode()

        node1 >> node2 >> node3

        assert node1.successors["default"] is node2
        assert node2.successors["default"] is node3

    def test_conditional_transition_operator(self):
        """Test - "action" >> operator for conditional transitions."""
        node1 = BaseNode()
        node2 = BaseNode()
        node3 = BaseNode()

        node1 - "success" >> node2
        node1 - "error" >> node3

        assert node1.successors["success"] is node2
        assert node1.successors["error"] is node3

    def test_warning_when_running_node_with_successors(self):
        """Test warning is raised when running a node that has successors."""
        node1 = BaseNode()
        node2 = BaseNode()
        node1 >> node2

        with pytest.warns(UserWarning, match="Node won't run successors. Use Flow."):
            node1.run({})

    def test_overwriting_successor_warning(self):
        """Test warning when overwriting an existing successor action."""
        node1 = BaseNode()
        node2 = BaseNode()
        node3 = BaseNode()

        node1.next(node2, "default")

        with pytest.warns(UserWarning, match="Overwriting successor for action 'default'"):
            node1.next(node3, "default")

        assert node1.successors["default"] is node3

    def test_set_params(self):
        """Test parameter setting on nodes."""
        node = BaseNode()
        params = {"key": "value", "num": 42}
        node.set_params(params)

        assert node.params == params


# =============================================================================
# 2. Node Retry Logic
# =============================================================================

class TestNodeRetry:
    """Tests for Node retry and fallback behavior."""

    def test_successful_execution_no_retry(self, shared_state):
        """Test node executes successfully without retries."""
        class SuccessNode(Node):
            def exec(self, prep_res):
                shared_state["execution_log"].append("exec")
                return "success"

        node = SuccessNode(max_retries=3)
        result = node.run(shared_state)

        assert result == "success"
        assert shared_state["execution_log"] == ["exec"]

    def test_retry_on_failure(self, shared_state):
        """Test node retries on failure before succeeding."""
        class RetryNode(Node):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.attempt = 0

            def exec(self, prep_res):
                self.attempt += 1
                shared_state["execution_log"].append(f"attempt_{self.attempt}")
                if self.attempt < 3:
                    raise ValueError(f"Attempt {self.attempt} failed")
                return "success"

        node = RetryNode(max_retries=3)
        result = node.run(shared_state)

        assert result == "success"
        assert shared_state["execution_log"] == ["attempt_1", "attempt_2", "attempt_3"]

    def test_exec_fallback_after_max_retries(self, shared_state):
        """Test exec_fallback is called after exhausting retries."""
        class FallbackNode(Node):
            def exec(self, prep_res):
                shared_state["execution_log"].append("exec")
                raise ValueError("Always fails")

            def exec_fallback(self, prep_res, exc):
                shared_state["execution_log"].append(f"fallback({exc})")
                return "fallback_result"

        node = FallbackNode(max_retries=2)
        result = node.run(shared_state)

        assert result == "fallback_result"
        assert shared_state["execution_log"] == ["exec", "exec", "fallback(Always fails)"]

    def test_wait_between_retries(self, shared_state):
        """Test wait time between retry attempts."""
        class WaitRetryNode(Node):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.attempt = 0

            def exec(self, prep_res):
                self.attempt += 1
                shared_state["execution_log"].append(("attempt", self.attempt, time.time()))
                if self.attempt < 2:
                    raise ValueError("Retry")
                return "success"

        node = WaitRetryNode(max_retries=2, wait=0.1)
        start = time.time()
        node.run(shared_state)
        elapsed = time.time() - start

        assert len(shared_state["execution_log"]) == 2
        # Should have waited at least 0.1 seconds between attempts
        assert elapsed >= 0.1

    def test_max_retries_default_behavior(self, shared_state):
        """Test default max_retries=1 means no retry."""
        class FailNode(Node):
            def exec(self, prep_res):
                shared_state["execution_log"].append("exec")
                raise ValueError("Fails")

            def exec_fallback(self, prep_res, exc):
                shared_state["execution_log"].append("fallback")
                return "handled"

        node = FailNode()  # max_retries=1 by default
        result = node.run(shared_state)

        assert shared_state["execution_log"] == ["exec", "fallback"]
        assert result == "handled"


# =============================================================================
# 3. BatchNode
# =============================================================================

class TestBatchNode:
    """Tests for BatchNode processing."""

    def test_process_list_of_items(self, shared_state):
        """Test BatchNode processes each item in a list."""
        class ProcessBatchNode(BatchNode):
            def exec(self, item):
                shared_state["execution_log"].append(item)
                return item * 2

        node = ProcessBatchNode()
        result = node.run(shared_state)
        result = node._exec([1, 2, 3])

        assert shared_state["execution_log"] == [1, 2, 3]
        assert result == [2, 4, 6]

    def test_empty_list(self):
        """Test BatchNode handles empty list."""
        class EmptyBatchNode(BatchNode):
            def exec(self, item):
                return item

        node = EmptyBatchNode()
        result = node._exec([])

        assert result == []

    def test_none_items(self):
        """Test BatchNode handles None items parameter."""
        class NoneBatchNode(BatchNode):
            def exec(self, item):
                return item

        node = NoneBatchNode()
        result = node._exec(None)

        assert result == []

    def test_retry_within_batch_items(self, shared_state):
        """Test retry logic applies to individual batch items."""
        class RetryBatchNode(BatchNode):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.attempts = {}

            def exec(self, item):
                self.attempts[item] = self.attempts.get(item, 0) + 1
                shared_state["execution_log"].append(f"item_{item}_attempt_{self.attempts[item]}")

                if item == 2 and self.attempts[item] < 2:
                    raise ValueError(f"Item {item} retry")
                return item * 10

        node = RetryBatchNode(max_retries=2)
        result = node._exec([1, 2, 3])

        assert result == [10, 20, 30]
        assert "item_2_attempt_2" in shared_state["execution_log"]


# =============================================================================
# 4. Flow
# =============================================================================

class TestFlow:
    """Tests for Flow orchestration."""

    def test_simple_linear_flow(self, shared_state):
        """Test simple linear flow A >> B >> C.

        Note: With >>, successors are registered under "default". Since
        BaseNode.post() returns exec_res as the transition action, nodes
        in a linear chain must return None so it resolves to "default".
        """
        class NodeA(BaseNode):
            def exec(self, prep_res):
                shared_state["execution_log"].append("A")
                return None  # None -> "default" transition

        class NodeB(BaseNode):
            def exec(self, prep_res):
                shared_state["execution_log"].append("B")
                return None

        class NodeC(BaseNode):
            def exec(self, prep_res):
                shared_state["execution_log"].append("C")
                return "C_done"  # Last node, no successor needed

        a = NodeA()
        b = NodeB()
        c = NodeC()

        a >> b >> c

        flow = Flow(start=a)
        result = flow.run(shared_state)

        assert shared_state["execution_log"] == ["A", "B", "C"]
        assert result == "C_done"

    def test_conditional_branching(self, shared_state):
        """Test flow with conditional branching."""
        class DecisionNode(BaseNode):
            def exec(self, prep_res):
                shared_state["execution_log"].append("decision")
                return "success"  # Return action name

        class SuccessNode(BaseNode):
            def exec(self, prep_res):
                shared_state["execution_log"].append("success_path")
                return "done"

        class ErrorNode(BaseNode):
            def exec(self, prep_res):
                shared_state["execution_log"].append("error_path")
                return "done"

        decision = DecisionNode()
        success = SuccessNode()
        error = ErrorNode()

        decision - "success" >> success
        decision - "error" >> error

        flow = Flow(start=decision)
        flow.run(shared_state)

        assert shared_state["execution_log"] == ["decision", "success_path"]

    def test_flow_prep_and_post(self, shared_state):
        """Test Flow-level prep and post methods."""
        class FlowWithPrep(Flow):
            def prep(self, shared):
                shared_state["execution_log"].append("flow_prep")
                return "flow_prep_result"

            def post(self, shared, prep_res, exec_res):
                shared_state["execution_log"].append(f"flow_post({prep_res},{exec_res})")
                return "flow_complete"

        class SimpleNode(BaseNode):
            def exec(self, prep_res):
                shared_state["execution_log"].append("node")
                return "node_done"

        node = SimpleNode()
        flow = FlowWithPrep(start=node)
        result = flow.run(shared_state)

        assert shared_state["execution_log"] == ["flow_prep", "node", "flow_post(flow_prep_result,node_done)"]
        assert result == "flow_complete"

    def test_nested_flows(self, shared_state):
        """Test Flow within Flow."""
        class NodeA(BaseNode):
            def exec(self, prep_res):
                shared_state["execution_log"].append("A")
                return None

        class NodeB(BaseNode):
            def exec(self, prep_res):
                shared_state["execution_log"].append("B")
                return None

        class NodeC(BaseNode):
            def exec(self, prep_res):
                shared_state["execution_log"].append("C")
                return None

        # Inner flow: A >> B
        a = NodeA()
        b = NodeB()
        a >> b
        inner_flow = Flow(start=a)

        # Outer flow: inner_flow >> C
        c = NodeC()
        inner_flow >> c
        outer_flow = Flow(start=inner_flow)

        outer_flow.run(shared_state)

        assert shared_state["execution_log"] == ["A", "B", "C"]

    def test_warning_when_action_not_found(self, shared_state):
        """Test warning when flow encounters action not in successors."""
        class UnhandledActionNode(BaseNode):
            def exec(self, prep_res):
                return "unknown_action"

        node = UnhandledActionNode()
        node - "known" >> BaseNode()

        flow = Flow(start=node)

        with pytest.warns(UserWarning, match="Flow ends: 'unknown_action' not found"):
            flow.run(shared_state)

    def test_single_node_flow(self, shared_state):
        """Test flow with only one node."""
        class SingleNode(BaseNode):
            def exec(self, prep_res):
                shared_state["execution_log"].append("single")
                return "result"

        node = SingleNode()
        flow = Flow(start=node)
        result = flow.run(shared_state)

        assert shared_state["execution_log"] == ["single"]
        assert result == "result"

    def test_parameter_passing_through_flow(self, shared_state):
        """Test parameters are passed through flow nodes."""
        class ParamNode(BaseNode):
            def exec(self, prep_res):
                shared_state["execution_log"].append(self.params.get("value", "no_value"))
                return None

        node1 = ParamNode()
        node2 = ParamNode()
        node1 >> node2

        flow = Flow(start=node1)
        flow.set_params({"value": "test_param"})
        flow.run(shared_state)

        assert shared_state["execution_log"] == ["test_param", "test_param"]


# =============================================================================
# 5. BatchFlow
# =============================================================================

class TestBatchFlow:
    """Tests for BatchFlow processing."""

    def test_multiple_batch_parameters(self, shared_state):
        """Test BatchFlow runs flow for each batch parameter set."""
        class BatchParamNode(BaseNode):
            def exec(self, prep_res):
                shared_state["execution_log"].append(self.params.get("id"))
                return None

        class BatchParamFlow(BatchFlow):
            def prep(self, shared):
                return [{"id": 1}, {"id": 2}, {"id": 3}]

        node = BatchParamNode()
        flow = BatchParamFlow(start=node)
        flow.run(shared_state)

        assert shared_state["execution_log"] == [1, 2, 3]

    def test_empty_batch(self, shared_state):
        """Test BatchFlow handles empty batch."""
        class EmptyBatchFlow(BatchFlow):
            def prep(self, shared):
                return []

        class CountNode(BaseNode):
            def exec(self, prep_res):
                shared_state["execution_log"].append("executed")
                return None

        node = CountNode()
        flow = EmptyBatchFlow(start=node)
        flow.run(shared_state)

        assert shared_state["execution_log"] == []

    def test_batch_params_merge_with_existing(self, shared_state):
        """Test batch params merge with existing flow params."""
        class MergeParamNode(BaseNode):
            def exec(self, prep_res):
                shared_state["execution_log"].append({
                    "base": self.params.get("base"),
                    "batch": self.params.get("batch")
                })
                return None

        class MergeBatchFlow(BatchFlow):
            def prep(self, shared):
                return [{"batch": "first"}, {"batch": "second"}]

        node = MergeParamNode()
        flow = MergeBatchFlow(start=node)
        flow.set_params({"base": "constant"})
        flow.run(shared_state)

        assert shared_state["execution_log"] == [
            {"base": "constant", "batch": "first"},
            {"base": "constant", "batch": "second"}
        ]


# =============================================================================
# 6. Async Variants
# =============================================================================

class TestAsyncVariants:
    """Tests for async node and flow variants."""

    @pytest.mark.asyncio
    async def test_async_node_basic_run(self, shared_state):
        """Test AsyncNode basic execution."""
        class SimpleAsyncNode(AsyncNode):
            async def exec_async(self, prep_res):
                await asyncio.sleep(0.01)
                shared_state["execution_log"].append("async_exec")
                return "async_result"

        node = SimpleAsyncNode()
        result = await node.run_async(shared_state)

        assert shared_state["execution_log"] == ["async_exec"]
        assert result == "async_result"

    @pytest.mark.asyncio
    async def test_async_node_lifecycle(self, shared_state):
        """Test AsyncNode prep -> exec -> post lifecycle."""
        class LifecycleAsyncNode(AsyncNode):
            async def prep_async(self, shared):
                shared_state["execution_log"].append("prep")
                return "prep_data"

            async def exec_async(self, prep_res):
                shared_state["execution_log"].append(f"exec({prep_res})")
                return "exec_data"

            async def post_async(self, shared, prep_res, exec_res):
                shared_state["execution_log"].append(f"post({prep_res},{exec_res})")
                return "final"

        node = LifecycleAsyncNode()
        result = await node.run_async(shared_state)

        assert shared_state["execution_log"] == ["prep", "exec(prep_data)", "post(prep_data,exec_data)"]
        assert result == "final"

    @pytest.mark.asyncio
    async def test_async_node_retry(self, shared_state):
        """Test AsyncNode retry logic."""
        class RetryAsyncNode(AsyncNode):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.attempt = 0

            async def exec_async(self, prep_res):
                self.attempt += 1
                shared_state["execution_log"].append(f"attempt_{self.attempt}")
                if self.attempt < 3:
                    raise ValueError("Retry")
                return "success"

        node = RetryAsyncNode(max_retries=3)
        result = await node.run_async(shared_state)

        assert shared_state["execution_log"] == ["attempt_1", "attempt_2", "attempt_3"]
        assert result == "success"

    @pytest.mark.asyncio
    async def test_async_node_fallback(self, shared_state):
        """Test AsyncNode fallback handling."""
        class FallbackAsyncNode(AsyncNode):
            async def exec_async(self, prep_res):
                raise ValueError("Always fails")

            async def exec_fallback_async(self, prep_res, exc):
                shared_state["execution_log"].append(f"fallback({str(exc)})")
                return "fallback_result"

        node = FallbackAsyncNode(max_retries=1)
        result = await node.run_async(shared_state)

        assert "fallback(Always fails)" in shared_state["execution_log"]
        assert result == "fallback_result"

    @pytest.mark.asyncio
    async def test_async_flow_orchestration(self, shared_state):
        """Test AsyncFlow orchestrates async nodes."""
        class AsyncNodeA(AsyncNode):
            async def exec_async(self, prep_res):
                await asyncio.sleep(0.01)
                shared_state["execution_log"].append("A")
                return None

        class AsyncNodeB(AsyncNode):
            async def exec_async(self, prep_res):
                await asyncio.sleep(0.01)
                shared_state["execution_log"].append("B")
                return None

        a = AsyncNodeA()
        b = AsyncNodeB()
        a >> b

        flow = AsyncFlow(start=a)
        await flow.run_async(shared_state)

        assert shared_state["execution_log"] == ["A", "B"]

    @pytest.mark.asyncio
    async def test_async_batch_node(self, shared_state):
        """Test AsyncBatchNode processes items."""
        class ProcessAsyncBatch(AsyncBatchNode):
            async def exec_async(self, item):
                await asyncio.sleep(0.01)
                shared_state["execution_log"].append(item)
                return item * 2

        node = ProcessAsyncBatch()
        result = await node._exec([1, 2, 3])

        assert shared_state["execution_log"] == [1, 2, 3]
        assert result == [2, 4, 6]

    @pytest.mark.asyncio
    async def test_async_parallel_batch_node(self, shared_state):
        """Test AsyncParallelBatchNode executes items in parallel."""
        class ParallelAsyncBatch(AsyncParallelBatchNode):
            async def exec_async(self, item):
                await asyncio.sleep(0.05 * item)  # Different sleep times
                shared_state["execution_log"].append((item, time.time()))
                return item * 2

        node = ParallelAsyncBatch()
        start = time.time()
        result = await node._exec([1, 2, 3])
        elapsed = time.time() - start

        # Should execute in parallel, so total time should be closer to max(0.05, 0.1, 0.15) = 0.15
        # rather than sum (0.3)
        assert elapsed < 0.25  # Allow some overhead
        assert result == [2, 4, 6]
        assert len(shared_state["execution_log"]) == 3

    @pytest.mark.asyncio
    async def test_async_flow_mixing_sync_and_async_nodes(self, shared_state):
        """Test AsyncFlow can orchestrate both sync and async nodes."""
        class SyncNode(BaseNode):
            def exec(self, prep_res):
                shared_state["execution_log"].append("sync")
                return None

        class AsyncNodeInFlow(AsyncNode):
            async def exec_async(self, prep_res):
                await asyncio.sleep(0.01)
                shared_state["execution_log"].append("async")
                return None

        sync = SyncNode()
        async_node = AsyncNodeInFlow()
        sync >> async_node

        flow = AsyncFlow(start=sync)
        await flow.run_async(shared_state)

        assert shared_state["execution_log"] == ["sync", "async"]

    @pytest.mark.asyncio
    async def test_async_runtime_error_on_sync_run(self):
        """Test AsyncNode raises error when called with sync run()."""
        class SimpleAsync(AsyncNode):
            async def exec_async(self, prep_res):
                return "result"

        node = SimpleAsync()

        with pytest.raises(RuntimeError, match="Use run_async"):
            node._run({})

    @pytest.mark.asyncio
    async def test_async_batch_flow(self, shared_state):
        """Test AsyncBatchFlow processes batch parameters."""
        class AsyncBatchNode(AsyncNode):
            async def exec_async(self, prep_res):
                await asyncio.sleep(0.01)
                shared_state["execution_log"].append(self.params.get("id"))
                return None

        class TestAsyncBatchFlow(AsyncBatchFlow):
            async def prep_async(self, shared):
                return [{"id": 1}, {"id": 2}]

        node = AsyncBatchNode()
        flow = TestAsyncBatchFlow(start=node)
        await flow.run_async(shared_state)

        assert shared_state["execution_log"] == [1, 2]

    @pytest.mark.asyncio
    async def test_async_parallel_batch_flow(self, shared_state):
        """Test AsyncParallelBatchFlow runs batches in parallel."""
        class TimedAsyncNode(AsyncNode):
            async def exec_async(self, prep_res):
                batch_id = self.params.get("id")
                await asyncio.sleep(0.05 * batch_id)
                shared_state["execution_log"].append((batch_id, time.time()))
                return None

        class TestAsyncParallelBatchFlow(AsyncParallelBatchFlow):
            async def prep_async(self, shared):
                return [{"id": 1}, {"id": 2}, {"id": 3}]

        node = TimedAsyncNode()
        flow = TestAsyncParallelBatchFlow(start=node)

        start = time.time()
        await flow.run_async(shared_state)
        elapsed = time.time() - start

        # Should run in parallel: max(0.05, 0.1, 0.15) ~= 0.15 instead of 0.3
        assert elapsed < 0.25
        assert len(shared_state["execution_log"]) == 3


# =============================================================================
# 7. Edge Cases
# =============================================================================

class TestEdgeCases:
    """Tests for edge cases and error conditions."""

    def test_circular_reference_in_flow(self, shared_state):
        """Test flow behavior with circular references.

        Note: Flow._orch uses copy.copy on each node, so instance state
        resets each iteration. Use shared_state for persistent counters.
        """
        class CounterNode(BaseNode):
            def exec(self, prep_res):
                shared_state["data"]["count"] = shared_state["data"].get("count", 0) + 1
                count = shared_state["data"]["count"]
                shared_state["execution_log"].append(count)
                if count >= 3:
                    return "exit"
                return "continue"

        class PassthroughNode(BaseNode):
            def exec(self, prep_res):
                return None  # "default" transition back to counter

        node1 = CounterNode()
        node2 = PassthroughNode()

        # Create a loop
        node1 - "continue" >> node2
        node2 >> node1
        node1 - "exit" >> BaseNode()  # Exit condition

        flow = Flow(start=node1)
        flow.run(shared_state)

        assert shared_state["execution_log"] == [1, 2, 3]

    def test_shared_state_modification_across_nodes(self, shared_state):
        """Test nodes can modify shared state visible to other nodes."""
        class WriterNode(BaseNode):
            def exec(self, prep_res):
                shared_state["data"]["written"] = "value"
                return None

        class ReaderNode(BaseNode):
            def exec(self, prep_res):
                shared_state["execution_log"].append(shared_state["data"].get("written"))
                return None

        writer = WriterNode()
        reader = ReaderNode()
        writer >> reader

        flow = Flow(start=writer)
        flow.run(shared_state)

        assert shared_state["execution_log"] == ["value"]

    def test_none_return_value_handling(self, shared_state):
        """Test nodes returning None proceed with default action."""
        class NoneNode(BaseNode):
            def exec(self, prep_res):
                shared_state["execution_log"].append("none_node")
                return None  # Should use "default" action

        class NextNode(BaseNode):
            def exec(self, prep_res):
                shared_state["execution_log"].append("next_node")
                return None

        none_node = NoneNode()
        next_node = NextNode()
        none_node >> next_node  # Default action

        flow = Flow(start=none_node)
        flow.run(shared_state)

        assert shared_state["execution_log"] == ["none_node", "next_node"]

    def test_parameter_inheritance_and_override(self, shared_state):
        """Test parameter inheritance and override in flows."""
        class ParamNode(BaseNode):
            def exec(self, prep_res):
                shared_state["execution_log"].append({
                    "flow_param": self.params.get("flow_param"),
                    "node_param": self.params.get("node_param")
                })
                return None

        node = ParamNode()
        flow = Flow(start=node)
        flow.set_params({"flow_param": "from_flow"})
        node.set_params({"node_param": "from_node"})

        # Flow params should propagate to nodes
        flow.run(shared_state)

        log_entry = shared_state["execution_log"][0]
        assert log_entry["flow_param"] == "from_flow"

    def test_empty_successors_terminates_flow(self, shared_state):
        """Test flow terminates when node has no matching successor.

        Warning is only raised when successors dict is non-empty but
        action doesn't match any key. Empty successors = silent termination.
        """
        class TerminalNode(BaseNode):
            def exec(self, prep_res):
                shared_state["execution_log"].append("terminal")
                return "unknown_action"

        node = TerminalNode()
        # Add a successor so the dict is non-empty, triggering the warning
        node - "known_action" >> BaseNode()

        flow = Flow(start=node)

        with pytest.warns(UserWarning, match="Flow ends"):
            flow.run(shared_state)

        assert shared_state["execution_log"] == ["terminal"]

    def test_exception_propagation_without_fallback(self):
        """Test exception propagates when no fallback is defined."""
        class FailingNode(Node):
            def exec(self, prep_res):
                raise ValueError("Intentional failure")

            def exec_fallback(self, prep_res, exc):
                raise exc  # Re-raise the exception

        node = FailingNode(max_retries=1)

        with pytest.raises(ValueError, match="Intentional failure"):
            node.run({})

    def test_batch_node_with_mixed_success_failure(self, shared_state):
        """Test BatchNode where some items succeed and some fail with fallback."""
        class MixedBatchNode(BatchNode):
            def exec(self, item):
                shared_state["execution_log"].append(f"process_{item}")
                if item == 2:
                    raise ValueError("Item 2 fails")
                return item * 10

            def exec_fallback(self, prep_res, exc):
                shared_state["execution_log"].append(f"fallback_{prep_res}")
                return -1

        node = MixedBatchNode(max_retries=1)
        result = node._exec([1, 2, 3])

        assert result == [10, -1, 30]
        assert "fallback_2" in shared_state["execution_log"]

    def test_deep_node_copying_in_flow(self, shared_state):
        """Test that nodes are copied in flow to prevent state pollution."""
        class StatefulNode(BaseNode):
            def __init__(self):
                super().__init__()
                self.execution_count = 0

            def exec(self, prep_res):
                self.execution_count += 1
                shared_state["execution_log"].append(self.execution_count)
                return None

        node = StatefulNode()
        node >> BaseNode()

        flow1 = Flow(start=node)
        flow2 = Flow(start=node)

        flow1.run(shared_state)
        # If nodes weren't copied, the second run would show count 2
        # But with copying, it should show count 1 again
        shared_state["execution_log"].clear()
        flow2.run(shared_state)

        # Both executions should show count 1 due to copying
        assert shared_state["execution_log"][0] == 1

    def test_conditional_transition_with_invalid_type(self):
        """Test that - operator only accepts strings."""
        node = BaseNode()

        with pytest.raises(TypeError, match="Action must be a string"):
            node - 123  # Should fail with non-string

    def test_flow_with_start_method(self, shared_state):
        """Test Flow.start() method for setting start node."""
        class TestNode(BaseNode):
            def exec(self, prep_res):
                shared_state["execution_log"].append("started")
                return None

        node = TestNode()
        flow = Flow()
        flow.start(node)

        flow.run(shared_state)

        assert shared_state["execution_log"] == ["started"]
        assert flow.start_node is node
