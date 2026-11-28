"""Cliente del servicio SOAP de Datos Abiertos de la SMV."""

import json
import xml.etree.ElementTree as ET
from enum import StrEnum

import httpx

SMV_URL = "https://mvnet.smv.gob.pe/ws_od_eeff/WebServiceInfoFinanciera.asmx"
NAMESPACE = "http://tempuri.org/"
SOAP = "http://www.w3.org/2003/05/soap-envelope"
MAX_PAYLOAD = 32 * 1024 * 1024

SOURCE_DOCS = {
    "balance": "https://mvnet.smv.gob.pe/SMV.OpenData.Web/Views/Datasets/Balance_General.aspx",
    "resultados": "https://mvnet.smv.gob.pe/SMV.OpenData.Web/Views/Datasets/EstResult.aspx",
    "flujo": "https://www.smv.gob.pe/SMV.OpenData.Web/Views/Datasets/FluEfe.aspx",
}

OPERATIONS = {
    "balance": "obtener_BalanceGeneral",
    "resultados": "obtener_GanciaPerdida",
    "flujo": "obtener_FlujoEfectivo",
}


class Scope(StrEnum):
    INDIVIDUAL = "individual"
    CONSOLIDATED = "consolidado"


class SMVError(Exception):
    """La SMV no entregó una respuesta que se pueda procesar."""


def envelope(statement: str, year: int, scope: Scope) -> bytes:
    operation = OPERATIONS[statement]
    body = ET.Element(f"{{{SOAP}}}Envelope")
    method = ET.SubElement(ET.SubElement(body, f"{{{SOAP}}}Body"), f"{{{NAMESPACE}}}{operation}")
    ET.SubElement(method, f"{{{NAMESPACE}}}Ejercicio").text = str(year)
    ET.SubElement(method, f"{{{NAMESPACE}}}Periodo").text = "A"
    ET.SubElement(method, f"{{{NAMESPACE}}}Tipo").text = "I" if scope == Scope.INDIVIDUAL else "C"
    return ET.tostring(body, encoding="utf-8")


async def fetch(client: httpx.AsyncClient, url: str, statement: str, year: int, scope: Scope) -> list[dict]:
    try:
        async with client.stream(
            "POST", url,
            headers={"Content-Type": "application/soap+xml; charset=utf-8"},
            content=envelope(statement, year, scope),
        ) as response:
            response.raise_for_status()
            payload = bytearray()
            async for chunk in response.aiter_bytes():
                payload.extend(chunk)
                if len(payload) > MAX_PAYLOAD:
                    raise SMVError("La respuesta de la SMV supera el tamaño admitido.")

        if b"<!DOCTYPE" in payload.upper():
            raise SMVError("La respuesta de la SMV contiene una declaración XML no admitida.")
        root = ET.fromstring(payload)
        result = root.find(f".//{{{NAMESPACE}}}{OPERATIONS[statement]}Result")
        if result is None or result.text is None:
            raise SMVError("La respuesta de la SMV no contiene el resultado solicitado.")
        rows = json.loads(result.text)
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise SMVError("La SMV devolvió un formato de datos inesperado.")
        return rows
    except (httpx.HTTPError, ET.ParseError, ValueError) as exc:
        raise SMVError("No se pudo obtener el estado financiero de la SMV.") from exc
