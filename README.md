<div align="center">

# 🔥 ClassiFire

**Detecta un incendio forestal en dos imágenes del satélite Sentinel-2, aunque el humo lo tape, y da a los servicios de emergencia el perímetro y las hectáreas que necesitan para sus comunicados.**

Fuego activo, área quemada, perímetro y humo en menos de 10 segundos, sin conexión.<br>
Después, el incendio situado en el mapa, con hectáreas reales, núcleos cercanos y carreteras afectadas.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white) ![React](https://img.shields.io/badge/React-TypeScript-61DAFB?logo=react&logoColor=black) ![MapLibre](https://img.shields.io/badge/MapLibre_GL-3D-396CB2?logo=maplibre&logoColor=white) ![Sentinel-2](https://img.shields.io/badge/Sentinel--2-Copernicus-0B3D91) ![Offline](https://img.shields.io/badge/funciona-sin_conexi%C3%B3n-2EA44F) ![Licencia: MIT](https://img.shields.io/badge/licencia-MIT-green)

<sub>🥇 <a href="https://www.uma.es/sala-de-prensa/noticias/destacadas-empresas-del-sector-tecnologico-entregan-los-premios-del-tercer-malackathon/"><b>Primer puesto</b></a> en el reto de <b>Indra</b> · III Malackathon · ETSII, Universidad de Málaga · octubre de 2026</sub>

<br>

![ClassiFire en marcha: el incendio de Ávila-Madrid situado en el mapa 3D, con la propagación modelada, los núcleos cercanos y las carreteras afectadas](docs/capturas/demo.webp)

</div>

---

## El problema

Durante un incendio, los servicios de emergencia necesitan dos cosas para sus comunicados: **el perímetro y las hectáreas**. Sentinel-2 pasa como mucho una vez al día y el humo tapa casi todo. Lo que les falta es un mapa fiable en minutos, también bajo el humo.

ClassiFire recibe dos imágenes de la misma escena y las analiza solo:

| Imagen | Qué se ve |
|---|---|
| **True Color** (color real) | Lo que vería el ojo humano. El humo lo tapa casi todo. |
| **SWIR** (infrarrojo de onda corta) | Atraviesa el humo. Las llamas salen en rojo intenso, lo quemado en granate y la vegetación sana en verde. |

![La misma zona en color real y en SWIR, con el humo, el fuego activo, el área quemada y el embalse señalados](docs/diagramas/1-reto.png)

---

## Qué enseña

| | Qué ve el servicio de emergencias | Para qué le sirve |
|---|---|---|
| 🟧 | **Fuego activo**, en tres niveles | Dónde arde en el momento de la imagen |
| 🟥 | **Área quemada**, con horquilla | La cifra del comunicado: «unas 31.500 ha» |
| 〰️ | **Perímetro del incendio**, una sola línea | El contorno que se publica, y sus km |
| 🌫️ | **Humo** y lo que puede ocultar | Dónde la cifra se puede quedar corta |
| 🏘️ | **Núcleos cercanos**, con distancia, rumbo y habitantes | A quién afecta |
| 🛣️ | **Carreteras afectadas** | Por dónde no pasan los bomberos |
| 📋 | **Parte de situación** (SITREP) y comunicado | Pasar la situación a otro puesto en una frase |
| 🗺️ | **Mapa 2D y 3D** sobre la ortofoto PNOA, con el viento | Situarse |
| 📤 | **Exportar a GeoJSON** | Meterlo en su SIG |

La herramienta informa; no recomienda medios.

<div align="center">

![Detalle del mapa: fuego activo en naranja, área quemada en granate, perímetro, viento y carreteras afectadas](docs/capturas/demo-1-situacion.png)

</div>

---

## Resultados con los tres pares oficiales

Indra dio tres pares: JPEG de 8 bits, **sin coordenadas ni escala**. La verdad de referencia es [Copernicus EMS](https://emergency.copernicus.eu/).

| Par oficial | Análisis sobre la imagen | Situado en el mapa | Área quemada frente a EMS | Fuego activo |
|---|---|---|---|---|
| **Ávila-Madrid** · 26 jul · 9930×6141 px | ✅ 6,4 s | ✅ 1.456 puntos, error de 10,9 m | EMSR900: **precisión 0,90**, recall 0,77, **IoU 0,71** (0,84 sin contar ±25 m del borde de EMS) | El **75 %** de los frentes de EMS, a ≤ 40 m del nuestro |
| **La Mierla** (Guadalajara) · 21 jul | ✅ 1,3 s | ✅ 1.608 puntos, error de 19,1 m | EMSR898: **precisión 0,95**, recall 0,71, **IoU 0,68** | El **91 %** de las llamas de la imagen Wildfires |
| **Niebla** (Huelva) · 8 ago | ✅ 0,8 s | ✅ 1.162 puntos, error de 18,1 m | EMSR913: **precisión 0,90**, recall 0,68 ¹ | El **99 %** de las llamas de la imagen Wildfires |

- **Precisión**: de lo que marcamos como quemado, cuánto marca también EMS. **Recall**: de lo que marca EMS, cuánto encontramos. **IoU** (intersección sobre unión): cuánto se solapan las dos áreas; 1 sería idéntica.
- **Casi sin falsas alarmas.** En Ávila-Madrid, de las 31.525 ha que marcamos en toda la imagen, solo 38 (el 0,1 %) quedan a más de 100 m de alguna área de EMS.
- **Probado en otros incendios.** Los umbrales se desarrollaron sobre todo con escenas de la Sierra Oeste, el incendio de Ávila-Madrid. La Mierla y Niebla son incendios distintos.
- **Cómo se mide.** Los tiempos son del resultado básico en un portátil (Ryzen 5 5600H), por la CLI y sin datos externos, la mejor de tres pasadas; [`test_official_pair_budget.py`](backend/tests/acceptance/test_official_pair_budget.py) falla si Ávila-Madrid pasa de 10 s. Las cifras de Ávila-Madrid salen de [`metricas.py`](research/prototipos/triaje-15-oct/ems-madrid/metricas.py) ([resultado](research/prototipos/triaje-15-oct/ems-madrid/oficial-metricas.json)); las de La Mierla y Niebla se midieron igual el 15 de octubre ([diagrama de validación](docs/diagramas/9-validacion.png)).
- ¹ La imagen de Niebla (8 ago, 11:20) cae entre dos delineaciones de EMS: la precisión es frente a la del 9 ago y el recall frente a la del 8 ago, así que no hay un IoU único.

---

## Cómo detecta

Las imágenes llegan **pintadas**: son colores, no medidas. ClassiFire deshace cómo las pintó Copernicus Browser, recupera cinco bandas aproximadas (B02, B03, B04, B8A y B12) y aplica una regla física a cada capa. Cada umbral tiene su porqué en la investigación de [`research/teledeteccion/`](research/teledeteccion/).

![Del JPEG a la física: de las dos imágenes a las cinco bandas, y de ahí al fuego activo, el humo, el área quemada y el perímetro](docs/diagramas/7-como-detectamos.png)

---

## Arquitectura

Lo urgente sale primero y lo demás llega después, sin bloquearlo.

1. **Resultado básico, en menos de 10 s.** Sin datos externos: funciona con cualquier imagen nueva.
2. **Extras, en segundo plano.** El **registro** compara la imagen con escenas de referencia de Sentinel-2, la sitúa en el mapa y la vuelve a analizar con la escala real. De ahí salen las hectáreas, el relieve 3D, los núcleos y las carreteras. Si no reconoce la zona, se queda en el resultado básico y dice por qué.

![Arquitectura de ClassiFire: escena común, detectores, medidas, análisis tipado y web, con los extras en segundo plano](docs/diagramas/6-arquitectura.png)

```
backend/src/wildfire/
├── inputs/         archivos → escena (JPEG, PNG, GeoTIFF o bandas sueltas) y triaje
├── core/           escena, detectores, medidas y contrato del análisis (sin web ni disco)
├── extras/         lo que llega después del resultado básico, uno por módulo
├── registration/   situar en el mapa con OpenCV
├── api/            FastAPI
└── cli.py          wildfire analyze | triage | serve | precompute
frontend/           React + Vite + TypeScript, MapLibre GL y deck.gl
pitch/              la presentación 3D con React Three Fiber
```

Las decisiones importantes están escritas como ADR (registros de decisiones de arquitectura) en [`docs/adr/`](docs/adr/).

---

## Stack

| Capa | Tecnología |
|---|---|
| Procesado | Python 3.12 con uv · numpy · SciPy · scikit-image · OpenCV |
| API | FastAPI, con un contrato tipado (Pydantic → TypeScript) |
| Web | React · Vite · TypeScript · Tailwind · shadcn/ui |
| Mapa | MapLibre GL con relieve 3D · deck.gl |
| Presentación | three.js con React Three Fiber |
| Pruebas | pytest y Vitest, contra Copernicus EMS |
| Despliegue | Local y sin conexión para la demo; estático en Vercel con resultados precalculados |

---

## Arrancarlo

Necesita Linux, macOS o WSL, [uv](https://docs.astral.sh/uv/) y Node 22.

```bash
make setup     # dependencias del backend, la web y la presentación
make demo      # web + API sin conexión en http://127.0.0.1:8000
make test      # pruebas rápidas
```

Analizar un par desde la terminal:

```bash
cd backend
uv run wildfire triage   <true_color.jpg> <swir.jpg>   # qué es, sin analizar
uv run wildfire analyze  <true_color.jpg> <swir.jpg>   # el análisis completo
```

Los pares oficiales están en [`data/reto/`](data/reto/LEEME.md).

---

## Documentación

| Documento | Qué contiene |
|---|---|
| [docs/preparacion.md](docs/preparacion.md) | Anexo técnico: bandas, formatos, triaje y kit sin conexión |
| [docs/adr/](docs/adr/) | Las decisiones de arquitectura |
| [GLOSSARY.md](GLOSSARY.md) | El vocabulario del dominio |
| [research/](research/README.md) | Investigación: el índice de R01–R36, con su nota y su prototipo |
| [docs/diagramas/](docs/diagramas/) | Todos los diagramas |
| [docs/proceso.md](docs/proceso.md) | Cómo trabajamos los cuatro a la vez, con agentes de IA |

## Cómo lo desarrollamos

Cuatro personas, cada una con sus agentes de IA, trabajando a la vez sobre `main`. Lo que hace fiable el resultado se puede comprobar en el repositorio:

- **Las pruebas de aceptación deciden.** Cada escenario tiene sus umbrales de aceptación en [`backend/tests/acceptance/`](backend/tests/acceptance/), y un hook `pre-push` y la CI pasan las pruebas que puede romper cada cambio.
- **El criterio, antes que los datos.** Cada umbral sale de una investigación (R01–R36) con un criterio fijado antes de mirar los datos nuevos, con la hora anotada. Las reglas congeladas (`CONGELADO.md`) no se tocan después ([`research/`](research/README.md)).
- **Verificación independiente.** Varias investigaciones tienen una verificación con código propio que intenta refutar sus cifras, y las revisiones R13, R15, R26 y R29 repasan otras.
- **Medidas reproducibles.** Las cifras frente a Copernicus EMS y los diagramas salen de scripts del repositorio que dicen cómo rehacerlos. Los resultados de los prototipos no se versionan: se regeneran.

Más detalle en [docs/proceso.md](docs/proceso.md).

---

## Equipo

Primer puesto en el reto de Indra del III Malackathon (ETSII, Universidad de Málaga, 15–16 de octubre de 2026), según la [nota de prensa de la Universidad de Málaga](https://www.uma.es/sala-de-prensa/noticias/destacadas-empresas-del-sector-tecnologico-entregan-los-premios-del-tercer-malackathon/), donde el equipo figura como «Grupo 1»:

- **Juan Diego Bermúdez** ([juandiego-bmu](https://github.com/juandiego-bmu))
- **Yeray Peralta** ([yerayperalta](https://github.com/yerayperalta))
- **Brian Polo** ([plc50](https://github.com/plc50))
- **Roberto Sánchez** ([r0zh](https://github.com/r0zh))

Este repositorio publica el resultado final del hackathon. El historial de desarrollo (los commits, las tareas y el flujo de trabajo con agentes de IA) está en el repositorio privado del equipo; cómo nos organizamos está en [docs/proceso.md](docs/proceso.md).

## Licencia

El código se publica con la [licencia MIT](LICENSE).

<div align="center">
<br>
<sub>Datos: contiene datos modificados de Copernicus Sentinel (ESA/Copernicus, 2026), Copernicus EMS, PNOA © IGN, INE y © OpenStreetMap.</sub>
</div>
