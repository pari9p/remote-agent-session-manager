# Remote Agent Session Manager

A small, self-hosted prototype for submitting long-running tasks to a separate worker, watching their output live, and reconnecting to the same task after a browser refresh.

This project explores a systems problem behind remote coding-agent products: **the browser is a client, not the process supervisor**. Work runs in a worker process and task state is stored in Redis, so closing the dashboard does not stop the worker.

## What it demonstrates

- FastAPI endpoints for creating and inspecting tasks.
- Redis-backed queue and persistent task metadata.
- A separate worker process that executes tasks independently of HTTP requests.
- WebSocket log streaming with reconnect support.
- Explicit task states: `queued`, `running`, `completed`, `failed`, `cancelled`, and `interrupted`.
- A small browser dashboard that lists tasks and follows a task after refresh.
- Docker Compose for running the API, worker, and Redis together.

## Architecture

```text
Browser
  | HTTP: create/list/get
  | WebSocket: live task events
  v
FastAPI API  <------> Redis (task hashes, queue, pub/sub)
                         ^
                         |
                    Worker process
                         |
                    child process
```

Redis stores task metadata and the queue. The worker claims queued tasks, launches a child process, records output, and publishes events. The WebSocket endpoint subscribes to a task's event channel. Reconnecting clients first receive a current task snapshot and then continue receiving events.

See [docs/architecture.md](docs/architecture.md) for lifecycle and failure-handling details.

## Run locally with Docker

Requirements: Docker Engine and Docker Compose.

```bash
docker compose up --build
```

Open [http://localhost:8000](http://localhost:8000).

Try a task using the dashboard, or submit one through the API:

```bash
curl -X POST http://localhost:8000/api/tasks \
  -H 'content-type: application/json' \
  -d '{"command":["python","-c","import time; print(\"starting\", flush=True); time.sleep(3); print(\"finished\", flush=True)"]}'
```

The response contains an `id`. Fetch its state at `GET /api/tasks/{id}` or follow live events at `/ws/tasks/{id}`.

## Run without Docker

Use Python 3.11+ and a Redis server.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
export REDIS_URL=redis://localhost:6379/0
uvicorn app.main:app --reload
```

In another terminal, with the same environment:

```bash
python -m app.worker
```

## Safety boundary

**This is an educational, single-user prototype—not a hardened multi-tenant command execution service.** The API accepts argv commands and the worker executes them on the host/container. Keep the API bound to localhost, do not expose it to the public internet, and do not submit untrusted commands. A production system needs authentication, authorization, isolated per-task sandboxes, resource limits, quotas, audit logs, secrets management, and stronger cancellation/cleanup guarantees.

The Compose port is intentionally bound to `127.0.0.1`. The worker container has no Docker socket mount.

## Current limitations

- A worker restart marks tasks it was running as `interrupted`; it does not automatically resume a partially executed process.
- Task output is retained in Redis as a bounded recent log, not an unlimited durable artifact store.
- Cancellation terminates the direct child process; production-grade process-tree cleanup is still needed.
- There is one shared workspace mount in the demo.

## Development

```bash
pip install -r requirements-dev.txt
pytest
```

The tests use a fake Redis implementation for core lifecycle behavior, so the unit suite does not require a running Redis server.

## Next engineering steps

1. Add authentication and per-user ownership.
2. Replace the shared workspace with isolated task workspaces.
3. Add heartbeats and worker leases for crash detection.
4. Persist full logs to object storage and paginate them.
5. Add integration tests against real Redis and exercise worker restarts.
