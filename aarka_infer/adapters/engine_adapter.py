"""
AARKA Infer Application Engine Adapter
Seamlessly connects the existing AARKAAI application (modules/aarkaa_engine.py)
to the high-performance AARKA Infer runtime without breaking existing callers.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any, AsyncGenerator, Dict, Generator, List, Optional

from aarka_infer.config import settings
from aarka_infer.runtime.engine import AarkaInferEngine
from aarka_infer.runtime.sampler import SamplingParams

logger = logging.getLogger("aarka_infer.adapter.engine")


class AarkaaLegacyAdapter:
    """Provides backward-compatible interface for modules/aarkaa_engine.py callers."""

    _bg_loop: Optional[asyncio.AbstractEventLoop] = None
    _bg_thread: Optional[Any] = None
    _bg_lock: Optional[Any] = None

    def __init__(self):
        self.engine = AarkaInferEngine.get_instance()

    @classmethod
    def _ensure_bg_loop(cls) -> asyncio.AbstractEventLoop:
        """Maintain a single persistent background event loop so singleton engine primitives never cross loops."""
        import threading
        if cls._bg_lock is None:
            cls._bg_lock = threading.Lock()
        with cls._bg_lock:
            if cls._bg_loop is None or cls._bg_loop.is_closed():
                ready = threading.Event()
                loop_holder: list[asyncio.AbstractEventLoop] = []

                def _loop_runner():
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)
                    loop_holder.append(loop)
                    ready.set()
                    loop.run_forever()

                t = threading.Thread(target=_loop_runner, daemon=True, name="aarka_infer_bg_loop")
                t.start()
                ready.wait(timeout=5.0)
                cls._bg_loop = loop_holder[0]
                cls._bg_thread = t
            return cls._bg_loop

    def generate(
        self,
        prompt: str,
        max_tokens: int = 2048,
        temperature: float = 0.7,
        top_p: float = 0.9,
        seed: Optional[int] = None,
        stop: Optional[List[str]] = None,
    ) -> str:
        """Synchronous generation compatibility wrapper."""
        params = SamplingParams(
            max_tokens=max_tokens,
            temperature=temperature,
            top_p=top_p,
            seed=seed,
            stop=stop or ["<|im_end|>", "<|endoftext|>"],
        )

        async def _call():
            await self.engine.initialize()
            return await self.engine.generate(prompt, params=params)

        return self._run_coroutine_sync(_call())

    def generate_stream(
        self,
        prompt: str,
        max_tokens: int = 2048,
        temperature: float = 0.7,
        top_p: float = 0.9,
        stop: Optional[List[str]] = None,
    ) -> Generator[str, None, None]:
        """Synchronous token generator compatibility wrapper."""
        import queue
        import threading

        token_queue: queue.Queue[Optional[str]] = queue.Queue()
        stop_event = threading.Event()

        params = SamplingParams(
            max_tokens=max_tokens,
            temperature=temperature,
            top_p=top_p,
            stop=stop or ["<|im_end|>", "<|endoftext|>"],
        )

        bg_loop = self._ensure_bg_loop()

        async def _run():
            try:
                await self.engine.initialize()
                async for tok in self.engine.generate_stream(prompt, params=params):
                    if stop_event.is_set():
                        break
                    token_queue.put(tok)
            except Exception as e:
                logger.error("Error in AarkaaLegacyAdapter sync stream: %s", e)
            finally:
                token_queue.put(None)

        asyncio.run_coroutine_threadsafe(_run(), bg_loop)

        try:
            while True:
                tok = token_queue.get()
                if tok is None:
                    break
                yield tok
        finally:
            stop_event.set()

    async def generate_stream_async(
        self,
        prompt: str,
        max_tokens: int = 2048,
        temperature: float = 0.7,
        top_p: float = 0.9,
        stop: Optional[List[str]] = None,
    ) -> AsyncGenerator[str, None]:
        """Native async token generator for FastAPI endpoints."""
        await self.engine.initialize()
        params = SamplingParams(
            max_tokens=max_tokens,
            temperature=temperature,
            top_p=top_p,
            stop=stop or ["<|im_end|>", "<|endoftext|>"],
        )
        async for tok in self.engine.generate_stream(prompt, params=params):
            yield tok

    def _run_coroutine_sync(self, coro):
        """Safely executes an async coroutine synchronously on the persistent background loop."""
        bg_loop = self._ensure_bg_loop()
        future = asyncio.run_coroutine_threadsafe(coro, bg_loop)
        return future.result()

    def _get_or_create_loop(self) -> asyncio.AbstractEventLoop:
        """Retrieves or starts a compatible event loop for sync callers."""
        try:
            return asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            return loop
