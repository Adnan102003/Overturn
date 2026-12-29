# Overturn — API Specification

Full interactive OpenAPI 3.1 schema is served automatically at `/docs` and `/openapi.json`.

## Route Groups
- **System:** `GET /api/v1/health`, `GET /api/v1/ready`
- **Auth:** `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `POST /api/v1/auth/refresh`, `POST /api/v1/auth/logout`, `GET /api/v1/auth/me`, `PATCH /api/v1/auth/me`, `POST /api/v1/auth/change-password`
- **Workspaces:** `GET/POST /api/v1/workspaces`, `GET/PATCH /api/v1/workspaces/{wid}`, `GET/POST /api/v1/workspaces/{wid}/members`, `DELETE /api/v1/workspaces/{wid}/members/{uid}`
- **Documents:** `GET/POST .../collections`, `GET .../documents`, `POST .../documents/upload`, `POST .../documents/upload-text`, `GET .../documents/{id}`, `POST .../documents/{id}/replace`, `POST .../documents/{id}/permissions`, `POST .../documents/{id}/archive`, `DELETE .../documents/{id}`
- **RAG & Answers:** `POST .../ask`, `GET .../conversations`, `GET .../answers`, `GET .../answers/{id}`, `POST .../answers/{id}/toggle-watch`, `POST .../answers/{id}/revisions`, `POST .../answers/{id}/revisions/{vid}/approve`, `POST .../answers/{id}/revisions/{vid}/restore`
- **Claims & Graph:** `GET .../claims`, `GET .../claims/graph`, `GET .../claims/{id}`, `POST .../claims/dependencies`
- **Defeater Index:** `GET .../defeaters`, `GET .../defeaters/stats`, `POST .../defeaters/compile/{claim_id}`, `GET .../defeaters/audits`, `POST .../defeaters/audits/{id}/review`
- **Alerts & Notifications:** `GET .../alerts`, `GET .../alerts/{id}`, `POST .../alerts/{id}/acknowledge`, `POST .../alerts/{id}/dismiss`, `POST .../alerts/{id}/verdict`, `GET .../notifications`, `POST .../notifications/{id}/read`
- **Overview & Demo:** `GET .../overview`, `POST .../demo/seed`
- **Research:** `GET /api/v1/research/datasets`, `POST /api/v1/research/experiments/run`, `GET /api/v1/research/experiments`, `POST /api/v1/research/ablations/run`
- **Integrations:** `GET/POST/DELETE .../api-keys`, `POST /api/v1/integrations/answers`, `POST /api/v1/integrations/claims`, `POST /api/v1/integrations/events/document-updated`, `POST /api/v1/integrations/verify`, `GET /api/v1/integrations/alerts`
- **Admin:** `GET /api/v1/admin/users`, `PATCH /api/v1/admin/users/{id}`, `GET /api/v1/admin/jobs`, `POST /api/v1/admin/jobs/process`, `POST /api/v1/admin/jobs/{id}/retry`, `GET /api/v1/admin/audit-logs`, `GET /api/v1/admin/settings`, `PUT /api/v1/admin/settings/{key}`, `GET /api/v1/admin/stats`
