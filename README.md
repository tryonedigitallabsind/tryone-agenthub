<p><img src="frontend/public/logo.webp" alt="Tryone Digital Labs" width="180"></p>

# TRYONE AgentHub

**Create. Connect. Orchestrate.** A free, local-first AI agent framework by [Tryone Digital Labs](https://www.tryonedigitallabsind.com/). MIT licensed.

![Visual orchestration builder](docs/screenshots/builder.png)

AgentHub runs on your own computer and is useful **without any AI model or paid API**. Agents in *rules mode* follow steps you define. If you install [Ollama](https://ollama.com) and a model yourself, agents in *model mode* can let that local model choose among the tools you approved. **No language model is included.**

## What it does

- Agents: create, edit, duplicate, switch on/off; roles, instructions, limits, memory settings, run history
- 15 built-in tools (calculator, date/time, text, JSON, CSV, document search, file read/delete, data extraction, restricted HTTP, tasks, handoff, memory). Each tool an agent may use is ticked explicitly
- Visual builder: agent, tool and condition nodes; output mapping; save, run and see the path taken
- Human approval before external requests and destructive file actions, with an audit log
- Per-agent memory with expiry, search, edit, delete and JSON backup
- Dashboard, task manager (pause, resume, cancel, retry) and step-by-step execution logs
- Plugin tools

## Quick start (Docker)

```bash
git clone https://github.com/tryonedigitallabsind/tryone-agenthub
cd tryone-agenthub
docker compose up -d --build
```

Open http://localhost:8000 and create the first account (it becomes the administrator). Eight example agents and one example workflow are added for you.

## Without Docker

See [docs/INSTALL.md](docs/INSTALL.md). Needs Python 3.11+ and Node 22+.

## Documentation

[Install](docs/INSTALL.md) · [Creating agents](docs/AGENTS.md) · [Ollama setup](docs/OLLAMA.md) · [Writing tools](docs/TOOLS.md) · [API](docs/API.md) · [Architecture](docs/ARCHITECTURE.md) · [Security](SECURITY.md)

## Tests

```bash
cd backend && pip install -r requirements-dev.txt && pytest
cd ../frontend && npm ci && npm run typecheck && npm test && npm run build
cd ../e2e && npm ci && npx playwright install chromium && npx playwright test
```

## Known limitations

- One server process; background workers are threads inside it. Not built for many servers.
- SQLite is the tested database.
- Model mode was tested against a simulated Ollama, not a real model. Answer quality depends on the model you choose.
- The database and uploaded files are **not encrypted**. Use disk encryption for sensitive data.
- No password reset, two-factor login or user management screen.
- Log retention and memory expiry are cleaned up when the server starts.
- A tool that runs past its time limit is reported as failed, but its thread cannot be forcibly stopped.
- No independent security audit. Do not expose it to the internet without HTTPS and your own review.
