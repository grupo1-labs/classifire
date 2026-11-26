# Los extras se enchufan en un registro y reescriben el análisis

**Status:** accepted (2026-10-13)

El ADR 0007 deja fuera del resultado básico lo que no cabe en 10 s, pero no decía cómo llega después. Lo decidimos al diseñar el mapa, cuando situar en el mapa pasa a ser el primer extra de verdad.

Los extras siguen el mismo patrón que los detectores (`REGISTRY`): cada uno declara qué necesita (georreferencia, bandas, una fuente externa permitida…) y, si le falta algo, dice `not_applicable` con el motivo y el comando que lo arregla. Un ejecutor del pipeline los lanza en un orden fijo y en segundo plano después de escribir el resultado básico. Tras cada uno, reescribe `analysis.json` de forma atómica, como ya se hace con el básico.

- La web consulta el análisis cada segundo mientras quede algún extra `pending`.
- La CLI y el precálculo esperan a que terminen todos.
- La web estática solo ve análisis terminados.

Así, la web carga un análisis de una sola forma, venga de la API o de un archivo (ADR 0005), y un extra nuevo se añade sin tocar el ejecutor.

**Considered Options**

- **Eventos (SSE o websockets)**: la web se entera al momento, pero hacen falta un segundo canal y otro camino para la web estática.
- **Un archivo por extra, que la API o la web juntan al leer**: no se reescribe nada, pero la forma del análisis deja de ser una sola y hay que juntar las piezas en dos sitios.
- **Todo en la misma llamada**: lo más simple, pero rompe el presupuesto del resultado básico (ADR 0007).

**Consequences**

- Situar en el mapa va el primero, porque cambia la base (ADR 0009). Los demás extras trabajan ya sobre el análisis con georreferencia.
- `timings` sigue siendo el del resultado básico, y cada extra guarda sus propios segundos. La prueba de "< 10 s" mide siempre lo mismo.
- Un extra que falla no se lleva por delante el resultado básico: queda `failed` con el motivo (distinto de `not_applicable`, que es esperado) y el ejecutor sigue con el siguiente. No se corta por tiempo: se mide y se avisa si un extra pasa de su presupuesto.

**Excepción: las capas precalculadas de la galería**

Las carreteras afectadas, el viento, la propagación potencial y los días anteriores de Ávila-Madrid llegan a la web sin pasar por el registro: `scripts/precalcular_capas_web.py` los precalcula para cada par oficial de la galería en `frontend/public/capas/<slug>/`, y la web los carga aparte del análisis (`frontend/src/capas/`), sin tocar el contrato. Se hizo así para llevar a la app la maqueta del cliente final antes de la final del hackathon, sin tiempo para convertir cada capa en un extra.

- Solo valen para los pares oficiales de la galería: un par que se analiza en directo no los trae, y la web lo dice donde explica las fuentes.
- Si se regenera un precalculado de la galería, se vuelve a pasar el script: las carreteras, el viento y la propagación llevan el `analysis_id` del análisis del que salen.
- Pasar cada capa a su extra del registro queda pendiente. Entonces sobran el script y `frontend/public/capas/`.
