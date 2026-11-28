"""Copia local de los lotes publicados por la SMV."""

from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
import sqlite3

from .analysis import Account, Company, Report, Statement
from .smv import Scope

CACHE_AGE = timedelta(days=1)


@dataclass(frozen=True)
class Batch:
    statement: Statement
    year: int
    scope: Scope

    def key(self) -> tuple[str, int, str]:
        return self.statement.value, self.year, self.scope.value


def group_reports(rows: list[dict], *, batch: Batch | None = None) -> dict[str, Report]:
    if batch is not None:
        expected_type = f"anual {batch.scope.value}"
        for row in rows:
            if str(row.get("Ejercicio")) != str(batch.year) or str(row.get("TipoInformacion")).strip().casefold() != expected_type:
                raise ValueError("La SMV devolvió registros de otro ejercicio o tipo de reporte.")
    grouped = defaultdict(list)
    for row in rows:
        company_id = str(row.get("RPJ") or "").strip()
        if company_id and row.get("Cuenta") and row.get("NombreEmpresa"):
            grouped[company_id].append(row)
    reports = {}
    for company_id, records in grouped.items():
        first = records[0]
        reports[company_id] = Report(
            company=Company(
                id=company_id,
                name=first["NombreEmpresa"].strip(),
                ruc=str(first["RUC"]).strip() if first.get("RUC") else None,
                sector=first.get("TipoSector"),
            ),
            currency=first.get("Moneda"),
            accounts=[
                Account(
                    code=record["Cuenta"].strip(),
                    name=record["DescripcionCuenta"].strip(),
                    current=record.get("Monto1"),
                    previous=record.get("Monto2"),
                )
                for record in records
            ],
        )
    return reports


class Store:
    def __init__(self, path: Path):
        self.path = path

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS batches (
                    statement TEXT NOT NULL, year INTEGER NOT NULL, scope TEXT NOT NULL,
                    retrieved_at TEXT NOT NULL, PRIMARY KEY (statement, year, scope)
                );
                CREATE TABLE IF NOT EXISTS reports (
                    statement TEXT NOT NULL, year INTEGER NOT NULL, scope TEXT NOT NULL,
                    company_id TEXT NOT NULL, company_json TEXT NOT NULL, report_json TEXT NOT NULL,
                    PRIMARY KEY (statement, year, scope, company_id)
                );
            """)

    def retrieved_at(self, batch: Batch) -> str | None:
        with closing(sqlite3.connect(self.path)) as connection:
            row = connection.execute(
                "SELECT retrieved_at FROM batches WHERE statement=? AND year=? AND scope=?", batch.key()
            ).fetchone()
        return row[0] if row else None

    @staticmethod
    def expired(retrieved_at: str) -> bool:
        return datetime.now(UTC) - datetime.fromisoformat(retrieved_at) >= CACHE_AGE

    def save(self, batch: Batch, reports: dict[str, Report]) -> None:
        retrieved_at = datetime.now(UTC).isoformat()
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute(
                "DELETE FROM reports WHERE statement=? AND year=? AND scope=?", batch.key()
            )
            connection.executemany(
                "INSERT INTO reports VALUES (?, ?, ?, ?, ?, ?)",
                (
                    (*batch.key(), company_id, report.company.model_dump_json(), report.model_dump_json())
                    for company_id, report in reports.items()
                ),
            )
            connection.execute(
                "INSERT OR REPLACE INTO batches VALUES (?, ?, ?, ?)", (*batch.key(), retrieved_at)
            )

    def companies(self, batch: Batch) -> list[Company]:
        with closing(sqlite3.connect(self.path)) as connection:
            rows = connection.execute(
                "SELECT company_json FROM reports WHERE statement=? AND year=? AND scope=?", batch.key()
            ).fetchall()
        return [Company.model_validate_json(row[0]) for row in rows]

    def report(self, batch: Batch, company_id: str) -> Report | None:
        with closing(sqlite3.connect(self.path)) as connection:
            row = connection.execute(
                "SELECT report_json FROM reports WHERE statement=? AND year=? AND scope=? AND company_id=?",
                (*batch.key(), company_id),
            ).fetchone()
        return Report.model_validate_json(row[0]) if row else None
