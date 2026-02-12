import time
import json
import threading
from typing import Any, Optional, Dict, Callable
from functools import wraps
from pocketflow import Node, AsyncNode


def _make_cache_key(obj: Any) -> str:
    """Generate a cache key from an object."""
    try:
        return json.dumps(obj, sort_keys=True, default=str)
    except (TypeError, ValueError):
        return repr(obj)


class CachedNode(Node):
    """Node wrapper with LRU caching for exec() results."""

    def __init__(self, cache_maxsize=128, cache_ttl=None, **kwargs):
        super().__init__(**kwargs)
        self.cache_maxsize = cache_maxsize
        self.cache_ttl = cache_ttl
        self._cache = {}  # key -> (value, timestamp)
        self._cache_order = []  # LRU tracking
        self._hits = 0
        self._misses = 0
        self._lock = threading.Lock()

    def _get_cache_key(self, prep_res: Any) -> str:
        """Generate cache key from prep_res."""
        return _make_cache_key(prep_res)

    def _is_expired(self, timestamp: float) -> bool:
        """Check if cache entry is expired."""
        if self.cache_ttl is None:
            return False
        return time.time() - timestamp > self.cache_ttl

    def _exec(self, prep_res):
        """Execute with caching."""
        cache_key = self._get_cache_key(prep_res)

        with self._lock:
            # Check cache
            if cache_key in self._cache:
                value, timestamp = self._cache[cache_key]
                if not self._is_expired(timestamp):
                    # Cache hit - move to end (most recent)
                    self._cache_order.remove(cache_key)
                    self._cache_order.append(cache_key)
                    self._hits += 1
                    return value
                else:
                    # Expired - remove
                    del self._cache[cache_key]
                    self._cache_order.remove(cache_key)

            # Cache miss
            self._misses += 1

        # Execute the actual method
        result = super()._exec(prep_res)

        with self._lock:
            # Store in cache
            self._cache[cache_key] = (result, time.time())
            self._cache_order.append(cache_key)

            # Evict oldest if over maxsize
            while len(self._cache) > self.cache_maxsize:
                oldest_key = self._cache_order.pop(0)
                del self._cache[oldest_key]

        return result

    def cache_stats(self) -> dict:
        """Return cache statistics."""
        with self._lock:
            return {
                'hits': self._hits,
                'misses': self._misses,
                'size': len(self._cache),
                'maxsize': self.cache_maxsize
            }

    def cache_clear(self):
        """Clear the cache."""
        with self._lock:
            self._cache.clear()
            self._cache_order.clear()
            self._hits = 0
            self._misses = 0


class SharedCache:
    """A cache that persists in shared store across nodes."""

    def __init__(self, maxsize=1000):
        self.maxsize = maxsize
        self._cache = {}  # key -> (value, timestamp, ttl)
        self._order = []  # LRU tracking
        self._lock = threading.Lock()
        self._hits = 0
        self._misses = 0

    def get(self, key: str, default=None) -> Any:
        """Get value from cache."""
        with self._lock:
            if key in self._cache:
                value, timestamp, ttl = self._cache[key]
                # Check expiry
                if ttl is not None and time.time() - timestamp > ttl:
                    # Expired
                    del self._cache[key]
                    self._order.remove(key)
                    self._misses += 1
                    return default

                # Move to end (most recent)
                self._order.remove(key)
                self._order.append(key)
                self._hits += 1
                return value

            self._misses += 1
            return default

    def set(self, key: str, value: Any, ttl: Optional[float] = None):
        """Set value in cache with optional TTL."""
        with self._lock:
            # Update existing or add new
            if key in self._cache:
                self._order.remove(key)

            self._cache[key] = (value, time.time(), ttl)
            self._order.append(key)

            # Evict oldest if over maxsize
            while len(self._cache) > self.maxsize:
                oldest_key = self._order.pop(0)
                del self._cache[oldest_key]

    def has(self, key: str) -> bool:
        """Check if key exists and is not expired."""
        with self._lock:
            if key not in self._cache:
                return False

            value, timestamp, ttl = self._cache[key]
            if ttl is not None and time.time() - timestamp > ttl:
                # Expired
                del self._cache[key]
                self._order.remove(key)
                return False

            return True

    def delete(self, key: str):
        """Delete key from cache."""
        with self._lock:
            if key in self._cache:
                del self._cache[key]
                self._order.remove(key)

    def clear(self):
        """Clear all cache entries."""
        with self._lock:
            self._cache.clear()
            self._order.clear()
            self._hits = 0
            self._misses = 0

    def stats(self) -> dict:
        """Return cache statistics."""
        with self._lock:
            return {
                'hits': self._hits,
                'misses': self._misses,
                'size': len(self._cache),
                'maxsize': self.maxsize
            }


class AsyncCachedNode(AsyncNode):
    """Async Node wrapper with LRU caching for exec_async() results."""

    def __init__(self, cache_maxsize=128, cache_ttl=None, **kwargs):
        super().__init__(**kwargs)
        self.cache_maxsize = cache_maxsize
        self.cache_ttl = cache_ttl
        self._cache = {}  # key -> (value, timestamp)
        self._cache_order = []  # LRU tracking
        self._hits = 0
        self._misses = 0
        self._lock = threading.Lock()

    def _get_cache_key(self, prep_res: Any) -> str:
        """Generate cache key from prep_res."""
        return _make_cache_key(prep_res)

    def _is_expired(self, timestamp: float) -> bool:
        """Check if cache entry is expired."""
        if self.cache_ttl is None:
            return False
        return time.time() - timestamp > self.cache_ttl

    async def _exec(self, prep_res):
        """Execute with caching."""
        cache_key = self._get_cache_key(prep_res)

        with self._lock:
            # Check cache
            if cache_key in self._cache:
                value, timestamp = self._cache[cache_key]
                if not self._is_expired(timestamp):
                    # Cache hit - move to end (most recent)
                    self._cache_order.remove(cache_key)
                    self._cache_order.append(cache_key)
                    self._hits += 1
                    return value
                else:
                    # Expired - remove
                    del self._cache[cache_key]
                    self._cache_order.remove(cache_key)

            # Cache miss
            self._misses += 1

        # Execute the actual method
        result = await super()._exec(prep_res)

        with self._lock:
            # Store in cache
            self._cache[cache_key] = (result, time.time())
            self._cache_order.append(cache_key)

            # Evict oldest if over maxsize
            while len(self._cache) > self.cache_maxsize:
                oldest_key = self._cache_order.pop(0)
                del self._cache[oldest_key]

        return result

    def cache_stats(self) -> dict:
        """Return cache statistics."""
        with self._lock:
            return {
                'hits': self._hits,
                'misses': self._misses,
                'size': len(self._cache),
                'maxsize': self.cache_maxsize
            }

    def cache_clear(self):
        """Clear the cache."""
        with self._lock:
            self._cache.clear()
            self._cache_order.clear()
            self._hits = 0
            self._misses = 0


def cached(maxsize=128, ttl=None):
    """Decorator to make any Node class cached."""
    def decorator(cls):
        if not issubclass(cls, Node):
            raise TypeError("cached() can only be applied to Node subclasses")

        # Check if it's an AsyncNode
        is_async = issubclass(cls, AsyncNode)
        base_class = AsyncCachedNode if is_async else CachedNode

        @wraps(cls, updated=[])
        class CachedWrapper(base_class, cls):
            def __init__(self, *args, **kwargs):
                # Extract cache params
                cache_maxsize = kwargs.pop('cache_maxsize', maxsize)
                cache_ttl = kwargs.pop('cache_ttl', ttl)

                # Initialize both parent classes
                base_class.__init__(self, cache_maxsize=cache_maxsize, cache_ttl=cache_ttl)
                cls.__init__(self, *args, **kwargs)

        CachedWrapper.__name__ = f"Cached{cls.__name__}"
        CachedWrapper.__qualname__ = f"Cached{cls.__qualname__}"
        return CachedWrapper

    return decorator
