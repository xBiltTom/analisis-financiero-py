"""Regresión del flujo FastAPI con las cifras contrastadas de Pacasmayo."""

from decimal import Decimal
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from financial_api.main import create_app


class FinancialApiTest(TestCase):
    def test_demo_preserva_partidas_comparativas_y_exporta(self):
        with TemporaryDirectory() as temp, TestClient(create_app(db_path=Path(temp) / "test.db")) as client:
            response = client.get("/api/demo")
            self.assertEqual(response.status_code, 200)
            report = response.json()
            self.assertTrue(report["demo"])
            self.assertEqual((report["year"], report["previous_year"]), (2024, 2023))
            self.assertEqual(report["warnings"], [])
            statements = {statement["kind"]: statement["rows"] for statement in report["statements"]}
            balance = {row["code"]: row for row in statements["balance"]}
            income = {row["code"]: row for row in statements["resultados"]}
            self.assertEqual(balance["1D0121"]["name"], balance["1D0219"]["name"])
            self.assertEqual(Decimal(balance["1D0121"]["current"]), 74_372)
            self.assertEqual(Decimal(balance["1D0219"]["current"]), 40_945)
            self.assertEqual(Decimal(income["2D0301"]["previous"]), -194_907)
            self.assertEqual(Decimal(income["2D01ST"]["change"]), -42_766)
            self.assertAlmostEqual(float(income["2D02ST"]["vertical"]), 100 * 511_226 / 1_232_589)
            self.assertAlmostEqual(float(income["2D01ST"]["horizontal"]), 100 * -42_766 / 1_275_355)

            ratios = {ratio["id"]: ratio for ratio in report["ratios"]}
            self.assertAlmostEqual(float(ratios["roe"]["value"]), 100 * 198_875 / 1_213_098)
            inventory = ratios["rotacion_inventarios"]
            self.assertAlmostEqual(float(inventory["value"]), 721_363 / ((680_316 + 706_427) / 2))
            self.assertEqual({item["year"] for item in inventory["inputs"]}, {2023, 2024})

            export = client.get("/api/demo/export.xlsx")
            self.assertEqual(export.status_code, 200)
            book = load_workbook(BytesIO(export.content), read_only=True)
            self.addCleanup(book.close)
            self.assertEqual(book.sheetnames, ["Ficha", "Balance", "Resultados", "Flujo", "Ratios", "Partidas de ratios"])
            rows = list(book["Resultados"].values)
            exported = next(row for row in rows if row[0] == "2D01ST")
            self.assertEqual(exported[4:6], (1_232_589, 1_275_355))
