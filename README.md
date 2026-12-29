# Remote Agent Session Manager

A self-hosted prototype for submitting long-running tasks to a separate worker, watching output live, and reconnecting after a browser refresh.

The central idea: **the browser is a client, not the process supervisor**. Work runs in a worker process and task state is stored in Redis, so closing the dashboard does not stop the worker.

## What it demonstrates

- FastAPI task APIs and request validation.
- Redis-backed queue, task metadata, bounded logs, and pub/sub events.
- A separate worker process that executes tasks independently of HTTP requests.
- WebSocket log streaming with reconnect snapshots.
- Task states: `queued`, `running`, `completed`, `failed`, `cancelled`, and `interrupted`.
- A small browser dashboard and Docker Compose setup.

## Architecture

```text
Browser --HTTP / WebSocket--> FastAPI API <----> Redis
                                                  ^
                                                  |
                                             Worker process
                                                  |
                                             child process
```

See [docs/architecture.md](docs/architecture.md) for lifecycle, recovery, and design trade-offs.

## Run with Docker

Requirements: Docker Engine and Docker Compose.

```bash
docker compose up --build
```

Open [http://localhost:8000](http://localhost:8000). The port is bound to loopback only.

## Submit a task with the API

```bash
curl -X POST http://localhost:8000/api/tasks \
  -H 'content-type: application/json' \
  -d '{"command":["python","-c","import time; print(\"started\", flush=True); time.sleep(3); print(\"finished\", flush=True)"]}'
```

Use the returned `id` with `GET /api/tasks/{id}` or connect to `/ws/tasks/{id}`.

## Run without Docker

Use Python 3.11+ and a Redis server. Create the default working directory before starting the worker.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
mkdir -p /workspace
export REDIS_URL=redis://localhost:6379/0
uvicorn app.main:app --reload
```

In another terminal:

```bash
source .venv/bin/activate
python -m app.worker
```

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

Unit tests cover request validation and Redis task-store behavior using fakeredis. The suite does not replace integration testing against a real Redis server.

## Safety boundary

**This is an educational, single-user prototype—not a hardened multi-tenant command execution service.** The API accepts argv commands and the worker executes them in its container/host. Keep it local, do not expose it to the public internet, and never submit untrusted commands.

A production system needs authentication, authorization, isolated per-task sandboxes, CPU/memory/time limits, quotas, audit logs, secret isolation, durable log storage, and robust process-tree cleanup. The worker container has no Docker socket mount.

## Known limitations and next steps

- A worker restart marks tasks it was running as `interrupted`; arbitrary processes cannot safely resume from their previous instruction.
- Recent output is bounded in Redis; production should use a durable event/log store.
- Pub/sub is not a durable event log. Redis Streams or another ordered log with offsets would close reconnect gaps.
- Cancellation currently targets the direct child process; process-tree cleanup needs hardening.
- The demo uses a shared workspace and has no user isolation.
- Next: worker leases/heartbeats, idempotent retry policies, per-user auth, isolated workspaces, real-Redis integration tests, and resource quotas.
