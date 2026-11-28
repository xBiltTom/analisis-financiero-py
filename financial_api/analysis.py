"""Cálculo anual con los códigos de cuenta de la SMV."""

from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel

from .smv import SOURCE_DOCS, Scope


class Statement(StrEnum):
    BALANCE = "balance"
    INCOME = "resultados"
    CASH = "flujo"


class Company(BaseModel):
    id: str
    name: str
    ruc: str | None
    sector: str | None


class Account(BaseModel):
    code: str
    name: str
    current: Decimal | None
    previous: Decimal | None


class Report(BaseModel):
    company: Company
    currency: str | None
    accounts: list[Account]


class Row(Account):
    section: str
    is_total: bool
    per_share: bool
    vertical_base: str | None
    vertical: Decimal | None
    change: Decimal | None
    horizontal: Decimal | None


class StatementResult(BaseModel):
    kind: Statement
    url: str
    retrieved_at: str
    rows: list[Row]


class RatioInput(BaseModel):
    code: str
    name: str
    year: int
    value: Decimal | None


class Ratio(BaseModel):
    id: str
    name: str
    unit: str
    formula: str
    value: Decimal | None
    inputs: list[RatioInput]


class Analysis(BaseModel):
    company: Company
    year: int
    previous_year: int
    scope: Scope
    currency: str | None
    amount_scale: int = 1000
    demo: bool
    statements: list[StatementResult]
    ratios: list[Ratio]
    warnings: list[str]


class IncompatibleReports(ValueError):
    """Los estados no se pueden combinar en un único análisis anual."""


ASSETS = "1D020T"
CURRENT_ASSETS = "1D01ST"
CURRENT_LIABILITIES = "1D03ST"
LIABILITIES = "1D040T"
EQUITY = "1D07ST"
INVENTORY = ("1D0106", "1D0222")
RECEIVABLES = ("1D0121", "1D0219")
REVENUE = "2D01ST"
NET_INCOME = "2D07ST"
SALES_COST = "2D0201"

BALANCE_SECTIONS = {
    "1D01": ("Activos corrientes", ASSETS),
    "1D02": ("Activos no corrientes", ASSETS),
    "1D03": ("Pasivos corrientes", LIABILITIES),
    "1D04": ("Pasivos no corrientes", LIABILITIES),
    "1D07": ("Patrimonio", None),
}
BALANCE_TOTALS = {
    ASSETS: "Activos",
    LIABILITIES: "Pasivos",
    "1D070T": "Pasivos y patrimonio",
}
CASH_SECTIONS = {
    "3D01ST": "Operación",
    "3D02ST": "Inversión",
    "3D03ST": "Financiación",
}


def quotient(numerator: Decimal | None, denominator: Decimal | None) -> Decimal | None:
    if numerator is None or denominator is None or denominator == 0:
        return None
    return numerator / denominator


def difference(a: Decimal | None, b: Decimal | None) -> Decimal | None:
    return a - b if a is not None and b is not None else None


def account_sections(kind: Statement, accounts: list[Account]):
    if kind == Statement.CASH:
        # En el reporte de la SMV cada subtotal cierra su bloque.
        next_base = None
        sections = []
        for account in reversed(accounts):
            if account.code in CASH_SECTIONS:
                next_base = account.code
            sections.append((CASH_SECTIONS.get(next_base, "Conciliación de efectivo"), next_base))
        return list(reversed(sections))

    if kind == Statement.INCOME:
        return [
            ("Ganancias por acción", None) if account.code.startswith("2D09") else ("Resultados", REVENUE)
            for account in accounts
        ]

    sections = []
    for account in accounts:
        if account.code in BALANCE_TOTALS:
            label = BALANCE_TOTALS[account.code]
            base = ASSETS if account.code == ASSETS else LIABILITIES if account.code == LIABILITIES else None
        else:
            label, base = BALANCE_SECTIONS.get(account.code[:4], ("Balance", None))
        sections.append((label, base))
    return sections


def _percent(value: Decimal | None, base: Decimal | None) -> Decimal | None:
    ratio = quotient(value, base)
    return ratio * 100 if ratio is not None else None


def analyze_statement(kind: Statement, report: Report, retrieved_at: str) -> StatementResult:
    amounts = {account.code: account.current for account in report.accounts}
    rows = []
    for account, (section, base) in zip(report.accounts, account_sections(kind, report.accounts), strict=True):
        change = difference(account.current, account.previous)
        rows.append(Row(
            **account.model_dump(),
            section=section,
            is_total=account.code.endswith(("ST", "0T")),
            per_share=section == "Ganancias por acción",
            vertical_base=base if base in amounts else None,
            vertical=_percent(account.current, amounts.get(base)) if base else None,
            change=change,
            horizontal=_percent(change, account.previous),
        ))
    return StatementResult(kind=kind, url=SOURCE_DOCS[kind], retrieved_at=retrieved_at, rows=rows)


def calculate_ratios(reports: dict[Statement, Report], year: int) -> list[Ratio]:
    accounts = {
        account.code: account
        for kind in (Statement.BALANCE, Statement.INCOME)
        if kind in reports
        for account in reports[kind].accounts
    }

    def value(code: str, previous: bool = False) -> Decimal | None:
        account = accounts.get(code)
        if account:
            return account.previous if previous else account.current
        return None

    def balance_average(codes: tuple[str, ...]) -> Decimal | None:
        # El desglose no corriente no existe en algunos formatos. Exigir al
        # menos la cuenta corriente y ambos cierres de las cuentas publicadas.
        if codes[0] not in accounts:
            return None
        values = [value(code, previous) for code in codes if code in accounts for previous in (False, True)]
        if any(amount is None for amount in values):
            return None
        return sum(amount for amount in values if amount is not None) / Decimal(2)

    def make(
        ratio_id: str, name: str, formula: str, unit: str,
        numerator: Decimal | None, denominator: Decimal | None,
        codes: tuple[str, ...], average_codes: tuple[str, ...] = (),
    ) -> Ratio:
        inputs = []
        for code in codes:
            account = accounts.get(code)
            if account is None:
                continue
            inputs.append(RatioInput(code=code, name=account.name, value=account.current, year=year))
            if code in average_codes:
                inputs.append(RatioInput(code=code, name=account.name, value=account.previous, year=year-1))
        result = _percent(numerator, denominator) if unit == "%" else quotient(numerator, denominator)
        return Ratio(id=ratio_id, name=name, unit=unit, formula=formula, value=result, inputs=inputs)

    current_assets = value(CURRENT_ASSETS)
    current_liabilities = value(CURRENT_LIABILITIES)
    assets = value(ASSETS)
    liabilities = value(LIABILITIES)
    equity = value(EQUITY)
    revenue = value(REVENUE)
    net_income = value(NET_INCOME)
    cost = value(SALES_COST)
    return [
        make("liquidez_corriente", "Liquidez corriente", "Activo corriente / Pasivo corriente", "×",
             current_assets, current_liabilities, (CURRENT_ASSETS, CURRENT_LIABILITIES)),
        make("prueba_acida", "Prueba ácida", "(Activo corriente − Inventario corriente) / Pasivo corriente", "×",
             difference(current_assets, value(INVENTORY[0])), current_liabilities,
             (CURRENT_ASSETS, INVENTORY[0], CURRENT_LIABILITIES)),
        make("razon_deuda_total", "Razón de deuda total", "Pasivo total / Activo total × 100", "%",
             liabilities, assets, (LIABILITIES, ASSETS)),
        make("razon_deuda_patrimonio", "Deuda / Patrimonio", "Pasivo total / Patrimonio", "×",
             liabilities, equity, (LIABILITIES, EQUITY)),
        make("margen_neto", "Margen neto", "Utilidad neta / Ingresos ordinarios × 100", "%",
             net_income, revenue, (NET_INCOME, REVENUE)),
        make("roa", "ROA", "Utilidad neta / Activo total al cierre × 100", "%",
             net_income, assets, (NET_INCOME, ASSETS)),
        make("roe", "ROE", "Utilidad neta / Patrimonio al cierre × 100", "%",
             net_income, equity, (NET_INCOME, EQUITY)),
        make("rotacion_activos_totales", "Rotación de activos", "Ingresos ordinarios / Activo total al cierre", "×",
             revenue, assets, (REVENUE, ASSETS)),
        make("rotacion_cuentas_cobrar", "Rotación de cuentas por cobrar", "Ingresos ordinarios / Promedio de cuentas por cobrar", "×",
             revenue, balance_average(RECEIVABLES), (REVENUE, *RECEIVABLES), RECEIVABLES),
        make("rotacion_inventarios", "Rotación de inventarios", "Magnitud del costo de ventas / Promedio de inventarios", "×",
             abs(cost) if cost is not None else None, balance_average(INVENTORY), (SALES_COST, *INVENTORY), INVENTORY),
    ]


def analyze(
    reports: dict[Statement, Report], retrieved_at: dict[Statement, str],
    year: int, scope: Scope, *, demo: bool = False,
) -> Analysis:
    balance = reports[Statement.BALANCE]
    for report in reports.values():
        codes = {account.code for account in report.accounts}
        if len(codes) != len(report.accounts):
            raise IncompatibleReports("La SMV devolvió cuentas repetidas con el mismo código.")
    currencies = {report.currency for report in reports.values()}
    if len(currencies) > 1:
        raise IncompatibleReports("Los estados del ejercicio tienen monedas diferentes.")
    warnings = []
    if not balance.currency:
        warnings.append("La SMV no indicó la moneda del reporte.")
    for statement, label in ((Statement.INCOME, "resultados"), (Statement.CASH, "flujo de efectivo")):
        if statement not in reports:
            warnings.append(f"La SMV no devolvió el estado de {label} para este ejercicio y tipo.")
    amounts = {account.code: account.current for account in balance.accounts}
    assets, liabilities, equity = (amounts.get(code) for code in (ASSETS, LIABILITIES, EQUITY))
    if assets is None or liabilities is None or equity is None:
        warnings.append("Algunos porcentajes y ratios no están disponibles para este formato contable.")
    elif abs(assets - liabilities - equity) > 1:
        warnings.append("El balance presenta una diferencia entre activos, pasivos y patrimonio.")
    return Analysis(
        company=balance.company,
        year=year,
        previous_year=year - 1,
        scope=scope,
        currency=balance.currency,
        demo=demo,
        statements=[analyze_statement(kind, reports[kind], retrieved_at[kind]) for kind in Statement if kind in reports],
        ratios=calculate_ratios(reports, year),
        warnings=warnings,
    )
