import pytest
import time
import asyncio
from pocketflow import Node, AsyncNode
from pocketflow.caching import CachedNode, AsyncCachedNode, SharedCache, cached


class CounterNode(Node):
    """Test node that counts executions."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.exec_count = 0

    def prep(self, shared):
        return shared.get('input')

    def exec(self, prep_res):
        self.exec_count += 1
        return f"result_{prep_res}_{self.exec_count}"

    def post(self, shared, prep_res, exec_res):
        return exec_res


class CachedCounterNode(CachedNode, CounterNode):
    """Cached version of CounterNode."""
    pass


class AsyncCounterNode(AsyncNode):
    """Async test node that counts executions."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.exec_count = 0

    async def prep_async(self, shared):
        return shared.get('input')

    async def exec_async(self, prep_res):
        self.exec_count += 1
        return f"async_result_{prep_res}_{self.exec_count}"

    async def post_async(self, shared, prep_res, exec_res):
        return exec_res


class AsyncCachedCounterNode(AsyncCachedNode, AsyncCounterNode):
    """Async cached version of AsyncCounterNode."""
    pass


def test_cache_hit():
    """Test that cache returns same result for same input."""
    node = CachedCounterNode(cache_maxsize=10)
    shared = {'input': 'test'}

    result1 = node.run(shared)
    result2 = node.run(shared)

    # Should only execute once
    assert node.exec_count == 1
    assert result1 == result2
    assert result1 == "result_test_1"

    stats = node.cache_stats()
    assert stats['hits'] == 1
    assert stats['misses'] == 1


def test_cache_miss():
    """Test that different inputs cause cache misses."""
    node = CachedCounterNode(cache_maxsize=10)

    result1 = node.run({'input': 'test1'})
    result2 = node.run({'input': 'test2'})

    # Should execute twice
    assert node.exec_count == 2
    assert result1 == "result_test1_1"
    assert result2 == "result_test2_2"

    stats = node.cache_stats()
    assert stats['hits'] == 0
    assert stats['misses'] == 2


def test_cache_ttl():
    """Test that cache entries expire after TTL."""
    node = CachedCounterNode(cache_maxsize=10, cache_ttl=0.1)
    shared = {'input': 'test'}

    result1 = node.run(shared)
    time.sleep(0.15)  # Wait for TTL to expire
    result2 = node.run(shared)

    # Should execute twice due to expiry
    assert node.exec_count == 2
    assert result1 == "result_test_1"
    assert result2 == "result_test_2"

    stats = node.cache_stats()
    assert stats['hits'] == 0
    assert stats['misses'] == 2


def test_cache_ttl_not_expired():
    """Test that cache entries don't expire before TTL."""
    node = CachedCounterNode(cache_maxsize=10, cache_ttl=1.0)
    shared = {'input': 'test'}

    result1 = node.run(shared)
    time.sleep(0.05)  # Wait less than TTL
    result2 = node.run(shared)

    # Should only execute once (cache hit)
    assert node.exec_count == 1
    assert result1 == result2

    stats = node.cache_stats()
    assert stats['hits'] == 1
    assert stats['misses'] == 1


def test_cache_clear():
    """Test that cache_clear removes all entries."""
    node = CachedCounterNode(cache_maxsize=10)
    shared = {'input': 'test'}

    result1 = node.run(shared)
    node.cache_clear()
    result2 = node.run(shared)

    # Should execute twice (cache cleared)
    assert node.exec_count == 2
    assert result1 == "result_test_1"
    assert result2 == "result_test_2"

    stats = node.cache_stats()
    assert stats['hits'] == 0
    assert stats['misses'] == 1
    assert stats['size'] == 1


def test_cache_stats():
    """Test cache_stats returns correct information."""
    node = CachedCounterNode(cache_maxsize=5)

    node.run({'input': 'a'})
    node.run({'input': 'a'})  # hit
    node.run({'input': 'b'})
    node.run({'input': 'b'})  # hit

    stats = node.cache_stats()
    assert stats['hits'] == 2
    assert stats['misses'] == 2
    assert stats['size'] == 2
    assert stats['maxsize'] == 5


def test_cache_lru_eviction():
    """Test that LRU eviction works correctly."""
    node = CachedCounterNode(cache_maxsize=2)

    node.run({'input': 'a'})
    node.run({'input': 'b'})
    node.run({'input': 'c'})  # Should evict 'a'

    # Run 'a' again - should be a miss
    node.run({'input': 'a'})

    assert node.exec_count == 4
    stats = node.cache_stats()
    assert stats['size'] == 2  # Only b and a should be in cache


def test_shared_cache_get_set():
    """Test SharedCache basic get/set operations."""
    cache = SharedCache(maxsize=10)

    cache.set('key1', 'value1')
    assert cache.get('key1') == 'value1'
    assert cache.get('key2') is None
    assert cache.get('key2', 'default') == 'default'


def test_shared_cache_has():
    """Test SharedCache has() method."""
    cache = SharedCache(maxsize=10)

    assert not cache.has('key1')
    cache.set('key1', 'value1')
    assert cache.has('key1')


def test_shared_cache_delete():
    """Test SharedCache delete() method."""
    cache = SharedCache(maxsize=10)

    cache.set('key1', 'value1')
    assert cache.has('key1')
    cache.delete('key1')
    assert not cache.has('key1')


def test_shared_cache_clear():
    """Test SharedCache clear() method."""
    cache = SharedCache(maxsize=10)

    cache.set('key1', 'value1')
    cache.set('key2', 'value2')
    cache.clear()

    assert not cache.has('key1')
    assert not cache.has('key2')
    assert cache.stats()['size'] == 0


def test_shared_cache_ttl():
    """Test SharedCache TTL expiry."""
    cache = SharedCache(maxsize=10)

    cache.set('key1', 'value1', ttl=0.1)
    assert cache.get('key1') == 'value1'

    time.sleep(0.15)
    assert cache.get('key1') is None
    assert not cache.has('key1')


def test_shared_cache_stats():
    """Test SharedCache stats() method."""
    cache = SharedCache(maxsize=5)

    cache.set('key1', 'value1')
    cache.get('key1')  # hit
    cache.get('key2')  # miss

    stats = cache.stats()
    assert stats['hits'] == 1
    assert stats['misses'] == 1
    assert stats['size'] == 1
    assert stats['maxsize'] == 5


def test_shared_cache_lru_eviction():
    """Test SharedCache LRU eviction."""
    cache = SharedCache(maxsize=2)

    cache.set('key1', 'value1')
    cache.set('key2', 'value2')
    cache.set('key3', 'value3')  # Should evict key1

    assert not cache.has('key1')
    assert cache.has('key2')
    assert cache.has('key3')


def test_shared_cache_in_node():
    """Test using SharedCache in shared store."""
    node1 = CounterNode()
    node2 = CounterNode()

    shared = {'__cache__': SharedCache(maxsize=100)}

    # Node 1 stores result
    shared['input'] = 'test'
    result1 = node1.run(shared)
    cache_key = 'test_result'
    shared['__cache__'].set(cache_key, result1)

    # Node 2 retrieves cached result
    cached_result = shared['__cache__'].get(cache_key)
    assert cached_result == result1


def test_cached_decorator():
    """Test @cached decorator."""
    @cached(maxsize=10)
    class DecoratedNode(Node):
        def __init__(self):
            super().__init__()
            self.exec_count = 0

        def prep(self, shared):
            return shared.get('input')

        def exec(self, prep_res):
            self.exec_count += 1
            return f"result_{prep_res}"

        def post(self, shared, prep_res, exec_res):
            return exec_res

    node = DecoratedNode()
    shared = {'input': 'test'}

    result1 = node.run(shared)
    result2 = node.run(shared)

    assert node.exec_count == 1
    assert result1 == result2


def test_cached_decorator_with_ttl():
    """Test @cached decorator with TTL."""
    @cached(maxsize=10, ttl=0.1)
    class DecoratedNode(Node):
        def __init__(self):
            super().__init__()
            self.exec_count = 0

        def prep(self, shared):
            return shared.get('input')

        def exec(self, prep_res):
            self.exec_count += 1
            return f"result_{prep_res}"

        def post(self, shared, prep_res, exec_res):
            return exec_res

    node = DecoratedNode()
    shared = {'input': 'test'}

    result1 = node.run(shared)
    time.sleep(0.15)
    result2 = node.run(shared)

    assert node.exec_count == 2


def test_cache_key_with_dict():
    """Test cache key generation with dict prep_res."""
    node = CachedCounterNode(cache_maxsize=10)

    result1 = node.run({'input': {'key': 'value', 'num': 42}})
    result2 = node.run({'input': {'num': 42, 'key': 'value'}})  # Same but different order

    # Should be a cache hit (JSON serialization sorts keys)
    assert node.exec_count == 1
    assert result1 == result2


def test_cache_key_with_list():
    """Test cache key generation with list prep_res."""
    node = CachedCounterNode(cache_maxsize=10)

    result1 = node.run({'input': [1, 2, 3]})
    result2 = node.run({'input': [1, 2, 3]})

    # Should be a cache hit
    assert node.exec_count == 1
    assert result1 == result2


def test_cache_key_with_non_serializable():
    """Test cache key generation with non-JSON-serializable objects."""
    class CustomObject:
        def __init__(self, value):
            self.value = value

        def __repr__(self):
            return f"CustomObject({self.value})"

    node = CachedCounterNode(cache_maxsize=10)

    obj1 = CustomObject(42)
    obj2 = CustomObject(42)

    result1 = node.run({'input': obj1})
    result2 = node.run({'input': obj2})

    # Should be a cache hit (same repr)
    assert node.exec_count == 1


@pytest.mark.asyncio
async def test_async_cache_hit():
    """Test async cache hit."""
    node = AsyncCachedCounterNode(cache_maxsize=10)
    shared = {'input': 'test'}

    result1 = await node.run_async(shared)
    result2 = await node.run_async(shared)

    assert node.exec_count == 1
    assert result1 == result2

    stats = node.cache_stats()
    assert stats['hits'] == 1
    assert stats['misses'] == 1


@pytest.mark.asyncio
async def test_async_cache_miss():
    """Test async cache miss."""
    node = AsyncCachedCounterNode(cache_maxsize=10)

    result1 = await node.run_async({'input': 'test1'})
    result2 = await node.run_async({'input': 'test2'})

    assert node.exec_count == 2
    assert result1 == "async_result_test1_1"
    assert result2 == "async_result_test2_2"


@pytest.mark.asyncio
async def test_async_cache_ttl():
    """Test async cache TTL expiry."""
    node = AsyncCachedCounterNode(cache_maxsize=10, cache_ttl=0.1)
    shared = {'input': 'test'}

    result1 = await node.run_async(shared)
    await asyncio.sleep(0.15)
    result2 = await node.run_async(shared)

    assert node.exec_count == 2


@pytest.mark.asyncio
async def test_async_cached_decorator():
    """Test @cached decorator with AsyncNode."""
    @cached(maxsize=10)
    class DecoratedAsyncNode(AsyncNode):
        def __init__(self):
            super().__init__()
            self.exec_count = 0

        async def prep_async(self, shared):
            return shared.get('input')

        async def exec_async(self, prep_res):
            self.exec_count += 1
            return f"async_result_{prep_res}"

        async def post_async(self, shared, prep_res, exec_res):
            return exec_res

    node = DecoratedAsyncNode()
    shared = {'input': 'test'}

    result1 = await node.run_async(shared)
    result2 = await node.run_async(shared)

    assert node.exec_count == 1
    assert result1 == result2


def test_cached_decorator_stats():
    """Test that decorated nodes have cache_stats and cache_clear."""
    @cached(maxsize=10)
    class DecoratedNode(Node):
        def prep(self, shared):
            return shared.get('input')

        def exec(self, prep_res):
            return f"result_{prep_res}"

        def post(self, shared, prep_res, exec_res):
            return exec_res

    node = DecoratedNode()

    node.run({'input': 'test'})
    node.run({'input': 'test'})

    assert hasattr(node, 'cache_stats')
    assert hasattr(node, 'cache_clear')

    stats = node.cache_stats()
    assert stats['hits'] == 1
    assert stats['misses'] == 1

    node.cache_clear()
    stats = node.cache_stats()
    assert stats['size'] == 0
