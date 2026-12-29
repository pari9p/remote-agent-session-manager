# Architecture and lifecycle

## Design goal

The browser should not own the lifetime of submitted work. The API accepts a task, records it in Redis, and enqueues its ID. A separate worker claims the ID and runs the command. The browser can disconnect without cancelling the worker.

## Components

- **FastAPI** validates requests, exposes task snapshots, accepts cancellation requests, and streams task events.
- **Redis** stores task hashes, a FIFO-style list queue, bounded recent logs, cancellation flags, and per-task pub/sub events.
- **Worker** claims queued IDs and starts a child process using argv form (`create_subprocess_exec`), avoiding shell interpolation.
- **Dashboard** uses HTTP for snapshots and WebSockets for live updates. On reconnect, it receives a fresh snapshot before new events.

## State transitions

```text
queued -> running -> completed
                  -> failed
                  -> cancelled
                  -> interrupted (worker restart)
queued -> cancelled
```

A worker restart cannot safely recreate an arbitrary process at its previous execution point. The startup recovery pass therefore marks tasks left in `running` as `interrupted`, rather than claiming that work resumed. A production design could add idempotent checkpoints, worker leases, and explicit retry policies for tasks whose semantics permit retries.

## Event and reconnect behavior

The worker appends output to a bounded Redis list and publishes each new line. The WebSocket handler subscribes to the task channel and sends a task snapshot immediately after connection. This is a useful prototype pattern, but snapshot/subscription ordering can still leave a narrow race between the snapshot and subscription. A production event log should use Redis Streams (or another durable ordered log) with consumer offsets so reconnects can resume without gaps or duplicates.

## Failure and security considerations

This prototype is intentionally single-user and local-only. It does not provide authentication, tenant isolation, sandboxing, resource quotas, or durable artifact storage. A production service must not execute arbitrary user commands in a shared worker container. It needs isolated ephemeral workspaces/containers, strict identity and authorization, CPU/memory/time limits, secret isolation, auditability, process-tree termination, and a hardened network boundary.

The Compose port binds to loopback. Do not change it to a public interface for an internet-facing deployment.
