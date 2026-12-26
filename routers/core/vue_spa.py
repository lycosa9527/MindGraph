"""Vue SPA Router.

FastAPI router for serving Vue 3 SPA in production mode.
This router is conditionally included when Vue SPA is available.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging
import os

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response

from config.settings import config
from services.infrastructure.utils.pwa_manifest import (
    build_pwa_manifest,
    public_site_origin_from_request,
)
from services.infrastructure.utils.search_indexing import (
    build_robots_txt,
    build_sitemap_xml,
    canonical_href,
    google_site_verification_token,
    is_indexable_shell_path,
    stamp_brand_metadata,
    stamp_indexable_document,
    stamp_noindex,
)
from services.infrastructure.utils.spa_handler import (
    CSP_NONCE_STATE_ATTR,
    VUE_DIST_DIR,
    apply_no_cache_headers,
    generate_csp_nonce,
    inject_csp_nonce,
    contained_static_file,
    media_type_for_vue_dist_relpath,
    stamp_vod_csp_marker,
    strip_document_csp_meta,
)
from utils.privacy_policy_static import privacy_policy_source_path

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Vue SPA"])

_PUBLIC_DASHBOARD_ADMIN = "/admin?tab=settings&subtab=public_dashboard"


@router.get("/_diagnostic/static-files")
async def diagnostic_static_files():
    """Diagnostic endpoint to check static file serving configuration."""
    index_path = VUE_DIST_DIR / "index.html"
    assets_dir = VUE_DIST_DIR / "assets"
    asset_count = 0
    if assets_dir.is_dir():
        asset_count = sum(1 for _ in assets_dir.iterdir())

    return {
        "vue_dist_dir": str(VUE_DIST_DIR),
        "vue_dist_dir_exists": VUE_DIST_DIR.exists(),
        "vue_dist_dir_absolute": str(VUE_DIST_DIR.resolve()),
        "index_html_exists": index_path.exists(),
        "assets_dir_exists": assets_dir.is_dir(),
        "assets_file_count": asset_count,
        "current_working_directory": os.getcwd(),
    }


@router.get("/favicon.svg")
async def vue_favicon():
    """Serve favicon from Vue dist."""
    favicon_path = VUE_DIST_DIR / "favicon.svg"
    if favicon_path.exists():
        return FileResponse(path=str(favicon_path), media_type="image/svg+xml")
    # Fallback to public folder (dev mode)
    fallback_path = VUE_DIST_DIR.parent / "public" / "favicon.svg"
    if fallback_path.exists():
        return FileResponse(path=str(fallback_path), media_type="image/svg+xml")
    raise HTTPException(status_code=404, detail="Favicon not found")


@router.get("/", response_class=HTMLResponse)
async def vue_index(request: Request):
    """Serve Vue SPA index for root path."""
    return await _serve_index(request)


@router.get("/editor", response_class=HTMLResponse)
async def vue_editor(request: Request):
    """Serve Vue SPA for editor route."""
    return await _serve_index(request)


@router.get("/admin", response_class=HTMLResponse)
async def vue_admin(request: Request):
    """Serve Vue SPA for admin route."""
    return await _serve_index(request)


@router.get("/admin/{path:path}", response_class=HTMLResponse)
async def vue_admin_sub(request: Request, path: str):
    """Serve Vue SPA for admin sub-routes."""
    _ = path  # Path parameter required by FastAPI but not used
    return await _serve_index(request)


@router.get("/login", response_class=HTMLResponse)
async def vue_login(request: Request):
    """Serve Vue SPA for login route."""
    return await _serve_index(request)


@router.get("/auth", response_class=HTMLResponse)
async def vue_auth(request: Request):
    """Serve Vue SPA for auth route."""
    return await _serve_index(request)


@router.get("/privacy", response_class=HTMLResponse)
async def privacy_policy_static(request: Request):
    """Serve crawlable static privacy policy (Chrome Web Store, no JS required)."""
    policy_path = privacy_policy_source_path()
    if not policy_path.is_file():
        raise HTTPException(status_code=503, detail="Privacy policy page not generated")
    origin = public_site_origin_from_request(request)
    canonical = f"{origin.rstrip('/')}/privacy"
    html = stamp_indexable_document(
        policy_path.read_text(encoding="utf-8"),
        canonical,
        google_site_verification_token(),
    )
    response = HTMLResponse(content=html)
    apply_no_cache_headers(response)
    return response


@router.get("/dashboard", response_class=HTMLResponse)
async def vue_dashboard(_request: Request):
    """Legacy URL — national data center lives in the admin panel."""
    return RedirectResponse(url=_PUBLIC_DASHBOARD_ADMIN, status_code=301)


@router.get("/dashboard/login", response_class=HTMLResponse)
async def vue_dashboard_login(_request: Request):
    """Legacy dashboard login URL — redirect to the admin national data center."""
    return RedirectResponse(url=_PUBLIC_DASHBOARD_ADMIN, status_code=301)


@router.get("/pub-dash", response_class=HTMLResponse)
async def vue_pub_dash(_request: Request):
    """Legacy public dashboard URL — redirect to the admin national data center."""
    return RedirectResponse(url=_PUBLIC_DASHBOARD_ADMIN, status_code=301)


@router.get("/mindmate", response_class=HTMLResponse)
async def vue_mindmate(request: Request):
    """Serve Vue SPA for mindmate route."""
    return await _serve_index(request)


@router.get("/mindgraph", response_class=HTMLResponse)
async def vue_mindgraph(request: Request):
    """Serve Vue SPA for mindgraph route."""
    return await _serve_index(request)


@router.get("/canvas", response_class=HTMLResponse)
async def vue_canvas(request: Request):
    """Serve Vue SPA for canvas route."""
    return await _serve_index(request)


@router.get("/export-render", response_class=HTMLResponse)
async def vue_export_render(request: Request):
    """Serve Vue SPA for headless export-render route (Playwright screenshot)."""
    return await _serve_index(request)


@router.get("/showcase", response_class=HTMLResponse)
async def vue_showcase(request: Request):
    """Serve Vue SPA for showcase route."""
    return await _serve_index(request)


@router.get("/showcase/{path:path}", response_class=HTMLResponse)
async def vue_showcase_sub(request: Request, path: str):
    """Serve Vue SPA for showcase sub-routes."""
    _ = path  # Path parameter required by FastAPI but not used
    return await _serve_index(request)


@router.get("/knowledge-space", response_class=HTMLResponse)
async def vue_knowledge_space(request: Request):
    """Serve Vue SPA for knowledge-space route."""
    return await _serve_index(request)


@router.get("/knowledge-space/{path:path}", response_class=HTMLResponse)
async def vue_knowledge_space_sub(request: Request, path: str):
    """Serve Vue SPA for knowledge-space sub-routes."""
    _ = path  # Path parameter required by FastAPI but not used
    return await _serve_index(request)


@router.get("/robots.txt")
async def vue_robots_txt(request: Request):
    """Serve robots.txt with a sitemap URL on this deployment's public origin."""
    origin = public_site_origin_from_request(request)
    response = PlainTextResponse(build_robots_txt(origin), media_type="text/plain")
    apply_no_cache_headers(response)
    return response


@router.get("/sitemap.xml")
async def vue_sitemap_xml(request: Request):
    """Serve a sitemap of the public pages on this deployment's public origin."""
    origin = public_site_origin_from_request(request)
    response = Response(content=build_sitemap_xml(origin), media_type="application/xml")
    apply_no_cache_headers(response)
    return response


@router.get("/manifest.webmanifest")
async def vue_pwa_manifest(request: Request):
    """Serve PWA manifest with absolute URLs tied to the public site origin."""
    origin = public_site_origin_from_request(request)
    return JSONResponse(
        build_pwa_manifest(origin),
        media_type="application/manifest+json",
    )


@router.get("/index.html", response_class=HTMLResponse)
async def vue_index_html(request: Request):
    """Serve the SPA shell for a direct /index.html request."""
    return await _serve_index(request)


@router.get("/{path:path}")
async def vue_catch_all(request: Request, path: str):
    """Catch-all route for Vue SPA client-side routing.

    This handles any route that isn't matched by API endpoints or static files.
    First checks if the path is a static file in dist root, then falls back to SPA routing.
    Vue Router will handle the actual routing client-side.
    """
    # Skip API routes, static files, and other non-SPA routes.
    # Keep exclusions aligned with _NON_SPA_PREFIXES in spa_handler.py (cache-control).
    if (
        path.startswith("api/")
        or path.startswith("static/")
        or path.startswith("assets/")
        or path.startswith("gallery/")
        or path.startswith("thinking_mode/")
        or path == "c"
        or path.startswith("c/")
        or path.startswith("ws")
        or path in ["health", "healthz", "ready", "docs", "redoc", "openapi.json"]
    ):
        raise HTTPException(status_code=404, detail="Not found")

    # Check if this is a file with extension - try to serve from dist root first.
    # Resolve and reject anything that leaves dist or public (``..``, absolute paths).
    if "." in path.split("/")[-1]:
        file_path = contained_static_file(VUE_DIST_DIR, path)
        if file_path is not None:
            media_type = media_type_for_vue_dist_relpath(path)
            logger.debug("[Catch-all] Serving file: %s", file_path)
            return FileResponse(path=str(file_path), media_type=media_type)
        public_root = VUE_DIST_DIR.parent / "public"
        public_path = contained_static_file(public_root, path)
        if public_path is not None:
            media_type = media_type_for_vue_dist_relpath(path)
            return FileResponse(path=str(public_path), media_type=media_type)
        logger.warning("[Catch-all] File not found: %s (VUE_DIST_DIR: %s)", path, VUE_DIST_DIR)
        raise HTTPException(status_code=404, detail=f"File not found: {path}")

    # No file extension - this is an SPA route, serve index.html
    return await _serve_index(request)


def _frontend_not_built_response() -> HTMLResponse:
    """Return the 503 shell shown when the Vue build is missing."""
    index_path = VUE_DIST_DIR / "index.html"
    logger.error("Vue SPA index.html not found at: %s", index_path)
    logger.error("VUE_DIST_DIR: %s", VUE_DIST_DIR)
    logger.error("VUE_DIST_DIR absolute: %s", VUE_DIST_DIR.resolve())
    return HTMLResponse(
        content=f"""
        <!DOCTYPE html>
        <html>
        <head><title>Frontend Not Built</title></head>
        <body>
            <h1>Frontend Not Built</h1>
            <p>The Vue frontend has not been built yet.</p>
            <p>Expected path: {index_path}</p>
            <p>VUE_DIST_DIR: {VUE_DIST_DIR}</p>
            <p>Run the following commands:</p>
            <pre>
cd frontend
npm install
npm run build
            </pre>
        </body>
        </html>
        """,
        status_code=503,
    )


async def _serve_index(request: Request) -> HTMLResponse:
    """Serve the Vue SPA shell with a per-request CSP nonce.

    The shell HTML is read fresh, stamped with a single-use nonce on its inline
    scripts and in-document CSP meta tag, and returned as ``no-store`` so the
    nonce never goes stale against the matching ``Content-Security-Policy`` header
    emitted by ``add_security_headers``.
    """
    index_path = VUE_DIST_DIR / "index.html"
    logger.debug("Serving Vue SPA index - checking path: %s", index_path)

    if not index_path.exists():
        return _frontend_not_built_response()

    logger.debug("Serving Vue SPA index.html from: %s", index_path)
    nonce = generate_csp_nonce()
    setattr(request.state, CSP_NONCE_STATE_ATTR, nonce)
    # Header is the sole document CSP (nonce + COS connect-src). Strip Vite's
    # meta tag so browsers do not intersect a second, drift-prone policy.
    html = stamp_brand_metadata(
        stamp_vod_csp_marker(
            strip_document_csp_meta(inject_csp_nonce(index_path.read_text(encoding="utf-8"), nonce)),
            config.FEATURE_VOD is True or config.FEATURE_CLIP_TEACHING is True,
        )
    )
    origin = public_site_origin_from_request(request)
    if is_indexable_shell_path(request.url.path):
        html = stamp_indexable_document(
            html,
            canonical_href(origin, request.url.path),
            google_site_verification_token(),
        )
    else:
        html = stamp_noindex(html)

    response = HTMLResponse(content=html)
    apply_no_cache_headers(response)
    return response
