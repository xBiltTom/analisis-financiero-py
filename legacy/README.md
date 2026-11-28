# Versión original de Streamlit

Esta carpeta conserva la primera versión del analizador financiero, la automatización de descargas con Selenium y sus ejemplos. La interfaz principal de Balance SMV usa FastAPI y React, con una consulta directa a la SMV. Las instrucciones de esa versión están en el [README del proyecto](../README.md).

Para ejecutar esta versión como referencia, activa un entorno de Python 3.12 y, desde la raíz del repositorio:

```bash
cd legacy
python -m pip install -r requirements.txt
python -m streamlit run analizador_financiero.py
```

La descarga automática usa Selenium Manager. Para habilitar la interpretación con Groq, copia `.env.example` a `.env` dentro de esta carpeta y configura la clave.

En este directorio, `python -m unittest discover -s tests` ejecuta la referencia de Pacasmayo 2024 con los archivos de [ejemplo](ejemplos/). Las [guías históricas](Docs/INDICE.md) documentan las versiones anteriores.
