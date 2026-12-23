"""Loopback HTTP boundary for the single local studio."""
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import re
import secrets
from threading import Lock
import time
from typing import Literal

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import RedirectResponse, FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from backend.adapters.speech import Speech
from backend.api.files import list_files, resolve_file
from backend.core.expression import Expression
from backend.jobs.store import Store
from backend.jobs.worker import Worker
from backend.projects import Projects


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class NewProject(Body):
    movie: str
    srt: str
    offset_ms: int = 0


class Settings(Body):
    voice: str | None = None
    track: int | None = None
    offset_ms: int | None = None
    edits: dict[str, str] | None = None
    floor: float | None = Field(default=None, ge=0, le=1)
    expression: Expression | None = None
    cap: float | None = Field(default=None, ge=1, le=1.5)


class Job(Body):
    project_id: str
    mode: Literal["audition", "audio", "clip", "full"]
    start_ms: int = Field(default=0, ge=0)
    segment_id: int | None = Field(default=None, ge=1)
    seconds: Literal[30, 300] = 30
    include_mkv: bool = False


def public_job(row: dict) -> dict:
    data = {k: v for k, v in row.items() if k != "payload"}
    if data["result"]:
        data["result"] = {k: v for k, v in data["result"].items() if k != "audio_path"}
    return data


def create_app(input_root: Path | None = None, output: Path | None = None,
               home: Path | None = None, provider: Speech | None = None, desktop=None) -> FastAPI:
    root = Path(input_root or os.getenv("DUB_INPUT", "~/Movies")).expanduser().resolve()
    exports = Path(output or os.getenv("DUB_OUTPUT", "~/Movies/Dubbed")).expanduser().resolve()
    base = Path(home or os.getenv("DUB_HOME", "~/.cache/auto-dub")).expanduser().resolve()
    cache = base / "cache"
    gate = Lock()

    def validate(payload: dict) -> None:
        for key in ("movie", "srt"):
            if desktop is None and not Path(payload[key]).resolve(strict=True).is_relative_to(root):
                raise ValueError("Source outside input directory")
        if (Path(payload["output"]).resolve() != exports or
                not Path(payload["cache"]).resolve().is_relative_to(cache)):
            raise ValueError("Invalid job destination")

    def render(payload, progress):
        validate(payload)
        return projects.run(payload, progress)

    store: Store
    projects: Projects

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        nonlocal store, projects
        speech = provider
        if speech is None:
            from backend.adapters.vieneu import create_provider
            speech = create_provider()
        store = Store(base / "studio.sqlite3")
        projects = Projects(store.path, cache, exports, speech)
        worker = Worker(store, render)
        worker.start()
        try:
            yield
        finally:
            worker.stop()

    api = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @api.middleware("http")
    async def loopback(request: Request, call_next):
        hosts = request.headers.getlist("host")
        origins = request.headers.getlist("origin")
        if (len(hosts) != 1 or not re.fullmatch(r"(localhost|127\.0\.0\.1|\[::1\])(:[0-9]+)?", hosts[0])
                or origins and origins != [f"{request.url.scheme}://{hosts[0]}"]):
            return JSONResponse({"detail": "Local requests only"}, 403)
        if desktop is not None:
            if request.url.path == "/launch/" + desktop.token:
                response = RedirectResponse("/?desktop=1",status_code=303)
                response.set_cookie("studio_session",desktop.token,httponly=True,samesite="strict")
                return response
            if not secrets.compare_digest(request.cookies.get("studio_session",""),desktop.token):
                return JSONResponse({"detail":"Open the desktop shortcut"},403)
        return await call_next(request)

    @api.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        error = exc.errors()[0]
        return JSONResponse({"detail": f"{error['loc'][-1]} {error['msg']}"}, 422)

    @api.exception_handler(ValueError)
    @api.exception_handler(OSError)
    @api.exception_handler(RuntimeError)
    async def failure(request, exc):
        return JSONResponse({"detail": str(exc)}, 404 if str(exc).startswith("Unknown ") else 400)

    if desktop is not None:
        @api.post("/desktop/pick/{category}")
        def pick(category: Literal["movie","srt"]):
            return desktop.pick(category)

        @api.post("/desktop/prepare")
        def prepare():
            from backend.adapters.vieneu import create_provider
            with gate:
                if store.active():
                    raise HTTPException(409,"Finish the current job before setting up voices")
                desktop.prepare()
                projects.provider = create_provider()
                return projects.voices()

        @api.post("/desktop/exports")
        def show_exports():
            exports.mkdir(parents=True,exist_ok=True)
            os.startfile(str(exports))
            return {"folder":str(exports)}

    @api.get("/files")
    def files(path: str = ""):
        if desktop is not None:
            raise HTTPException(403,"Use the Windows file dialog")
        return list_files(root, path)

    @api.get("/voices")
    def voices():
        return projects.voices()

    @api.post("/projects")
    def create(body: NewProject):
        if desktop is not None:
            return projects.create(desktop.resolve(body.movie,"movie"),
                                   desktop.resolve(body.srt,"srt"),body.offset_ms)
        return projects.create(resolve_file(root, body.movie, "movie"),
                               resolve_file(root, body.srt, "srt"), body.offset_ms)

    @api.get("/projects/{project_id}")
    def project(project_id: str):
        return projects.get(project_id)

    @api.patch("/projects/{project_id}")
    def update(project_id: str, body: Settings):
        patch = body.model_dump(exclude_unset=True)
        if None in patch.values():
            raise ValueError("Settings cannot be null")
        if "voice" in patch and patch["voice"] not in {v["id"] for v in projects.voices()}:
            raise ValueError("Select an installed narrator")
        return projects.update(project_id, patch)

    @api.delete("/projects/{project_id}/cache")
    def clear(project_id: str):
        with gate:
            active = store.active()
            if active and store.get(active)["payload"]["id"] == project_id:
                raise HTTPException(409, f"Active job {active}")
            projects.clear(project_id)
        return {"cleared": True}

    @api.post("/jobs", status_code=202)
    def submit(body: Job):
        with gate:
            if active := store.active():
                raise HTTPException(409, f"Active job {active}")
            payload = projects.snapshot(body.model_dump())
            validate(payload)
            return {"id": store.submit(payload)}

    @api.get("/jobs/{job_id}")
    def status(job_id: str):
        return public_job(store.get(job_id))

    @api.post("/jobs/{job_id}/{action}")
    def command(job_id: str, action: Literal["pause", "resume", "cancel"]):
        try:
            store.command(job_id, action)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        return status(job_id)

    @api.get("/jobs/{job_id}/events")
    def events(job_id: str, last_event_id: int = Header(0, ge=0)):
        initial = status(job_id)

        def stream():
            after = last_event_id
            row = initial
            while True:
                if row["seq"] > after:
                    after = row["seq"]
                    yield f"id: {after}\ndata: {json.dumps(row)}\n\n"
                if row["state"] in {"completed", "failed", "cancelled", "review"}:
                    return
                time.sleep(.25)
                row = status(job_id)

        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-store"})

    @api.get("/audio/{job_id}")
    def audio(job_id: str):
        result = store.get(job_id)["result"] or {}
        path = Path(result.get("audio_path", "")).resolve()
        if (not result.get("audio") or not path.is_file()
                or not any(path.is_relative_to(folder) for folder in (cache, exports))):
            raise HTTPException(404, "Audio unavailable")
        return FileResponse(path, headers={"Cache-Control": "no-store"})

    dist = Path(__file__).resolve().parents[2] / "frontend/dist"
    if dist.is_dir():
        api.mount("/", StaticFiles(directory=dist, html=True))
    return api


app = create_app()
