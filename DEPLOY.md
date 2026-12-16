# Vidyapeethh Deployment Guide (Free-Tier Architecture)

Target infrastructure (₹0 / Free Tiers):
- **Frontend:** Vercel Hobby (`Next.js`) — browser calls relative `/api/*` only; Next.js proxies `/api/:path*` to Render via `BACKEND_URL`.
- **Backend:** Render Free Web Service (`FastAPI` + `uvicorn --workers 1`, 512 MB RAM).
- **Database & Storage:** Supabase Free (`PostgreSQL` via **Session Pooler** port `5432` + private `pyq-papers` and `syllabi` buckets).

---

## 1. Database & Migration Strategy (Supabase Free)

### Why Session Pooler (Port `5432`) — NOT Transaction Pooler (`6543`)
- Render outbound networking requires an **IPv4-compatible** Supabase host (`aws-0-<region>.pooler.supabase.com`), because the direct `db.<ref>.supabase.co` endpoint may resolve to IPv6 only.
- Use the **Session Pooler** (`port 5432`, username `postgres.<project-ref>`, `?sslmode=require`) rather than Transaction Mode (`port 6543`), because Alembic advisory/DDL locks and `psycopg` prepared statements require session-level connection state.
- Never hardcode or guess the pooler hostname — copy the exact **Session Pooler** URI from **Supabase Dashboard -> Project Settings -> Database -> Connection string**.

### Manual Pre-Deploy Migrations
Render’s free tier does not support Pre-Deploy Commands, and the FastAPI process does not run migrations on boot. Run migrations **manually from your local machine** before deploying any schema change:

```bash
cd backend
export DATABASE_URL="postgresql+psycopg://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require"
.venv/bin/python scripts/check_db.py
.venv/bin/alembic upgrade head
.venv/bin/python scripts/check_db.py
```

Expected output after migration:
- `SELECT 1: ok`
- `Alembic revision: d8e9f0a1b2c3` (or current `HEAD`)

### Row Level Security (RLS) Lockdown SQL
Because Supabase exposes `public.*` over PostgREST (`anon` key), **every table in `public` must have RLS enabled with zero `anon`/`authenticated` policies**. FastAPI connects with `DATABASE_URL` (table owner / direct connection) and uses the backend-only `SUPABASE_SERVICE_ROLE_KEY` for Storage, so backend functionality is unaffected.

*(Note: Alembic migration `c7d8e9f0a1b2` already applies RLS and revokes `PUBLIC`/`anon`/`authenticated` grants on all 17 tables. Run the SQL below in **Supabase Dashboard -> SQL Editor** as an extra guarantee if any new tables are added.)*

```sql
DO $$
DECLARE
    tbl record;
BEGIN
    FOR tbl IN
        SELECT tablename
        FROM pg_tables
        WHERE schemaname = 'public'
    LOOP
        EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY;', tbl.tablename);
        EXECUTE format('REVOKE ALL ON TABLE public.%I FROM PUBLIC;', tbl.tablename);
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
            EXECUTE format('REVOKE ALL ON TABLE public.%I FROM anon;', tbl.tablename);
        END IF;
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
            EXECUTE format('REVOKE ALL ON TABLE public.%I FROM authenticated;', tbl.tablename);
        END IF;
    END LOOP;
END $$;
```

Verify RLS is enabled on **all** `public` tables (`rowsecurity` must be `true` for every row):

```sql
SELECT tablename, rowsecurity
FROM pg_tables
WHERE schemaname = 'public'
ORDER BY tablename;
```

### Private Storage Buckets & PDF Migration
1. In **Supabase Dashboard -> Storage**, create two **private** (non-public) buckets:
   - `pyq-papers`
   - `syllabi`
2. If migrating existing local PDFs (`backend/uploads/`) to Supabase Storage, run from `backend/` with production storage env vars set:
   ```bash
   .venv/bin/python -m app.services.storage_migration
   .venv/bin/python -m app.services.storage_migration --execute --report-json storage-migration-report.json
   ```

---

## 2. Render Backend Settings (`vidyapeethh-staging-api`)

Create a **Web Service** linked to your GitHub repository:

- **Service Name:** `vidyapeethh-staging-api` *(see Section 4 if renamed)*
- **Instance Type:** `Free` (512 MB RAM)
- **Region:** Closest to your Supabase database region (e.g., `Singapore` for Asia South / Mumbai Supabase)
- **Branch:** `main`
- **Auto-Deploy:** `On`
- **Root Directory:** `backend`
- **Build Command:** `pip install -r requirements.lock`
- **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1`
- **Health Check Path:** `/health`

### Render Environment Variables

| Variable | Value / Format | Secret? | Notes |
|---|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://postgres.<ref>:<pw>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require` | **YES (Secret)** | Session Pooler URI (port `5432`) with SSL required |
| `JWT_SECRET_KEY` | `<32+ random chars, >= 8 unique chars>` | **YES (Secret)** | Generate via `openssl rand -base64 36` |
| `SUPABASE_URL` | `https://<project-ref>.supabase.co` | No | Supabase project HTTPS URL |
| `SUPABASE_SERVICE_ROLE_KEY` | `eyJ...` or `sb_secret_...` | **YES (Secret)** | Backend-only storage credential (never expose to frontend) |
| `GEMINI_API_KEY` | `<google-ai-studio-key>` | **YES (Secret)** | Primary Vision extraction & answer generation |
| `STORAGE_BACKEND` | `supabase` | No | Prevents ephemeral-disk loss on Render restarts |
| `SUPABASE_PAPERS_BUCKET` | `pyq-papers` | No | Private PYQ PDF bucket |
| `SUPABASE_SYLLABI_BUCKET` | `syllabi` | No | Private syllabus PDF bucket |
| `APP_ENV` | `production` | No | Disables `/docs`, `/redoc`, `/openapi.json`; enforces SSL/CORS/HSTS |
| `DEBUG` | `false` | No | Ensures debug features remain disabled |
| `OCR_ENABLED` | `false` | No | Render free tier has no `apt-get`/Tesseract; avoids OCR crashes |
| `WEB_CONCURRENCY` | `1` | No | Keeps 1 worker (~147 MB idle RSS) & consistent in-memory rate limits |
| `PYTHON_VERSION` | `3.12.7` | No | Matches repo-root `.python-version` |
| `ALLOWED_HOSTS` | `vidyapeethh-staging-api.onrender.com,*.onrender.com` | No | No wildcard `*`; prevents Host-header spoofing |
| `CORS_ORIGINS` | `https://vidyapeethh-staging.vercel.app` | No | Exact Vercel origin(s), bare `https://host`, **no trailing `/`** |
| `TRUST_PROXY_HEADERS` | `true` | No | Trusts Render reverse-proxy CIDRs (`10.0.0.0/8`, `100.64.0.0/10`, etc.) and parses `X-Forwarded-For` right-to-left so login rate limiting sees the real client IP without trusting client-spoofed leftmost entries |

---

## 3. Vercel Frontend Settings (`vidyapeethh-staging`)

Import the GitHub repository in **Vercel Dashboard**:

- **Project Name:** `vidyapeethh-staging` *(see Section 4 if renamed)*
- **Framework Preset:** `Next.js`
- **Root Directory:** `frontend`
- **Build Command:** Default (`npm run build`)
- **Output Directory:** Default (`.next`)

### Vercel Environment Variables

| Variable | Value | Environments | Notes |
|---|---|---|---|
| `BACKEND_URL` | `https://vidyapeethh-staging-api.onrender.com` | **Production** and **Preview** | Server-only (`next.config.ts` rewrites + `/api/admin-session/*`). Build fails cleanly if missing in production. **No trailing `/`.** |

> [!IMPORTANT]
> **Never store any secret or API key in `NEXT_PUBLIC_*`.** Browser requests use relative `/api/...` paths only.

### Proxy Upload Size Note (Important)
- Backend `MAX_PDF_UPLOAD_BYTES` remains `20 MB` (`20971520`), and the admin frontend rejects files over `20 MB` before sending.
- **Must test live after deploy:** Admin uploads go through Vercel’s `/api/*` rewrite. Vercel Hobby imposes payload size limits (~4.5 MB on Serverless Functions; verify large rewrite payloads live). If uploads above ~4.5 MB fail through the Vercel proxy, implement direct browser-to-Supabase signed upload URLs (`createSignedUploadUrl`) as the fallback.

---

## 4. Service Naming & Random Domain Suffix Checklist

If `vidyapeethh-staging-api` or `vidyapeethh-staging` already has a random suffix assigned by Render or Vercel, update **these 3 variables** and redeploy:

1. **Render `CORS_ORIGINS`** -> set to exact Vercel URL (e.g., `https://vidyapeethh-staging-xyz.vercel.app`).
2. **Render `ALLOWED_HOSTS`** -> include the exact Render hostname (e.g., `vidyapeethh-staging-api-abc.onrender.com,*.onrender.com`).
3. **Vercel `BACKEND_URL`** -> set to exact Render URL (e.g., `https://vidyapeethh-staging-api-abc.onrender.com`), then **redeploy Vercel** (`next.config.ts` compiles rewrites at build time).

---

## 5. Post-Deploy Smoke Test & Rollback

### Post-Deploy Verification
1. `curl -i https://<render-url>/health` -> `200 {"status":"ok","database":"connected"}`.
2. `curl -i https://<render-url>/docs` and `/openapi.json` -> `404 Not Found`.
3. Open `https://<vercel-url>/` -> subjects load (or show `"Server is waking up, this can take up to a minute."` banner if Render is cold-starting, then succeed).
4. Open a paper `/papers/<id>` -> embedded PDF `<iframe>` renders cleanly and **Download Original PDF** downloads a valid PDF.
5. Open `/admin` -> log in, hard-refresh page (`F5`) to confirm `HttpOnly; Secure; SameSite=Lax` cookie persists, preview a syllabus source PDF, test a small upload, and log out.
6. Confirm zero CSP/console errors in Chrome DevTools.

### Rollback
- **Frontend:** **Vercel Dashboard -> Deployments -> previous green deployment -> Promote to Production**.
- **Backend:** **Render Dashboard -> Events -> previous green deploy -> Rollback** (remember Vercel expects `/api/*` endpoints unchanged).
- **Database (only if a schema change caused failure):** run `.venv/bin/alembic downgrade -1` from your local machine against the Session Pooler `DATABASE_URL` before rolling back backend code.

---

## 6. Optional Keep-Warm Ping (UptimeRobot)

- You may configure an **UptimeRobot** HTTP monitor hitting `https://<render-url>/health` every **5 minutes** to avoid 30–60s cold starts.
- **Free-tier quota caveat:** Render Free includes **750 free instance-hours/month** shared across all free web services on your account. Keeping one service continuously awake uses ~720–744 hours/month, leaving effectively zero free hours for a second service on the same account.
