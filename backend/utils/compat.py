"""Python 3.8 compatibility helpers.

AutoDL base image uses Python 3.8 which lacks several 3.9+ features.
"""
from __future__ import annotations

import asyncio
from typing import Any, Callable, TypeVar

T = TypeVar("T")


async def run_in_thread(func: Callable[..., T], *args: Any, **kwargs: Any) -> T:
    """Python 3.8 compatible replacement for ``asyncio.to_thread`` (3.9+).

    Runs the synchronous *func* in a thread pool executor and returns
    the result via the running event loop.
    """
    loop = asyncio.get_running_loop()
    import functools
    partial = functools.partial(func, *args, **kwargs)
    return await loop.run_in_executor(None, partial)
