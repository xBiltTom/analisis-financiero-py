"""API de consulta y análisis de estados anuales."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date
import json
import logging
import os
from pathlib import Path
from time import monotonic
from typing import Annotated
import unicodedata

from fastapi import FastAPI, HTTPException, Path as PathParam, Query, Request
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
import httpx
from pydantic import BaseModel

from .analysis import Analysis, Company, IncompatibleReports, Report, Statement, analyze
from .export import workbook
from .smv import SMV_URL, Scope, fetch
from .store import Batch, Store, group_reports

LOG = logging.getLogger(__name__)
DEMO_FILE = Path(__file__).parent / "data" / "pacasmayo-2024.json"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_PENDING = 8
FAILURE_COOLDOWN = 30

Year = Annotated[int, Query(ge=2010, le=date.today().year, description="Ejercicio del reporte anual.")]
CompanyID = Annotated[str, PathParam(pattern=r"^[A-Z0-9]{2,20}$", description="Código RPJ de la SMV.")]


class SyncNotice(BaseModel):
    status: str = "syncing"
    message: str = "Estamos consultando el ejercicio en la SMV."


class ErrorResponse(BaseModel):
    detail: str


class Catalog(BaseModel):
    year: int
    scope: Scope
    retrieved_at: str
    companies: list[Company]


SYNC_RESPONSES = {
    202: {"model": SyncNotice, "description": "Consulta iniciada. Reintenta tras Retry-After.",
          "headers": {"Retry-After": {"schema": {"type": "integer"}}}},
    503: {"model": ErrorResponse, "description": "SMV temporalmente indisponible o cola llena."},
}
ANALYSIS_RESPONSES = {
    **SYNC_RESPONSES,
    404: {"model": ErrorResponse, "description": "La empresa no tiene balance para este ejercicio y tipo."},
    409: {"model": ErrorResponse, "description": "Los estados de la empresa presentan datos incompatibles."},
}


class Sync:
    """Un proceso de FastAPI consulta cada lote una sola vez a la vez."""

    def __init__(self, store: Store, client: httpx.AsyncClient, url: str):
        self.store = store
        self.client = client
        self.url = url
        self.active: dict[Batch, asyncio.Task] = {}
        self.failures: dict[Batch, float] = {}
        self.slots = asyncio.Semaphore(2)

    def ensure(self, batch: Batch) -> str | None:
        stamp = self.store.retrieved_at(batch)
        if stamp and not self.store.expired(stamp):
            return stamp
        if batch in self.active:
            return stamp

        now = monotonic()
        self.failures = {key: until for key, until in self.failures.items() if until > now}
        if batch in self.failures or len(self.active) >= MAX_PENDING:
            if stamp:
                return stamp
            retry = str(max(1, int(self.failures.get(batch, now + 3) - now)))
            raise HTTPException(
                503, "La consulta a la SMV no está disponible en este momento.",
                headers={"Retry-After": retry},
            )
        self.active[batch] = asyncio.create_task(self._fetch(batch))
        return stamp

    async def _fetch(self, batch: Batch) -> None:
        try:
            async with self.slots:
                rows = await fetch(self.client, self.url, batch.statement, batch.year, batch.scope)
                reports = await asyncio.to_thread(group_reports, rows, batch=batch)
                await asyncio.to_thread(self.store.save, batch, reports)
        except Exception as exc:
            # Las excepciones de una tarea en segundo plano se devuelven
            # como 503 al siguiente intento del cliente.
            self._failed(batch, exc)
        finally:
            self.active.pop(batch, None)

    def _failed(self, batch: Batch, exc: Exception) -> None:
        self.failures[batch] = monotonic() + FAILURE_COOLDOWN
        LOG.warning("No se pudo sincronizar %s/%s/%s: %s", *batch.key(), exc)

    async def close(self) -> None:
        tasks = list(self.active.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


def _demo() -> Analysis:
    snapshot = json.loads(DEMO_FILE.read_text(encoding="utf-8"))
    reports = {kind: group_reports(snapshot["reports"][kind])["CD0005"] for kind in Statement}
    timestamps = {kind: snapshot["retrieved_at"] for kind in reports}
    return analyze(reports, timestamps, 2024, Scope.INDIVIDUAL, demo=True)


def _search_key(value: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", value.casefold()) if not unicodedata.combining(c))


def _syncing() -> JSONResponse:
    return JSONResponse(SyncNotice().model_dump(), status_code=202, headers={"Retry-After": "2"})


def _xlsx(analysis: Analysis) -> Response:
    name = f"smv-{analysis.company.id}-{analysis.year}-{analysis.scope}.xlsx"
    return Response(
        workbook(analysis), media_type=XLSX,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


def create_app(*, db_path: Path | None = None, smv_url: str | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        store = Store(db_path if db_path is not None else Path(os.getenv("SMV_DB_PATH", ".data/smv.sqlite3")))
        store.initialize()
        async with httpx.AsyncClient(timeout=httpx.Timeout(45, connect=10)) as client:
            sync = Sync(store, client, smv_url or os.getenv("SMV_API_URL", SMV_URL))
            app.state.sync = sync
            app.state.demo = _demo()
            try:
                yield
            finally:
                await sync.close()

    app = FastAPI(title="Análisis Financiero SMV", version="1.0.0", lifespan=lifespan)

    @app.get("/api/companies", response_model=Catalog, responses=SYNC_RESPONSES)
    async def companies(request: Request, year: Year, scope: Scope = Scope.INDIVIDUAL,
                        q: Annotated[str, Query(max_length=100)] = ""):
        """Busca por razón social, RUC o RPJ en los balances del ejercicio."""
        sync: Sync = request.app.state.sync
        batch = Batch(Statement.BALANCE, year, scope)
        stamp = sync.ensure(batch)
        if stamp is None:
            return _syncing()
        key = _search_key(q.strip())
        values = [
            company for company in sync.store.companies(batch)
            if any(key in _search_key(value) for value in (company.name, company.ruc or "", company.id))
        ]
        return Catalog(year=year, scope=scope, retrieved_at=stamp,
                       companies=sorted(values, key=lambda company: _search_key(company.name)))

    def live_analysis(request: Request, company_id: str, year: int, scope: Scope) -> Analysis | None:
        sync: Sync = request.app.state.sync
        balance = Batch(Statement.BALANCE, year, scope)
        balance_stamp = sync.ensure(balance)
        if balance_stamp is None:
            return None
        balance_report = sync.store.report(balance, company_id)
        if balance_report is None:
            raise HTTPException(404, "La empresa no tiene balance para este ejercicio y tipo.")

        reports: dict[Statement, Report] = {Statement.BALANCE: balance_report}
        stamps = {Statement.BALANCE: balance_stamp}
        missing = []
        for statement in (Statement.INCOME, Statement.CASH):
            batch = Batch(statement, year, scope)
            stamp = sync.ensure(batch)
            if stamp is None:
                missing.append(statement)
                continue
            report = sync.store.report(batch, company_id)
            if report:
                stamps[statement] = stamp
                reports[statement] = report
        if missing:
            return None
        try:
            return analyze(reports, stamps, year, scope)
        except IncompatibleReports as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.get("/api/analyses/{company_id}", response_model=Analysis, responses=ANALYSIS_RESPONSES)
    async def analysis(request: Request, company_id: CompanyID, year: Year, scope: Scope = Scope.INDIVIDUAL):
        """Compara el ejercicio con la columna comparativa de la misma publicación."""
        return live_analysis(request, company_id, year, scope) or _syncing()

    @app.get("/api/demo", response_model=Analysis)
    async def demo(request: Request):
        """Caso de Pacasmayo 2024 disponible sin acceso a la SMV."""
        return request.app.state.demo

    @app.get("/api/analyses/{company_id}/export.xlsx", response_class=Response,
             responses={**ANALYSIS_RESPONSES, 200: {"content": {XLSX: {}}}})
    async def export(request: Request, company_id: CompanyID, year: Year, scope: Scope = Scope.INDIVIDUAL):
        """Devuelve los estados, análisis, ratios y sus fuentes en Excel."""
        result = live_analysis(request, company_id, year, scope)
        return await asyncio.to_thread(_xlsx, result) if result else _syncing()

    @app.get("/api/demo/export.xlsx", response_class=Response, responses={200: {"content": {XLSX: {}}}})
    async def demo_export(request: Request):
        """Exporta el caso de demostración a Excel."""
        return await asyncio.to_thread(_xlsx, request.app.state.demo)

    frontend = Path(__file__).resolve().parents[1] / "frontend" / "dist"
    if (frontend / "index.html").is_file():
        app.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")

    return app


app = create_app()
