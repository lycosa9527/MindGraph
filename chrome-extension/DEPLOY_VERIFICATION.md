# Backend deploy verification (test / www)

Run after deploying current MindGraph backend + Alembic migrations to **test.mindspringedu.com** and **www.mindspringedu.com**.

Replace `BASE`, `ACCOUNT`, and `MGAT` with values from extension Settings.

## 1. Document Summary API

The extension **Generate** tab no longer calls this API; canvas Document Summary still does. Smoke-test that packages are deployed:

```bash
curl -sS -o /dev/null -w "%{http_code}\n" \
  -H "Authorization: Bearer MGAT" \
  -H "X-MG-Account: ACCOUNT" \
  -H "X-MG-Client: chrome-extension" \
  "https://BASE/api/doc-summary/packages"
```

Expected: **200** (not 404).

## 2. MindMate auth + stream endpoint reachability

```bash
curl -sS -o /dev/null -w "%{http_code}\n" \
  -H "Authorization: Bearer MGAT" \
  -H "X-MG-Account: ACCOUNT" \
  -H "X-MG-Client: chrome-extension" \
  "https://BASE/api/auth/me"
```

Expected: **200**.

```bash
curl -sS -o /dev/null -w "%{http_code}\n" \
  -H "Authorization: Bearer MGAT" \
  -H "X-MG-Account: ACCOUNT" \
  -H "Content-Type: application/json" \
  -H "X-MG-Client: chrome-extension" \
  -d '{"message":"ping","user_id":"test","conversation_id":null}' \
  "https://BASE/api/ai_assistant/stream"
```

Expected: **200** with `text/event-stream` (not 502 from proxy timeout).

**CSRF / session cookies:** The extension uses `credentials: 'omit'` on mgat requests so a prior web login on the same host does not attach `access_token` / `csrf_token` cookies. After backend deploy, mgat POSTs also skip double-submit CSRF when `Authorization: Bearer mgat_…` is present (belt-and-suspenders for OpenClaw / file-reader).

Simulate incidental cookies (should still succeed once backend is updated):

```bash
curl -sS -o /dev/null -w "%{http_code}\n" \
  -b "access_token=fake; csrf_token=fake" \
  -H "Authorization: Bearer MGAT" \
  -H "X-MG-Account: ACCOUNT" \
  -H "Content-Type: application/json" \
  -H "X-MG-Client: chrome-extension" \
  -d '{"message":"ping","user_id":"test","conversation_id":null}' \
  "https://BASE/api/ai_assistant/stream"
```

Expected: **200** (not **403** Invalid or missing CSRF token).

## 3. PNG library header (CORS expose)

Generate a mind map from the extension popup, then in popup DevTools → Network → `web_content_mindmap_png`:

- Response header `X-MG-Diagram-Id` present when library save succeeds
- Or `Content-Disposition: attachment; filename="mindgraph-{uuid}.png"`

On the **Generate** tab, after a successful save the link reads **Open this mind map in the library** (zh: 在图库中打开此思维导图) and opens `https://BASE/canvas?diagramId=...`. Before generate, or on any other page, it reads **Open my library** (zh: 打开个人图库) and opens `https://BASE/mindgraph`. The shortcut is one session record (`lastPageDiagram`: page URL + diagram id + server preset), not a browsing history.

## 4. nginx / openresty (MindMate SSE + extension PNG)

On the reverse proxy, set `proxy_read_timeout` / `proxy_send_timeout` ≥ **300s** for `/api` (covers MindMate SSE and extension mind-map PNG; extension client aborts PNG at **180s**).

See [production_security_deploy.md](../docs/architecture/production_security_deploy.md).

## 5. Extension PDF OCR (`POST /api/extension/extract_pdf_text`)

Mixed capture sends in-tab PDFs here when the text layer is empty or image-only. Requires the same **mgat** + **X-MG-Account** headers as PNG generate.

```bash
# Replace with a small PDF on disk; expect JSON with "text" and "source" (text | ocr | mixed).
curl -sS \
  -H "Authorization: Bearer MGAT" \
  -H "X-MG-Account: ACCOUNT" \
  -H "X-MG-Client: chrome-extension" \
  -F "file=@/path/to/sample.pdf" \
  "https://BASE/api/extension/extract_pdf_text" | head -c 400
```

Expected: **200** (not **404**). **413** if the file exceeds the server size cap (~8 MiB).

After a successful **Generate** save, reopen the diagram in canvas → **Document Summary** should show the web extract (`extracted.md` on COS) when `page_content` was non-empty in the PNG request.

## 6. Edge extension client label (optional)

Repeat §2 with `X-MG-Client: edge-extension` — same **200** responses; server logs distinguish Edge from Chrome.

## 7. Privacy policy (Chrome Web Store)

Google's crawler does **not** run JavaScript. `/privacy` must return static HTML (not the Vue `Mind Platform` shell).

```bash
curl -sS --compressed "https://BASE/privacy" | head -5
curl -sS --compressed "https://BASE/privacy-policy.html" | head -5
```

Expected: `<!DOCTYPE html>` and `MindGraph Terms of Use` — **not** `<title>Mind Platform</title>`.

Regenerate before deploy:

```bash
PYTHONPATH=. python scripts/render_privacy_policy_html.py
PYTHONPATH=. python scripts/check_privacy_policy_crawlable.py
```

Chrome Web Store privacy URL (test): `https://test.mindspringedu.com/privacy` (after backend deploy) or `https://test.mindspringedu.com/privacy-policy.html` (dist file only).

## 8. Per-environment checklist

| Check | test | mg |
|-------|------|-----|
| Migrations applied | | |
| `/api/doc-summary/packages` → 200 | | |
| `/api/extension/extract_pdf_text` → 200 (small PDF) | | |
| Generate → diagram Document Summary has web extract | | |
| Web MindMate chat works (same account) | | |
| Extension preset + token from **same** server | | |
| `proxy_read_timeout` ≥ 300s (or ≥ 180s for PNG only) | | |
| Document Summary packages are `/api/doc-summary/*` (not `FEATURE_KNOWLEDGE_SPACE`) | | |
| Cert test account: `api_token` + `chrome_extension` tier features | | |
| Privacy `/privacy` static HTML (not SPA shell) | | |
| Privacy `/privacy-policy.html` static HTML | | |
