"""REAL-Stream: behaviour-aware, precision-aware, memory-adaptive KV cache
for vision-language models watching live video."""
from .cache import CacheConfig, StreamingKVCache
from .engine import StreamingVLM

__all__ = ["CacheConfig", "StreamingKVCache", "StreamingVLM"]
