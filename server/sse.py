import asyncio
from typing import Dict

_queues: Dict[str, asyncio.Queue] = {}


def create_task(task_id: str):
    _queues[task_id] = asyncio.Queue()


def get_queue(task_id: str) -> asyncio.Queue | None:
    return _queues.get(task_id)


async def push(task_id: str, event: str, data: str):
    q = _queues.get(task_id)
    if q:
        await q.put({"event": event, "data": data})


def remove_task(task_id: str):
    _queues.pop(task_id, None)
