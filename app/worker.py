import asyncio
import os
from datetime import datetime, timezone
from redis.asyncio import Redis
from app.config import REDIS_URL
from app.task_store import QUEUE_KEY, TASK_PREFIX, append_log, get_task, set_status, task_key, CANCEL_PREFIX

async def mark_orphaned_tasks(redis: Redis) -> None:
    # A process cannot be resumed safely after its worker disappears. Make this visible.
    for key in await redis.keys(f"{TASK_PREFIX}*"):
        if key.endswith(":logs"):
            continue
        state = await redis.hget(key, "status")
        if state == "running":
            task_id = key.removeprefix(TASK_PREFIX)
            await set_status(redis, task_id, "interrupted", finished_at=datetime.now(timezone.utc).isoformat())
            await append_log(redis, task_id, "Worker restarted; the previous process cannot be resumed.")

async def execute(redis: Redis, task_id: str) -> None:
    task = await get_task(redis, task_id)
    if not task or task["status"] != "queued":
        return
    cancel_key = f"{CANCEL_PREFIX}{task_id}"
    if await redis.exists(cancel_key):
        await set_status(redis, task_id, "cancelled", finished_at=datetime.now(timezone.utc).isoformat())
        return
    await set_status(redis, task_id, "running", started_at=datetime.now(timezone.utc).isoformat())
    await append_log(redis, task_id, "$ " + " ".join(task["command"]))
    try:
        process = await asyncio.create_subprocess_exec(
            *task["command"], cwd=task["working_directory"],
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
            env={**os.environ, "PYTHONUNBUFFERED": "1"},
        )
        async def read_output():
            assert process.stdout is not None
            while True:
                line = await process.stdout.readline()
                if not line:
                    break
                await append_log(redis, task_id, line.decode(errors="replace").rstrip("\r\n"))
        reader = asyncio.create_task(read_output())
        while process.returncode is None:
            if await redis.exists(cancel_key):
                process.terminate()
                break
            try:
                await asyncio.wait_for(process.wait(), timeout=0.25)
            except asyncio.TimeoutError:
                continue
        await process.wait()
        await reader
        if await redis.exists(cancel_key):
            status = "cancelled"
        else:
            status = "completed" if process.returncode == 0 else "failed"
        await set_status(redis, task_id, status, exit_code=process.returncode, finished_at=datetime.now(timezone.utc).isoformat())
    except FileNotFoundError as exc:
        await append_log(redis, task_id, str(exc))
        await set_status(redis, task_id, "failed", exit_code=127, finished_at=datetime.now(timezone.utc).isoformat())
    except Exception as exc:
        await append_log(redis, task_id, f"Worker error: {exc}")
        await set_status(redis, task_id, "failed", finished_at=datetime.now(timezone.utc).isoformat())

async def run_worker() -> None:
    redis = Redis.from_url(REDIS_URL, decode_responses=True)
    await redis.ping()
    await mark_orphaned_tasks(redis)
    print("Worker ready; waiting for tasks", flush=True)
    try:
        while True:
            item = await redis.brpop(QUEUE_KEY, timeout=5)
            if item:
                await execute(redis, item[1])
    finally:
        await redis.aclose()

if __name__ == "__main__":
    asyncio.run(run_worker())
