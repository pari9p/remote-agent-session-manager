import asyncio
import json
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from redis.asyncio import Redis
from app.config import REDIS_URL
from app.models import CreateTaskRequest, TaskResponse
from app.task_store import create_task, get_task, list_tasks, publish, request_cancel, task_key

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.redis = Redis.from_url(REDIS_URL, decode_responses=True)
    await app.state.redis.ping()
    yield
    await app.state.redis.aclose()

app = FastAPI(title="Remote Agent Session Manager", version="0.1.0", lifespan=lifespan)

@app.get("/health")
async def health():
    return {"status": "ok"}

@app.post("/api/tasks", response_model=TaskResponse, status_code=202)
async def submit_task(request: CreateTaskRequest):
    task = await create_task(app.state.redis, request.command, request.working_directory)
    return task

@app.get("/api/tasks", response_model=list[TaskResponse])
async def tasks():
    return await list_tasks(app.state.redis)

@app.get("/api/tasks/{task_id}", response_model=TaskResponse)
async def task_detail(task_id: str):
    task = await get_task(app.state.redis, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task

@app.post("/api/tasks/{task_id}/cancel", response_model=TaskResponse)
async def cancel_task(task_id: str):
    task = await get_task(app.state.redis, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if task["status"] in {"queued", "running"}:
        await request_cancel(app.state.redis, task_id)
    return await get_task(app.state.redis, task_id)

@app.websocket("/ws/tasks/{task_id}")
async def task_events(websocket: WebSocket, task_id: str):
    redis: Redis = app.state.redis
    if not await redis.exists(task_key(task_id)):
        await websocket.close(code=4404, reason="Task not found")
        return
    await websocket.accept()
    pubsub = redis.pubsub()
    await pubsub.subscribe(f"agent-sessions:events:{task_id}")
    try:
        # Snapshot first: reconnecting clients do not depend on having seen old pub/sub messages.
        snapshot = await get_task(redis, task_id)
        await websocket.send_json({"type": "snapshot", "task": snapshot})
        while True:
            message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if message and message.get("data"):
                await websocket.send_text(message["data"])
            else:
                await websocket.send_json({"type": "heartbeat"})
                await asyncio.sleep(0.25)
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        await pubsub.unsubscribe(f"agent-sessions:events:{task_id}")
        await pubsub.aclose()

@app.get("/", response_class=HTMLResponse)
async def dashboard():
    return HTMLResponse(open("web/index.html", encoding="utf-8").read())
