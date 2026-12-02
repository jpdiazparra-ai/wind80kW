# wind80kW · Axial Energy

Aplicación Streamlit de ingeniería, inversión y planificación para turbinas de 10 y 80 kW. Esta carpeta contiene la versión actual del código y los recursos que utiliza, lista para continuar el desarrollo como proyecto independiente.

## Ejecutar

Se recomienda Python 3.11, compatible con las dependencias fijadas.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py --server.address 127.0.0.1
```

Abrir http://localhost:8501. Las fuentes publicadas de Google Sheets se consultan desde los enlaces definidos en el código; requieren conexión a internet. El repositorio no modifica esas planillas. Los modelos geométricos y las referencias de respaldo utilizadas por el simulador están incluidos.

## Funciones

- Ingeniería, validación tecnológica y evaluación financiera de 10 y 80 kW.
- Capital, costos, hitos, control PMO y calendario de desembolsos.
- Flujos semanales y mensuales del proyecto, vista acumulada y detalle por categoría y componente.
- Monte Carlo, pruebas de estrés, sensibilidad tornado y Sobol, con informes HTML individuales y generales.
- Simulador VAWT completo, modelos 3D, análisis de pala, límites de diseño y costos.
- Despiece de compras, parámetros publicados y descarga HTML completa del proyecto.

## Organización

- `app.py`: entrada principal; `dashboard_runtime.py`: carga de los módulos del tablero.
- `analysis_option.py`, `capital_*`, `calendar_html.py`: capital, calendario y análisis de riesgo.
- `project_*`: flujos, simulaciones, compras, parámetros e informe completo.
- `valuation*`, `commercial_*`, `market_*`: evaluación financiera y comercial.
- `simulation_v2/`: simulación integrada, recursos gráficos, modelos y referencias utilizadas.
- `pilotos_ana_capex80kw_embedded.py`: simulación incorporada que utiliza la aplicación principal.
- `assets/`: estilos, componentes y plantillas HTML/JavaScript.
- `tests/`: pruebas y datos de prueba para continuar el desarrollo.

Los importes del calendario se obtienen de las columnas publicadas de Costos según los filtros del tablero. Los supuestos de las simulaciones son editables y se conservan en sus descargas; no reemplazan los datos originales.

## Pruebas

```bash
python -m unittest discover -s tests -t . -q
```

## Archivos locales

Se excluyen entornos virtuales, cachés, credenciales, reportes generados y el historial local `data/historial_cortes.csv`; la aplicación crea este historial cuando se guarda el primer corte. También se excluyen modelos geométricos anteriores y copias de origen que ya no se cargan. Se mantiene la licencia de Three.js junto a la biblioteca incluida.

## Despliegue

`render.yaml` y `runtime.txt` conservan la configuración de ejecución con Python 3.11. El comando del servicio es:

```bash
streamlit run app.py --server.port $PORT --server.address 0.0.0.0 --server.headless true
```
