# El escenario 2 es el objetivo; el escenario 1 sigue siendo la base

**Status:** accepted (2026-10-15)

En el triaje del 15 oct, Indra dio tres pares de JPEG de 8 bits, sin coordenadas ni escala: Ávila-Madrid (26 jul), Niebla (8 ago) y La Mierla (21 jul). Es la forma del escenario 1. Pero los mentores permiten los datos externos que queramos, así que **estamos en el escenario 2**. Lo que enseñamos en la demo y en la evaluación es el par oficial situado en el mapa: hectáreas reales, la comparación con Copernicus EMS donde la haya y los extras que necesitan georreferencia (los núcleos cercanos, las carreteras afectadas…).

El [ADR 0004](0004-escenario-1-como-base.md) sigue en pie: la base se construye para el escenario 1, y los detectores no dependen de coordenadas ni de datos externos. Hay dos razones:

- **Puede que el registro no sitúe la imagen en el mapa.** La organización puede evaluar con imágenes que no conocemos. El 15 oct pasaba con Niebla y La Mierla: la biblioteca de referencia solo cubría la Sierra Oeste y Tres Cantos (las dos zonas se añadieron después). Sin georreferencia, el resultado vuelve al del escenario 1, en píxeles y sobre la imagen, y dice por qué.
- **El resultado básico sale antes que el registro** ([ADR 0007](0007-presupuesto-del-resultado-basico.md) y [ADR 0009](0009-situar-en-el-mapa-vuelve-a-analizar.md)), y es el mismo en los dos escenarios.

**Considered Options**

- **Una nota en el ADR 0004**: más corta, pero la decisión queda menos a la vista. Se eligió un ADR nuevo.

**Consequences**

- Lo del escenario 2 pasa a ser prioritario: el registro, la biblioteca de referencia y los extras con georreferencia. Las bandas (escenarios 3 y 4) quedan como lo que ya había, sin trabajo nuevo.
- Situar en el mapa una escena que no está en la biblioteca de referencia es ahora una línea de trabajo propia, porque es lo que mide la evaluación con imágenes nuevas.
- El par oficial se precalcula con `external_sources: ["all"]`.
- Ávila-Madrid mide 9930×6141, diez veces más píxeles que los casos de prueba. Tiene que caber en el presupuesto del ADR 0007.
- **La imagen Wildfires no es una entrada.** Es la tercera composición que traen Niebla y La Mierla, y resalta el incendio. Sirve para validar donde no hay EMS.
- **Copernicus EMS deja de ser una capa de la web** (16 oct: «Vamos a quitar la comparación con el Copernicus como capa»). La demo ya no enseña «la comparación con Copernicus EMS» en el mapa: EMS sigue siendo la verdad de la validación y el contraste de las cifras, como la propagación frente al día siguiente.
