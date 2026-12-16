#!/usr/bin/env bash
set -euo pipefail

RENDER_URL="${1:-${RENDER_URL:-}}"
VERCEL_URL="${2:-${VERCEL_URL:-}}"
SUPABASE_URL="${3:-${SUPABASE_URL:-}}"

RENDER_URL="${RENDER_URL%/}"
VERCEL_URL="${VERCEL_URL%/}"
SUPABASE_URL="${SUPABASE_URL%/}"

if [[ -z "$RENDER_URL" || -z "$VERCEL_URL" || "$RENDER_URL" == *"<paste>"* || "$VERCEL_URL" == *"<paste>"* ]]; then
  printf 'Usage: RENDER_URL=<render-url> VERCEL_URL=<vercel-url> [SUPABASE_URL=<supabase-url>] %s\n' "$0" >&2
  exit 2
fi

PASS_COUNT=0
FAIL_COUNT=0

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

pass() {
  PASS_COUNT=$((PASS_COUNT + 1))
  printf 'PASS: %s\n' "$1"
}

fail() {
  FAIL_COUNT=$((FAIL_COUNT + 1))
  printf 'FAIL: %s\n' "$1" >&2
}

# Helper: print single 3-digit HTTP status cleanly (returns 000 on connection failure)
fetch_code() {
  local out
  if ! out="$(curl -sS -m 15 -o /dev/null -w '%{http_code}' "$@" 2>/dev/null)"; then
    printf '000'
    return 0
  fi
  printf '%s' "${out:0:3}"
}

header_value() {
  local headers_file="$1"
  local target_name="$2"
  python3 - "$headers_file" "$target_name" <<'PY'
import sys
path, target = sys.argv[1], sys.argv[2].lower()
with open(path, "r", encoding="utf-8", errors="replace") as f:
    for line in f:
        if ":" in line:
            k, v = line.split(":", 1)
            if k.strip().lower() == target:
                print(v.strip())
                break
PY
}

# 1. /health with cold-start retry up to 90s
health_ok=0
deadline=$((SECONDS + 90))
attempt=0
while [[ $SECONDS -le $deadline ]]; do
  attempt=$((attempt + 1))
  health_body="$TMP_DIR/health.body"
  health_headers="$TMP_DIR/health.headers"
  health_code="$(curl -sS -m 15 -o "$health_body" -D "$health_headers" -w '%{http_code}' "${RENDER_URL}/health" 2>/dev/null || true)"
  health_code="${health_code:0:3}"
  health_code="${health_code:-000}"
  if [[ "$health_code" == "200" ]] && python3 - "$health_body" <<'PY' 2>/dev/null
import json, sys
with open(sys.argv[1], "r", encoding="utf-8") as f:
    data = json.load(f)
assert data.get("status") == "ok" and data.get("database") == "connected"
PY
  then
    health_ok=1
    break
  fi
  sleep 3
done

if [[ $health_ok -eq 1 ]]; then
  pass "Render /health returned 200 ok (attempt ${attempt})"
else
  fail "Render /health did not return healthy 200 JSON within 90s"
fi

# 2. /docs, /redoc, /openapi.json disabled in production (404)
for doc_path in "/docs" "/redoc" "/openapi.json"; do
  doc_code="$(fetch_code "${RENDER_URL}${doc_path}")"
  if [[ "$doc_code" == "404" ]]; then
    pass "Production ${doc_path} disabled (404)"
  else
    fail "Production ${doc_path} expected 404, got ${doc_code}"
  fi
done

# 3. Admin route without auth cookie/token returns 401
admin_code="$(fetch_code "${RENDER_URL}/api/admin/auth/me")"
if [[ "$admin_code" == "401" ]]; then
  pass "Unauthenticated /api/admin/auth/me returns 401"
else
  fail "Unauthenticated /api/admin/auth/me expected 401, got ${admin_code}"
fi

# 4. Anonymous /api/papers returns only published items
papers_body="$TMP_DIR/papers.json"
papers_code="$(curl -sS -m 20 -o "$papers_body" -w '%{http_code}' "${RENDER_URL}/api/papers" 2>/dev/null || true)"
papers_code="${papers_code:0:3}"
papers_code="${papers_code:-000}"
if [[ "$papers_code" == "200" ]] && python3 - "$papers_body" <<'PY' 2>/dev/null
import json, sys
with open(sys.argv[1], "r", encoding="utf-8") as f:
    items = json.load(f)
assert isinstance(items, list)
assert all(item.get("is_published") is True for item in items)
PY
then
  pass "Anonymous GET /api/papers returns 200 with published-only items"
else
  fail "Anonymous GET /api/papers failed published-only validation (HTTP ${papers_code})"
fi

# 5. CORS preflight: allow Vercel origin, deny https://evil.example
cors_ok_headers="$TMP_DIR/cors_ok.headers"
cors_ok_code="$(curl -sS -m 15 -o /dev/null -D "$cors_ok_headers" -w '%{http_code}' \
  -X OPTIONS \
  -H "Origin: ${VERCEL_URL}" \
  -H "Access-Control-Request-Method: GET" \
  -H "Access-Control-Request-Headers: Content-Type" \
  "${RENDER_URL}/api/papers" 2>/dev/null || true)"
cors_ok_code="${cors_ok_code:0:3}"
cors_ok_code="${cors_ok_code:-000}"
cors_allow_origin="$(header_value "$cors_ok_headers" "access-control-allow-origin")"
if [[ "$cors_ok_code" == "200" && "$cors_allow_origin" == "$VERCEL_URL" ]]; then
  pass "CORS preflight allows ${VERCEL_URL}"
else
  fail "CORS preflight failed for ${VERCEL_URL} (HTTP ${cors_ok_code}, Allow-Origin='${cors_allow_origin}')"
fi

cors_bad_headers="$TMP_DIR/cors_bad.headers"
cors_bad_code="$(curl -sS -m 15 -o /dev/null -D "$cors_bad_headers" -w '%{http_code}' \
  -X OPTIONS \
  -H "Origin: https://evil.example" \
  -H "Access-Control-Request-Method: GET" \
  "${RENDER_URL}/api/papers" 2>/dev/null || true)"
cors_bad_code="${cors_bad_code:0:3}"
cors_bad_code="${cors_bad_code:-000}"
cors_bad_origin="$(header_value "$cors_bad_headers" "access-control-allow-origin")"
if [[ "$cors_bad_code" =~ ^(400|403|404|405)$ && -z "$cors_bad_origin" ]]; then
  pass "CORS preflight denies https://evil.example (HTTP ${cors_bad_code})"
else
  fail "CORS preflight did not reject https://evil.example (HTTP ${cors_bad_code}, Allow-Origin='${cors_bad_origin}')"
fi

# 6. Security headers on Render API & Vercel frontend
api_nosniff="$(header_value "$TMP_DIR/health.headers" "x-content-type-options")"
api_xfo="$(header_value "$TMP_DIR/health.headers" "x-frame-options")"
api_csp="$(header_value "$TMP_DIR/health.headers" "content-security-policy")"
api_ref="$(header_value "$TMP_DIR/health.headers" "referrer-policy")"
api_hsts="$(header_value "$TMP_DIR/health.headers" "strict-transport-security")"
if [[ "$api_nosniff" == "nosniff" && "$api_xfo" == "DENY" && "$api_csp" == *"frame-ancestors 'none'"* && -n "$api_ref" && ( "$RENDER_URL" != https://* || "$api_hsts" == max-age=* ) ]]; then
  pass "Render API security headers present"
else
  fail "Render API missing expected security headers"
fi

fe_headers="$TMP_DIR/frontend.headers"
fe_code="$(curl -sS -m 20 -o /dev/null -D "$fe_headers" -w '%{http_code}' "${VERCEL_URL}/" 2>/dev/null || true)"
fe_code="${fe_code:0:3}"
fe_code="${fe_code:-000}"
fe_nosniff="$(header_value "$fe_headers" "x-content-type-options")"
fe_xfo="$(header_value "$fe_headers" "x-frame-options")"
fe_csp="$(header_value "$fe_headers" "content-security-policy")"
fe_ref="$(header_value "$fe_headers" "referrer-policy")"
fe_perm="$(header_value "$fe_headers" "permissions-policy")"
if [[ "$fe_code" == "200" && "$fe_nosniff" == "nosniff" && "$fe_xfo" == "DENY" && -n "$fe_csp" && "$fe_csp" != *"unsafe-eval"* && -n "$fe_ref" && -n "$fe_perm" ]]; then
  pass "Vercel frontend responds 200 with expected security headers and no unsafe-eval"
else
  fail "Vercel frontend header check failed (HTTP ${fe_code})"
fi

# 7. Raw Supabase bucket URL for a private file must be denied
raw_public_url=""
raw_direct_url=""
first_paper_id="$(python3 - "$papers_body" <<'PY' 2>/dev/null || true
import json, sys
with open(sys.argv[1], "r", encoding="utf-8") as f:
    items = json.load(f)
if isinstance(items, list) and items:
    print(items[0].get("id", ""))
PY
)"

if [[ -n "$first_paper_id" ]]; then
  pdf_headers="$TMP_DIR/pdf.headers"
  pdf_code="$(curl -sS -m 15 -o /dev/null -D "$pdf_headers" -w '%{http_code}' "${RENDER_URL}/api/papers/${first_paper_id}/pdf" 2>/dev/null || true)"
  pdf_loc="$(header_value "$pdf_headers" "location")"
  if [[ "${pdf_code:0:3}" == "307" && "$pdf_loc" == *"/storage/v1/object/sign/"* ]]; then
    raw_public_url="$(python3 -c 'import sys; u=sys.argv[1].split("?",1)[0]; print(u.replace("/storage/v1/object/sign/", "/storage/v1/object/public/", 1))' "$pdf_loc")"
    raw_direct_url="$(python3 -c 'import sys; u=sys.argv[1].split("?",1)[0]; print(u.replace("/storage/v1/object/sign/", "/storage/v1/object/", 1))' "$pdf_loc")"
  fi
fi

if [[ -z "$raw_public_url" && -n "$SUPABASE_URL" ]]; then
  raw_public_url="${SUPABASE_URL}/storage/v1/object/public/pyq-papers/__smoke_private_check__.pdf"
  raw_direct_url="${SUPABASE_URL}/storage/v1/object/pyq-papers/__smoke_private_check__.pdf"
fi

if [[ -z "$raw_public_url" ]]; then
  fail "Raw Supabase bucket denial could not be checked (no 307 signed redirect and SUPABASE_URL unset)"
else
  raw_code="$(fetch_code "$raw_public_url")"
  auth_raw_code="$(fetch_code "$raw_direct_url")"
  if [[ "$raw_code" =~ ^(400|401|403|404)$ && "$auth_raw_code" =~ ^(400|401|403|404)$ ]]; then
    pass "Raw Supabase bucket URL denied anonymously (public=${raw_code}, direct=${auth_raw_code})"
  else
    fail "Raw Supabase bucket URL not denied as expected (public=${raw_code}, direct=${auth_raw_code})"
  fi
fi

printf '\nSummary: %d passed, %d failed\n' "$PASS_COUNT" "$FAIL_COUNT"
if [[ $FAIL_COUNT -gt 0 ]]; then
  exit 1
fi
