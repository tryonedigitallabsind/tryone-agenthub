# API

JSON over HTTP under `/api`. The full schema is at `/api/openapi.json`.

**Authentication:** the web app uses a session cookie and sends `X-AgentHub-Client: web` on changes. Scripts use an API token (Security screen) as `Authorization: Bearer <token>`. API tokens cannot approve actions.

| Area | Endpoints |
|---|---|
| Health | `GET /api/health` |
| Account | `GET /api/auth/state`, `POST /api/auth/register · login · logout`, `GET/POST /api/auth/tokens`, `DELETE /api/auth/tokens/{id}` |
| Agents | `GET/POST /api/agents`, `GET/PUT/DELETE /api/agents/{id}`, `POST …/activate · deactivate · duplicate`, `GET/DELETE …/history` |
| Workflows | `GET/POST /api/workflows`, `GET/PUT/DELETE /api/workflows/{id}` |
| Tasks | `GET/POST /api/tasks`, `GET/DELETE /api/tasks/{id}`, `POST …/pause · resume · start · cancel · retry` |
| Approvals | `GET /api/approvals`, `POST /api/approvals/{id}` `{"approve": true}` |
| Tools | `GET /api/tools`, `PATCH /api/tools/{id}`, `POST /api/tools/{id}/run` (read-only tools) |
| Memory and files | `GET/POST /api/memory`, `PUT/DELETE /api/memory/{id}`, `GET/POST /api/files`, `DELETE /api/files/{name}` |
| Models | `GET/POST /api/models`, `GET /api/models/status`, `DELETE /api/models/{id}` |
| Monitoring | `GET /api/dashboard · logs · audit · settings · export`, `PUT /api/settings/retention` |

```bash
curl -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"agent_id": 1, "input": {"text": "hello"}}' http://localhost:8000/api/tasks
```
