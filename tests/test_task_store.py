import asyncio
import fakeredis.aioredis
from app.task_store import append_log, create_task, get_task, list_tasks, set_status

def test_task_lifecycle_and_recent_logs():
    async def scenario():
        redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        task = await create_task(redis, ["python", "-c", "print('ok')"], "/workspace")
        assert task["status"] == "queued"
        await set_status(redis, task["id"], "running", started_at="2026-12-29T00:00:00+00:00")
        await append_log(redis, task["id"], "hello")
        await set_status(redis, task["id"], "completed", exit_code=0, finished_at="2026-12-29T00:00:01+00:00")
        saved = await get_task(redis, task["id"])
        assert saved["status"] == "completed"
        assert saved["exit_code"] == 0
        assert saved["logs"] == ["hello"]
        listed = await list_tasks(redis)
        assert [item["id"] for item in listed] == [task["id"]]
        await redis.aclose()
    asyncio.run(scenario())
