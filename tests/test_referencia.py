"""Caso de referencia contrastado con el servicio de datos abiertos de la SMV."""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import TestCase

from analisis_horizontal_mejorado import AnalisisHorizontalMejorado
from analisis_vertical_mejorado import AnalisisVerticalMejorado
from extractor_estados_mejorado import ExtractorEstadosFinancieros
from ratios_financieros import CalculadorRatiosFinancieros


class Pacasmayo2024Test(TestCase):
    def test_analisis_anual_individual(self):
        report = Path(__file__).resolve().parents[1] / "ejemplos" / "REPORTE DETALLE FINANCIERO 2024.html"
        with redirect_stdout(StringIO()):
            parsed = ExtractorEstadosFinancieros().extraer_todos_estados(
                report.read_text(encoding="cp1252")
            )
            vertical = AnalisisVerticalMejorado().analizar_desde_extractor(parsed)
            horizontal = AnalisisHorizontalMejorado().analizar_desde_extractor(parsed)
            ratios = CalculadorRatiosFinancieros().calcular_ratios_desde_extractor([parsed])

        self.assertTrue(parsed["validaciones"]["equilibrio_contable"]["es_valido"])
        self.assertEqual(parsed["metadatos"]["tipo"], "Individual")
        self.assertEqual(parsed["metadatos"]["periodo"], "Anual")

        income = 1_232_589
        previous_income = 1_275_355
        cost = -721_363
        gross_profit = income + cost
        gross = next(
            row for row in vertical["estados_analizados"]["resultados"]["cuentas_analizadas"]
            if row["cuenta"] == "Ganancia (Pérdida) Bruta"
        )
        self.assertAlmostEqual(gross["analisis_vertical"], 100 * gross_profit / income)

        revenue = next(
            row for row in horizontal["estados_analizados"]["resultados"]["cuentas_analizadas"]
            if row["cuenta"] == "Ingresos de Actividades Ordinarias"
        )
        self.assertEqual(revenue["variacion_absoluta"], income - previous_income)
        self.assertAlmostEqual(revenue["analisis_horizontal"], 100 * (income - previous_income) / previous_income)

        ratios = ratios["ratios_por_año"][2024]
        self.assertAlmostEqual(ratios["margen_neto"], 198_875 / income)
        self.assertAlmostEqual(ratios["rotacion_inventarios"], abs(cost) / ((680_316 + 706_427) / 2))
