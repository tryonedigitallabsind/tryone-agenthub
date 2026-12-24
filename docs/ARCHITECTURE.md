# Architecture

```
React + Vite UI ── /api ──> FastAPI ──> SQLite (SQLAlchemy, Alembic)
                              │
                     worker threads (the database is the queue)
                              │
                  engine ──> tool registry ──> files / restricted HTTP / memory
                     └─────> Ollama adapter (optional)
```

- `backend/app/engine.py` runs agents and workflows. Each finished step is stored, so a run paused for approval resumes without repeating completed steps or model turns.
- An approval is tied to the exact tool and arguments; changed arguments need a new approval.
- `net.py` allows ports 80/443 to public addresses, pins the checked IP, follows no redirects and caps response size.
- `files.py` keeps each user inside their own folder.

## Database
Users, sessions and tokens; agents, agent configurations, tools, agent–tool grants; tasks and task steps; workflows, nodes and connections; memory entries and conversations; approvals; execution logs; model configurations; audit logs; application settings. See `backend/app/models.py` and `backend/alembic/`.
