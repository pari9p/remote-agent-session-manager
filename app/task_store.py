import json
from datetime import datetime, timezone
from uuid import uuid4
from redis.asyncio import Redis
from app.config import MAX_LOG_LINES, TASK_TTL_SECONDS

QUEUE_KEY = "agent-sessions:queue"
TASK_PREFIX = "agent-sessions:task:"
EVENT_PREFIX = "agent-sessions:events:"
CANCEL_PREFIX = "agent-sessions:cancel:"

def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()

def task_key(task_id: str) -> str:
    return f"{TASK_PREFIX}{task_id}"

def event_channel(task_id: str) -> str:
    return f"{EVENT_PREFIX}{task_id}"

async def publish(redis: Redis, task_id: str, event: dict) -> None:
    await redis.publish(event_channel(task_id), json.dumps(event))

async def create_task(redis: Redis, command: list[str], working_directory: str) -> dict:
    task = {
        "id": str(uuid4()), "command": json.dumps(command),
        "working_directory": working_directory, "status": "queued",
        "created_at": now_iso(), "started_at": "", "finished_at": "",
        "exit_code": "", "cancel_requested": "false",
    }
    key = task_key(task["id"])
    await redis.hset(key, mapping=task)
    await redis.expire(key, TASK_TTL_SECONDS)
    await redis.lpush(QUEUE_KEY, task["id"])
    await publish(redis, task["id"], {"type": "status", "status": "queued"})
    return await get_task(redis, task["id"])

async def get_task(redis: Redis, task_id: str) -> dict | None:
    raw = await redis.hgetall(task_key(task_id))
    if not raw:
        return None
    logs = await redis.lrange(f"{task_key(task_id)}:logs", 0, -1)
    return {
        "id": raw["id"], "command": json.loads(raw["command"]),
        "working_directory": raw["working_directory"], "status": raw["status"],
        "created_at": raw["created_at"], "started_at": raw.get("started_at") or None,
        "finished_at": raw.get("finished_at") or None,
        "exit_code": int(raw["exit_code"]) if raw.get("exit_code") else None,
        "logs": logs,
    }

async def list_tasks(redis: Redis, limit: int = 50) -> list[dict]:
    keys = await redis.keys(f"{TASK_PREFIX}*")
    tasks = []
    for key in keys:
        task_id = key.removeprefix(TASK_PREFIX)
        if ":logs" not in task_id:
            task = await get_task(redis, task_id)
            if task:
                tasks.append(task)
    tasks.sort(key=lambda item: item["created_at"], reverse=True)
    return tasks[:limit]

async def append_log(redis: Redis, task_id: str, line: str) -> None:
    key = f"{task_key(task_id)}:logs"
    await redis.rpush(key, line)
    await redis.ltrim(key, -MAX_LOG_LINES, -1)
    await redis.expire(key, TASK_TTL_SECONDS)
    await publish(redis, task_id, {"type": "log", "line": line})

async def set_status(redis: Redis, task_id: str, status: str, **fields) -> None:
    values = {"status": status, **fields}
    await redis.hset(task_key(task_id), mapping={k: str(v) for k, v in values.items()})
    await publish(redis, task_id, {"type": "status", "status": status, **fields})

async def request_cancel(redis: Redis, task_id: str) -> None:
    await redis.set(f"{CANCEL_PREFIX}{task_id}", "1", ex=3600)
    await publish(redis, task_id, {"type": "cancel_requested"})
