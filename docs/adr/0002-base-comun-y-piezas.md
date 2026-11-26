# Una base común y piezas por escenario, no un programa por escenario

**Status:** accepted (2026-10-10)

Los cuatro escenarios son cuatro caminos por la misma herramienta:

- **Base común**: escena común, detectores y métricas, API y visor.
- **Piezas que se enchufan según el escenario**:
  - de entrada: cargar PNG, cargar GeoTIFF/bandas, situar en el mapa, datos públicos;
  - extras: mapa 2D/3D, slider temporal, contexto, IA.

Toda entrada se convierte en una **escena común** antes de llegar a los detectores, así que estos no saben de dónde vienen las imágenes. Así la detección se programa una sola vez, varias personas y agentes trabajan en paralelo en piezas distintas sin pisarse, y la arquitectura se explica al jurado en un minuto. El núcleo no sabe nada de la interfaz y se puede usar desde la línea de comandos, lo que permite precalcular resultados para la demo.

**Consequences**

Cambiar la escena común o la API afecta a todos. Por eso esos cambios los confirma el responsable del equipo.

**Nota (2026-10-12):** "base común" son los contratos (escena común, detector, análisis, API y visor) y el código compartido, no una cadena idéntica en los cuatro escenarios. Los filtros dependen del render, el formato, la escala y las bandas presentes (R01, R05), así que cada detector mira qué trae la escena y elige su variante, o declara que no aplica.

**Nota (2026-10-13):** el código no pregunta por el escenario. Cada pieza decide por lo que trae la escena (radiometría, georreferencia y su origen, escala y bandas presentes) y por las fuentes externas permitidas. Estas son una opción del análisis (`external_sources`, por defecto ninguna) que se guarda en el propio análisis. El número de escenario es solo una etiqueta para la ficha, el triaje y la presentación. Al llegar las imágenes, cambiar de escenario es cambiar opciones o datos, no código.
