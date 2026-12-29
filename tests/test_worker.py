import asyncio
import sys

import fakeredis.aioredis

from app.task_store import create_task, request_cancel
from app.worker import execute


def test_worker_executes_command_and_persists_output(tmp_path):
    async def scenario():
        redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        task = await create_task(
            redis,
            [sys.executable, "-c", "print('worker-output')"],
            str(tmp_path),
        )

        await execute(redis, task["id"])

        saved = await redis.hgetall(f"agent-sessions:task:{task['id']}")
        logs = await redis.lrange(f"agent-sessions:task:{task['id']}:logs", 0, -1)
        assert saved["status"] == "completed"
        assert saved["exit_code"] == "0"
        assert "worker-output" in logs
        await redis.aclose()

    asyncio.run(scenario())


def test_worker_records_nonzero_exit_as_failed(tmp_path):
    async def scenario():
        redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        task = await create_task(
            redis,
            [sys.executable, "-c", "raise SystemExit(7)"],
            str(tmp_path),
        )

        await execute(redis, task["id"])

        saved = await redis.hgetall(f"agent-sessions:task:{task['id']}")
        assert saved["status"] == "failed"
        assert saved["exit_code"] == "7"
        await redis.aclose()

    asyncio.run(scenario())


def test_worker_skips_task_cancelled_before_start(tmp_path):
    async def scenario():
        redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        task = await create_task(
            redis,
            [sys.executable, "-c", "raise SystemExit(99)"],
            str(tmp_path),
        )
        await request_cancel(redis, task["id"])

        await execute(redis, task["id"])

        saved = await redis.hgetall(f"agent-sessions:task:{task['id']}")
        assert saved["status"] == "cancelled"
        assert saved.get("started_at", "") == ""
        await redis.aclose()

    asyncio.run(scenario())
