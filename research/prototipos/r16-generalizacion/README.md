# R16: generalización a otros incendios

El entregable es [generalizacion.md](../../teledeteccion/generalizacion.md). Aquí están el código y los resultados.

| Archivo | Qué hace |
| --- | --- |
| `incendios.py` | Los 8 incendios y Sierra Oeste (en muestra), con su activación de EMS, sus fechas y su caja. |
| `buscar_fechas.py` | Las escenas de Earth Search del día de EMS y las candidatas a control. Solo consulta. |
| `descargar_escenas_utm.py`, `descargar_todo.sh` | Las escenas, con la UTM de cada zona (copia de `scripts/descargar_escenas.py`). |
| `descargar_ems_del.py` | Solo las delineaciones de EMS que se usan. |
| `generar_todos.sh` | Los casos de formato, con `scripts/generar_casos.py`. |
| `auxiliares.py` | WorldCover, EFFIS 2018–2025, SCL y NBR en la malla de cada escena. |
| `medir.py` | Las métricas frente a EMS, el catálogo de lo que sobra, el desglose de lo que falta y las reglas enchufables. |
| `reglas.py`, `test_reglas.py` | Reglas de limpieza puras, con sus pruebas. |
| `tablas.py` | Las tablas en Markdown (`--largo`: cada regla, fila a fila). |
| `umbral.py` | La sensibilidad al umbral de NBR (`--tabla`). |
| `experimento_distancia.py` | `trozos_lejos_de_probable` con 4 distancias. |
| `vista_general.py`, `miniaturas.py` | Las 8 vistas generales y las 31 miniaturas del catálogo. |
| `resultados.json`, `umbral.json`, `miniaturas.json` | Lo medido. |

Los datos, fuera de git, están en `data/external/r16-generalizacion/`. Los comandos, en el §9 del entregable.

**Una regla para R24:** `regla(scene, detections) -> {"burned_area": máscara a quitar, "active_fire": máscara a quitar}`. Se pasa con `--regla modulo:funcion[,…]`, desde `backend/`.
