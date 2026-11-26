# El escenario 1 (dos PNG sin coordenadas) es la base

**Status:** accepted (2026-10-10)

Construimos primero para el peor caso: dos imágenes de 8 bits, True Color y SWIR, sin georreferencia, sin escala y sin datos externos. Es además lo más probable según el enunciado ("dos imágenes… dos composiciones"). Lo que funcione ahí funciona en los cuatro escenarios; los demás solo añaden piezas. Por eso los detectores trabajan con reflectancia aproximada, obtenida al invertir el render, y no dependen de bandas en bruto ni de coordenadas.

**Consequences**

- **Pasar del PNG a medidas físicas es crítico.** El True Color por defecto de Copernicus Browser no es lineal, así que hay que invertir su render (R01).
- **Sin coordenadas, el visor trabaja sobre la propia imagen**, no sobre un mapa. Las medidas van en píxeles mientras no haya escala.

**Nota (2026-10-15, triaje):** las imágenes oficiales tienen la forma del escenario 1 (JPEG de 8 bits sin coordenadas ni escala), y los mentores permiten datos externos. El objetivo pasa a ser el escenario 2 ([ADR 0011](0011-el-escenario-2-es-el-objetivo.md)), y este ADR sigue siendo la base.
