# Los 10 s son para el resultado básico; los extras llegan después

**Status:** accepted (2026-10-12)

El objetivo de analizar un par de imágenes en menos de 10 s no cabe con todo: el escenario 2 ya suma 9,67 s por partes, y ~10,3 s con la dirección del humo (R15). Así que el presupuesto se aplica al **resultado básico**: desde los dos archivos en disco hasta el análisis escrito (escena, detectores, medidas y capas), por el camino del escenario 1, con la imagen a tamaño real y en el portátil del ponente. Los **extras** (situar en el mapa, dirección del humo, propagación…) llegan después sin bloquear, cada uno con su propio presupuesto, y la web los añade cuando están.

**Consequences**

- Cada análisis guarda el tiempo de cada etapa, y una prueba falla si el resultado básico pasa de 10 s.
- Una pieza nueva en el camino básico tiene que caber en lo que queda del presupuesto, o pasar a ser un extra.

**Nota (2026-10-13):** en el escenario 1, la dirección del humo entra en el resultado básico, porque R06 calcula la máscara y la dirección juntas en ~0,6 s y el camino del escenario 1 se estimaba en 6–7 s. Es la regla de arriba, no una excepción: si la medida de punta a punta pasa de 10 s, vuelve a ser un extra. En el escenario 2, con R07, sigue siendo un extra.

**Nota (2026-10-13):** situar en el mapa es un extra que empieza después del resultado básico ([ADR 0009](0009-situar-en-el-mapa-vuelve-a-analizar.md)), así que el resultado básico es el mismo en los escenarios 1 y 2. La dirección del humo sigue la regla del escenario 1 también en el 2: entra en el resultado básico mientras quepa en 10 s. Además, el código no distingue escenarios (nota del 2026-10-13 en el [ADR 0002](0002-base-comun-y-piezas.md)).

**Nota (2026-10-15, triaje):** el par oficial de Ávila-Madrid mide 9930×6141 (61 Mpx), seis veces los casos con los que se fijó el presupuesto (3864×2564). Su resultado básico tarda 9,3 s en el PC de desarrollo y 11,5 s en el portátil. La regla no cambia: los 10 s valen para la imagen oficial a tamaño real en el portátil del ponente. Para bajarlo, se mide por franjas de filas, que da las mismas cifras y ahorra ~1,7 s.

**Nota (2026-11-26):** con esa optimización, el resultado básico de Ávila-Madrid tarda 6,4 s en un portátil Ryzen 5 5600H (la mejor de tres pasadas). Lo comprueba `backend/tests/acceptance/test_official_pair_budget.py`, que falla si pasa de 10 s.
