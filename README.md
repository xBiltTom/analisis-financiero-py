# Balance SMV

Consulta y analiza los estados financieros anuales publicados por la Superintendencia del Mercado de Valores del Perú. Busca por razón social o RUC, elige el ejercicio y revisa las partidas, sus variaciones y los ratios con sus fórmulas. Puedes exportar el análisis de un ejercicio a Excel y el historial en CSV.

La demostración abre el reporte anual individual de Cementos Pacasmayo 2024, con su comparativo de 2023, sin clave de API ni conexión externa.

## Ejecutar en local

Necesitas Python 3.12 y Node.js 20.19+ dentro de la rama 20, o 22.12+.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-api.txt
npm --prefix frontend ci
npm --prefix frontend run build
python -m uvicorn financial_api.main:app
```

Abre [http://127.0.0.1:8000](http://127.0.0.1:8000). La documentación interactiva de la API está en [`/docs`](http://127.0.0.1:8000/docs).

Para editar la interfaz con recarga automática, mantén FastAPI en el puerto 8000 y ejecuta `npm --prefix frontend run dev` en otra terminal. Vite envía las solicitudes `/api` a FastAPI.

## Qué muestra cada análisis

- **Vertical.** Los activos se expresan sobre activos totales, los pasivos sobre pasivos totales y el estado de resultados sobre ingresos ordinarios. Los flujos se expresan sobre el subtotal de su actividad cuando está disponible.
- **Horizontal.** Cada ejercicio se compara con la columna comparativa publicada en el mismo reporte. Si se reexpresó una partida, el valor puede diferir del publicado originalmente para ese año. Una base cero no produce un porcentaje.
- **Ratios.** El formato general de empresas tiene diez indicadores de liquidez, endeudamiento, rentabilidad y rotación. El detalle muestra los ejercicios y las partidas usados para cada fórmula. Un dato faltante o un divisor cero deja el indicador sin valor.

La consulta en vivo cubre reportes anuales desde 2010 cuando la SMV los devuelve para la empresa y el tipo solicitados. Los formatos sectoriales se pueden consultar, con ratios disponibles cuando se reconozcan las cuentas requeridas.

La vista **Historial** permite revisar hasta cinco ejercicios del mismo tipo de reporte en una tabla de importes, análisis vertical o variación interanual. La tabla mantiene separados los estados en otra moneda o escala y señala los ejercicios que no se pudieron consultar.

## Cómo llegan los datos

React y TypeScript presentan el análisis. FastAPI consulta los tres estados en el [servicio oficial de la SMV](https://mvnet.smv.gob.pe/ws_od_eeff/WebServiceInfoFinanciera.asmx), una vez por lote de ejercicio, tipo y estado, y los almacena por 24 horas en SQLite. Las lecturas siguen funcionando con la copia local durante una actualización. La empresa se identifica por su RPJ y cada partida por su código publicado.

| Ruta | Uso |
| --- | --- |
| `GET /api/demo` | Análisis de Pacasmayo disponible localmente |
| `GET /api/companies?year=2024&q=Pacasmayo` | Catálogo filtrado por empresa, RUC o RPJ |
| `GET /api/analyses/CD0005?year=2024` | Estados, porcentajes, ratios y fuentes |
| `GET /api/analyses/CD0005/export.xlsx?year=2024` | Exportación en Excel |

El valor predeterminado de `scope` es `individual`. Usa `scope=consolidado` para buscar reportes consolidados. Una consulta nueva devuelve `202` con `Retry-After` mientras se obtiene el lote. Sin una copia local, una indisponibilidad de la SMV se comunica con `503`. `SMV_DB_PATH` permite cambiar la ubicación predeterminada, `.data/smv.sqlite3`. Ejecuta un proceso de FastAPI para coordinar la sincronización.

## Pruebas y versión anterior

Con los requisitos de la API instalados, ejecuta `python -m unittest discover -s tests -p test_api.py`. El caso de regresión comprueba el comparativo, la identidad de las cuentas, los ratios y el contenido del Excel.

El flujo original de Streamlit se conserva como referencia. Se ejecuta con `requirements.txt` y `python -m streamlit run analizador_financiero.py`. Sus guías históricas están en [Docs](Docs/INDICE.md).

Fuente de datos: [Portal de Datos Abiertos de la SMV](https://mvnet.smv.gob.pe/SMV.OpenData.Web/Views/Datasets/Informacion_Financiera.aspx), bajo [ODbL](https://opendatacommons.org/licenses/odbl/). Balance SMV es un proyecto independiente.
