"""Bound async stage work by both its own cap and the task's remaining budget."""
import asyncio
from time import perf_counter


async def within_budget(coroutine, stage_limit: float, deadline: float):
    remaining = deadline - perf_counter()
    if remaining <= 0:
        coroutine.close()
        raise TimeoutError("Overall review time budget exhausted")
    return await asyncio.wait_for(coroutine, timeout=min(stage_limit, remaining))
