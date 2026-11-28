"""Genera el Excel de un análisis a partir de los mismos datos de la API."""

from io import BytesIO

from openpyxl import Workbook
from openpyxl.cell import Cell
from openpyxl.styles import Font

from .analysis import Analysis


def _row(sheet, values) -> None:
    sheet.append(values)
    # Una etiqueta externa sigue siendo texto, incluso si empieza con '='.
    for cell in sheet[sheet.max_row]:
        if isinstance(cell, Cell) and cell.data_type == "f":
            cell.data_type = "s"


def _format(sheet, widths: list[int]) -> None:
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for column, width in zip(sheet.columns, widths):
        sheet.column_dimensions[column[0].column_letter].width = width
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions


def workbook(analysis: Analysis) -> bytes:
    book = Workbook()
    meta = book.active
    meta.title = "Ficha"
    _row(meta, ["Dato", "Valor"])
    for label, value in (
        ("Empresa", analysis.company.name),
        ("RPJ", analysis.company.id),
        ("RUC", analysis.company.ruc),
        ("Ejercicio", analysis.year),
        ("Ejercicio comparativo", analysis.previous_year),
        ("Tipo", analysis.scope),
        ("Moneda", analysis.currency),
        ("Escala de importes", analysis.amount_scale),
        ("Modo", "Ejemplo" if analysis.demo else "Consulta SMV"),
    ):
        _row(meta, [label, value])
    for statement in analysis.statements:
        _row(meta, [f"Fuente de {statement.kind}", statement.url])
        _row(meta, [f"Fecha de consulta de {statement.kind}", statement.retrieved_at])
    for warning in analysis.warnings:
        _row(meta, ["Observación", warning])
    _format(meta, [36, 88])

    for statement in analysis.statements:
        sheet = book.create_sheet(statement.kind.capitalize())
        _row(sheet, [
            "Código", "Cuenta", "Sección", "Unidad", str(analysis.year),
            str(analysis.previous_year), "Vertical (%)", "Variación absoluta", "Variación (%)",
            "Código de la base vertical",
        ])
        for row in statement.rows:
            _row(sheet, [
                row.code, row.name, row.section, "Por acción" if row.per_share else "Miles",
                row.current, row.previous, row.vertical, row.change, row.horizontal, row.vertical_base,
            ])
        _format(sheet, [15, 68, 28, 14, 17, 17, 18, 20, 18, 23])

    sheet = book.create_sheet("Ratios")
    _row(sheet, ["Ratio", "Valor", "Unidad", "Fórmula"])
    for ratio in analysis.ratios:
        _row(sheet, [ratio.name, ratio.value, ratio.unit, ratio.formula])
    _format(sheet, [30, 16, 12, 67])

    sheet = book.create_sheet("Partidas de ratios")
    _row(sheet, ["Ratio", "Código", "Cuenta", "Ejercicio", "Importe"])
    for ratio in analysis.ratios:
        for reference in ratio.inputs:
            _row(sheet, [ratio.name, reference.code, reference.name, reference.year, reference.value])
    _format(sheet, [30, 15, 62, 14, 18])

    output = BytesIO()
    book.save(output)
    return output.getvalue()
