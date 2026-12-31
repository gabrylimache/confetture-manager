from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.config import settings
from app.routers.auth import require_api_auth, router as auth_router
from app.routers.algorithm import router as algorithm_router
from app.routers.confetture import router as confetture_router
from app.routers.csv_import import router as csv_import_router
from app.routers.json_backup import router as json_backup_router
from app.routers.pdf import router as pdf_router
from app.routers.public import router as public_router
from app.routers.site_users import router as site_users_router
from app.routers.structure import router as structure_router
from app.routers.workspace import router as workspace_router
from app.routers.notifications import router as notifications_router
from app.routers.workspace_edits import router as workspace_edits_router

STATIC = Path(__file__).resolve().parent.parent / "static"

app = FastAPI(
    title="Confetture Manager",
    docs_url="/docs" if settings.enable_docs else None,
    redoc_url="/redoc" if settings.enable_docs else None,
    openapi_url="/openapi.json" if settings.enable_docs else None,
    dependencies=[Depends(require_api_auth)],
)
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.secret_key,
    session_cookie="confetture_session",
    max_age=None,
    same_site="lax",
    https_only=False,
)
app.include_router(auth_router)
app.include_router(confetture_router)
app.include_router(pdf_router)
app.include_router(public_router)
app.include_router(site_users_router)
app.include_router(json_backup_router)
app.include_router(algorithm_router)
app.include_router(structure_router)
app.include_router(csv_import_router)
app.include_router(workspace_router)
app.include_router(workspace_edits_router)
app.include_router(notifications_router)


@app.get("/api/health", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "ok"}


if STATIC.exists():
    assets_dir = STATIC / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_frontend(full_path: str) -> FileResponse:
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404)

        static_root = STATIC.resolve()
        candidate = (STATIC / full_path).resolve()
        is_static_file = candidate.is_relative_to(static_root) and candidate.is_file()
        file_path = candidate if is_static_file else static_root / "index.html"
        if file_path.name == "index.html":
            # index.html punta ai bundle con hash: se il browser lo tiene in
            # cache, dopo un aggiornamento continua a caricare il JS vecchio.
            return FileResponse(file_path, headers={"Cache-Control": "no-cache"})
        return FileResponse(file_path)
