# Situar en el mapa vuelve a analizar la escena con la georreferencia

**Status:** accepted (2026-10-13)

En el escenario 2, el registro da la georreferencia de los PNG después del resultado básico (ADR 0007), que se calculó en píxeles y con la escala supuesta. Al terminar el registro, **se vuelve a analizar la misma escena con la georreferencia**, por el mismo camino que una escena que ya la trae del archivo (escenario 3). Así hay un solo camino para cualquier escena con georreferencia: los filtros que miden distancias usan la escala real, y las hectáreas y los contornos en lon/lat salen igual en los dos escenarios.

La georreferencia de una escena sale de la primera fuente disponible:

1. el archivo (conocida);
2. la declarada por los mentores (conocida);
3. el registro (aproximada, y solo si la biblioteca de referencia está permitida);
4. ninguna.

La escala sale de la georreferencia si la hay; si no, de la declarada, y si no, de la supuesta. Si la declarada y la de la georreferencia difieren más de un 5 %, se avisa y gana la georreferencia.

**Nota:** la escala declarada se admite de 1 a 1000 m/px. Fuera de ahí se rechaza con un 422 de una línea, aunque haya georreferencia: no es la de una de estas imágenes, y lo absurdo rompía el análisis. Dentro del rango sigue la regla de arriba.

**Considered Options**

- **Transformar los contornos ya calculados** (píxeles → afín → lon/lat): unos segundos más rápido, pero es un segundo camino de código, y los filtros se quedan con la escala supuesta.

**Consequences**

- El extra de registro cuesta lo que el registro (≤ 5 s) más un análisis completo (≤ 10 s). El mapa tiene que estar listo ≤ 15 s después del resultado básico.
- El análisis conserva su identificador y la web lo recarga. Las capas pueden cambiar un poco entre la versión en píxeles y la georreferenciada, porque los filtros usan otra escala.
