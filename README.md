# wind80kW · Ventorq Technologies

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

El subbloque **Presupuesto, caja y compras** abre directamente los flujos del proyecto, sin la pestaña retirada «Calendario actual · Costos». Inicia con el ensamble 3D del archivo `ENSAMBLE TURBINA 80KW 03-12-26.IFC`: 2.082 elementos IFC convertidos, controles de vista, giro, zoom, aislamiento de conjuntos y consulta de piezas. La geometría comprimida y Three.js están incluidos y funcionan sin conexión en el HTML completo.

- Ingeniería, validación tecnológica y evaluación financiera de 10 y 80 kW.
- Capital, costos, hitos, control PMO y calendario de desembolsos.
- Flujos semanales y mensuales del proyecto, vista acumulada y detalle por categoría y componente. La contingencia procede de Monte Carlo: `(total a solicitar / presupuesto base sin contingencia - 1) × 100`; se asigna a cada actividad y categoría, incluida Compras. Se muestran base, reserva y total, sin duplicar la reserva ni usar el porcentaje de la URL.
- Monte Carlo, pruebas de estrés, sensibilidad tornado y Sobol, con informes HTML individuales y generales.
- Simulador VAWT completo, modelos 3D, análisis de pala, límites de diseño y costos.
- Despiece de compras, parámetros publicados y descarga HTML completa del proyecto. Las vistas de inversión, Gantt, compras, parámetros y simulaciones comparten el mismo estilo de botón de descarga HTML; cada exportación conserva su alcance y selección.
- Navegación por bloques y subbloques con títulos descriptivos y un listado de lo que se puede consultar. La categoría seleccionada del flujo se distingue con un fondo rojo tenue y una marca lateral.
- SUB BLOQUE 5: botón flotante «Descargar vista HTML» en sus diez pestañas. Exporta solo la pestaña activa con gráficos interactivos, tablas completas, desplegables y selecciones como referencia. En Evaluación 80 kW comienza en 01 Resultados y valorización. Archivo autónomo para uso sin conexión.
- Colores de categoría compartidos entre barras, Gantt y tablas de la página mediante `data/project_category_colors.json`; permanecen iguales al ordenar o filtrar.
- Gantt técnico interactivo encima de las simulaciones: categorías, actividades, filtros de responsable, escalas temporales y ficha de referencias. Escala inicial y restablecimiento en semanas. Incluido en la descarga HTML completa.
- Botón flotante PowerPoint junto a la descarga HTML: presentación PPTX de 18 diapositivas: conserva las 15 secciones del informe PDF original e intercala después de la introducción el ensamble completo (4), el despiece de rotor y estructura en seis paneles (5), y el eje y tren de potencia en dos paneles (6). Las vistas proceden del IFC original y se reencuadran individualmente; índice navegable y numeración actualizados. Incluye portada, imagen capturada del ensamble IFC, identidad Ventorq Technologies en grafito, marfil y cobre, flujo semanal/mensual, Gantt, simulaciones, compras, parámetros y trazabilidad. Conserva filtros independientes y supuestos aplicados; las simulaciones mantienen el horizonte completo. El HTML completo alinea todas las secciones al mismo ancho.
- Compras: mapas de calor de precio/plazo y holgura de entrega por componente, sensibilidad por variable y descarga HTML del escenario filtrado. La orden y el costo por atraso son supuestos editables; no alteran la tabla publicada ni se suman al flujo o a Monte Carlo.

## Organización

- `app.py`: entrada principal; `dashboard_runtime.py`: carga de los módulos del tablero.
- `analysis_option.py`, `capital_*`, `calendar_html.py`: capital, calendario y análisis de riesgo.
- `project_*`: flujos, simulaciones, compras, parámetros e informe completo.
- `valuation*`, `commercial_*`, `market_*`: evaluación financiera y comercial.
- `simulation_v2/`: simulación integrada, recursos gráficos, modelos y referencias utilizadas.
- `pilotos_ana_capex80kw_embedded.py`: simulación incorporada que utiliza la aplicación principal.
- `assets/`: estilos, componentes y plantillas HTML/JavaScript.
- `tests/`: pruebas y datos de prueba para continuar el desarrollo.

Los flujos del proyecto proceden de la hoja Flujo semanal y conservan la base y el calendario publicados. La contingencia adicional procede del Monte Carlo aplicado. Los supuestos de las simulaciones son editables y se conservan en sus descargas; no reemplazan los datos originales.

## Pruebas

```bash
python -m unittest discover -s tests -t . -q
```

Las pruebas del motor de sensibilidad de compras se ejecutan con Node.js (solo para desarrollo):

```bash
node --test tests/purchase_sensitivity.test.js
```

## Archivos locales

Se excluyen entornos virtuales, cachés, credenciales, reportes generados y el historial local `data/historial_cortes.csv`; la aplicación crea este historial cuando se guarda el primer corte. También se excluyen modelos geométricos anteriores y copias de origen que ya no se cargan. Se mantiene la licencia de Three.js junto a la biblioteca incluida.

## Despliegue

`render.yaml` y `runtime.txt` conservan la configuración de ejecución con Python 3.11. El comando del servicio es:

```bash
streamlit run app.py --server.port $PORT --server.address 0.0.0.0 --server.headless true
```

## Reconstruir el modelo IFC (solo desarrollo)

La aplicación usa `data/project_turbine.json.gz` y su auditoría, sin requerir IfcOpenShell en producción. El IFC original permanece fuera del repositorio. El proceso conserva todos los productos con representación, registra su SHA-256 y transforma únicamente la orientación y el origen; no modifica la escala. Las agrupaciones geométricas no se asignan automáticamente a categorías de costo.

```bash
python3.11 -m venv .ifc-build
.ifc-build/bin/python -m pip install -r tools/requirements-ifc.txt
.ifc-build/bin/python tools/convert_project_ifc.py /ruta/al/ensamble.IFC --output data/project_turbine.json.gz
```

### Activo tecnológico de 80 kW · STEP

El visor utiliza por defecto `data/project_turbine_80_step.json.gz`, convertido del STEP AP214 entregado, y conserva el IFC anterior como respaldo. El archivo original no se necesita en ejecución. Para reconstruir el activo, instala `tools/requirements-step.txt` en un entorno opcional y ejecuta `python tools/convert_project_step.py ARCHIVO.STEP --output data/project_turbine_80_step.json.gz`.

Las dimensiones proceden de envolventes BRep en metros; el volumen se calcula sobre sólidos cerrados con BRep válido, contando cada ocurrencia del ensamble. Se informa la cobertura y no se infiere volumen a partir de una caja. El STEP no declara masas ni densidades: el visor admite densidades asumidas por conjunto, sin valores iniciales, para estimar masa en kg. La suma puede ser parcial y no representa un peso certificado. El CSV conserva el alcance seleccionado, las unidades y el origen de la estimación.

### Paleta minimalista compartida

`minimal_theme.py` y `assets/minimal_theme.js` aplican grises, plomo y negro a la interfaz, tablas y gráficos de las pestañas, incluidas vistas HTML anidadas. Los adaptadores de presentación conservan los importes, etiquetas, fechas e identificadores originales. Las barras de gasto programado (`flow-data`) y las del Gantt (`gantt-data`) conservan su paleta por categoría dentro de sus gráficos; el resto de sus controles y tablas usa tonos neutros. Las fotografías y los materiales originales de los modelos CAD conservan su apariencia de origen.

En los informes HTML completos, cada sección se prepara con su tema antes de empaquetarla. Los gráficos de simulaciones conservan sus colores originales, mientras su cabecera, controles y tablas usan la paleta minimalista. El detalle por categoría conserva los indicadores de color de origen y el resaltado rojo claro; su título sigue la categoría seleccionada. Estas excepciones se declaran con atributos de presentación y no alteran importes ni supuestos.
