# API reference

Base path: `/api/v1`. Interactive docs (Swagger UI): **`/api/docs`**. ReDoc: `/api/redoc`. OpenAPI JSON: `/api/openapi.json`.

## Conventions

- **Auth:** `Authorization: Bearer <access_token>` (15-minute JWT). Refresh with `POST /auth/refresh`, which reads the
  httpOnly `iq_refresh` cookie (path `/api/v1/auth`, SameSite=Strict) and rotates it. Non-browser clients can send
  `X-Token-Delivery: body` on login/refresh to also get the refresh token in the JSON body, and then pass it back
  as `{"refresh_token": "..."}`.
- **Tenancy:** every data route is under `/workspaces/{workspace_id}`. Non-members get **404** (no existence leak).
  The minimum role per route is `viewer`, `analyst` or `workspace_admin`.
- **Errors:** `{"detail": "..."}` with 4xx codes. 422 for validation, 429 with `Retry-After` when rate limited.
- **Pagination:** `?page=1&page_size=25` → `{items, total, page, page_size}`.

## Endpoints

### Authentication `/auth`
| Method | Path | Notes |
|---|---|---|
| POST | `/auth/register` | `{email, full_name, password}`. The first account becomes super admin. |
| POST | `/auth/login` | `{email, password}` → `{access_token, expires_in, user}` + refresh cookie |
| POST | `/auth/refresh` | rotates the refresh token. Reusing an old token revokes the whole family. |
| POST | `/auth/logout` | revokes the refresh token, clears the cookie |
| POST | `/auth/forgot-password` | identical response whether or not the account exists |
| POST | `/auth/reset-password` | `{token, new_password}`. Single-use; revokes sessions. |
| POST | `/auth/change-password` | `{current_password, new_password}` |
| GET | `/auth/me` | current user |

### Users & administration
| Method | Path | Role |
|---|---|---|
| PATCH | `/users/me` | self: `full_name`, `job_title`, `theme` |
| GET | `/admin/users?q=` | super admin |
| PATCH | `/admin/users/{id}` | super admin: `role`, `is_active` (cannot demote/deactivate self) |
| GET | `/admin/stats` | super admin |
| GET | `/admin/audit-logs` | super admin |

### Workspaces `/workspaces`
| Method | Path | Role |
|---|---|---|
| GET / POST | `/workspaces` | any user (list own / create → creator is workspace admin) |
| GET / PATCH / DELETE | `/workspaces/{id}` | viewer / admin / admin |
| GET / POST | `/workspaces/{id}/members` | viewer / admin (`{email, role}`) |
| PATCH / DELETE | `/workspaces/{id}/members/{member_id}` | admin (last admin is protected) |
| GET | `/workspaces/{id}/activity` | viewer |

### Uploads & datasets `/workspaces/{id}`
| Method | Path | Role | Notes |
|---|---|---|---|
| POST | `/uploads` | analyst | multipart `file`: validates signature/size, stages the file, returns preview, sheets, inferred columns and `duplicate_of` |
| GET | `/uploads/{upload_id}/preview?sheet=` | analyst | preview another worksheet |
| POST | `/uploads/{upload_id}/import` | analyst | `{name, description?, sheet?, allow_duplicate}` → dataset (`processing` → `ready`) |
| GET | `/uploads/history` | viewer | |
| GET | `/datasets` | viewer | paginated, with row count, quality score and kind |
| GET / PATCH / DELETE | `/datasets/{ds}` | viewer / analyst / analyst | detail includes columns |
| GET | `/datasets/{ds}/versions` | viewer | |
| POST | `/datasets/{ds}/reimport` | analyst | re-parse the stored original file into a new version (older versions kept) |
| GET | `/datasets/{ds}/preview?offset&limit&search&sort&version_id` | viewer | server-side paging |
| GET | `/datasets/{ds}/profile` | viewer | full profile of the current (or a given) version |
| PUT | `/datasets/{ds}/metric-config` | analyst | manual business-role mapping (revenue, cost, date…) |
| GET | `/datasets/{ds}/download?version_id&original` | viewer | original file or a version as CSV |
| GET | `/jobs/{job_id}` | viewer | background job status |

### Cleaning `/workspaces/{id}/datasets/{ds}/cleaning`
| Method | Path | Role |
|---|---|---|
| GET | `/operations` | viewer: catalogue of 11 operations |
| GET | `/issues` | viewer: detected problems with suggested operations |
| POST | `/preview` | analyst: `{operation, params}` → before/after summary and sample (no write) |
| POST | `/apply` | analyst: creates a new version and logs the operation |
| GET | `/history` | viewer |
| POST | `/revert` | analyst: `{version_id}`, makes an older version current (non-destructive) |
| GET | `/outliers?column=` | viewer: IQR / z-score investigation |

### Analytics `/workspaces/{id}/analytics`
| Method | Path | Notes |
|---|---|---|
| GET | `/overview` | workspace KPIs from the best sales and expense datasets |
| POST | `/query` | `{dataset_id, dimensions[], date_dimension{column,grain}, measures[{column,agg}], filters[], date_range, sort, limit}` → `{columns, rows, sql}`. Identifiers are validated, values are bound. |
| GET | `/datasets/{ds}/kpis` | dataset KPIs |
| GET | `/datasets/{ds}/stats?column=` | descriptive statistics and percentiles |
| GET | `/datasets/{ds}/correlation` | Pearson matrix and strongest pairs |
| GET | `/datasets/{ds}/distinct?column=` | distinct values with counts |

### Dashboards `/workspaces/{id}/dashboards`
| Method | Path | Role |
|---|---|---|
| GET / POST | `` | viewer / analyst |
| GET / PUT / DELETE | `/{dash}` | viewer / analyst / analyst. PUT replaces widgets (each widget: `dataset_id, title, chart_type, config, width, drill_hierarchy`) |
| POST | `/{dash}/duplicate` | analyst |
| GET | `/{dash}/export` | viewer: portable JSON |
| POST | `/import` | analyst |
| POST | `/{dash}/data` | viewer: `{filters[], date_range}` → `{widget_id: result}` |

Every widget dataset must belong to the same workspace; this is validated on create and update.

### AI analyst `/workspaces/{id}/ai`
| Method | Path | Notes |
|---|---|---|
| GET | `/status` | provider, availability, model, supported fallback questions |
| GET / POST | `/conversations` | per-user conversations |
| GET / DELETE | `/conversations/{c}` | |
| POST | `/conversations/{c}/messages` | `{question, dataset_ids?}` → assistant message whose payload has `engine` (`llm`/`deterministic`), `answer`, `plan`, `calculation`, `sql`, `columns`, `rows`, `chart`, `followups`, `warning`, `unanswerable` |
| GET | `/executive-summary` | `facts` (computed) kept separate from `ai_narrative` |
| GET / POST | `/saved-queries` | |

### Insights & ML `/workspaces/{id}`
| Method | Path | Notes |
|---|---|---|
| GET | `/insights` | `{insights[], counts}`, each with evidence and a suggested investigation |
| POST | `/anomalies` | analyst: `{dataset_id, features?, contamination, date_column?}` |
| GET | `/anomalies`, `/anomalies/{id}` | |
| POST | `/forecasts` | analyst: `{dataset_id, target_column?, date_column?, frequency: month\|week\|day, horizon}`. Returns `status: insufficient_data` instead of a forecast when history is too short. |
| GET | `/forecasts`, `/forecasts/{id}` | |

### Reports `/workspaces/{id}/reports`
| Method | Path | Role |
|---|---|---|
| GET | `/sections` | viewer |
| POST | `` | analyst: `{title, format: pdf\|xlsx\|csv, sections[]}` |
| GET | `` | viewer: history |
| GET | `/{r}/download` | viewer |
| DELETE | `/{r}` | analyst |

### System
`GET /api/health` → `{status, app, environment}`.
