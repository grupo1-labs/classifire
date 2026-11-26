# R33 · reglas: resumen (15 oct, 14:15)

**Resultado.** Hay una regla de SAM 2 que pasa la puerta en todas las baterías y quita más orilla que
`orilla_estricta`. Es `sam2-agua-oscura`: el agua que segmenta SAM 2, recortada a B12 < 0,05, con los tres pasos de
`orilla_estricta`. Congelada a las 14:12 con otras dos en [../CONGELADAS.md](../CONGELADAS.md), antes de ver «lagos»
y el examen.

Medido con el arnés de R32 en el minipc. «Fallos» = casos con incendio que pierden más del 1 % del quemado que la
base ya acierta. Orilla = ha de orilla quitadas. Modo «sola», sobre F1, salvo donde se dice. Tablas completas en
[tablas.md](tablas.md).

| Batería | `orilla_estricta` | `sam2-agua-oscura` | `…-oscura-quitar60` | `sam2-agua` |
|---|---|---|---|---|
| r16 (48) | 0 fallos, peor 0,01 %, 11,2 ha | 0, 0,02 %, 240,7 ha | 0, 0,24 %, 239,8 ha | 0, 0,02 %, 154,4 ha |
| Madrid (96) | 0, 0,82 %, 100,8 ha | 0, 0,12 %, 205,6 ha | 0, 0,12 %, 206,7 ha | 0, 0,19 %, 105,9 ha |
| nubladas (12) | 0, 0,19 %, 0,1 ha | 0, 0,11 %, 29,6 ha | 0, 0,15 %, 28,9 ha | 0, 0,11 %, 25,0 ha |
| oficial (76) | 0, 0,25 %, 66,5 ha | 0, 0,37 %, 335,0 ha | 0, 0,45 %, 344,4 ha | 0, 0,30 %, 221,1 ha |
| Sierra Oeste (36, diseño) | 0, 0,12 %, 156,2 ha | 0, 0,07 %, 143,9 ha | 0, 0,12 %, 147,9 ha | **5 fallos**, 2,22 % |
| Sierra, sumada a `orilla_estricta` | — | +95,4 ha | +95,6 ha | +61,4 ha |
| Madrid con render supuesto | 0,5 ha | 46,1 ha | 46,6 ha | 27,4 ha |
| Madrid sin incendio (80 casos) | 26,8 ha | 460,4 ha | 477,6 ha | 356,7 ha |

## Lo que se aprendió

- **SAM 2 sin filtro se mete en el quemado.** En Sierra Oeste, el 26 jul, su «agua» mide 9.800–11.700 ha; los otros
  días, 500–1.750 ha. La franja de esa zona cae dentro del quemado y pierde el 1,2–2,2 % (vaso, 4,0 %; «quitar 60 m»,
  ~10 %). Es el caso de «lagos»: un incendio que llega a la orilla.
- **El filtro B12 < 0,05 lo arregla y quita más.** El quemado es claro en B12; el agua, no. Con el filtro, el 26 jul
  pierde el 0,06 % y la orilla quitada sube en todas las baterías (r16: de 154 a 241 ha).
- **«Quitar 60 m» no añade** sobre los tres pasos con la zona filtrada (±1–3 %) y pierde algo más (r16, 0,24 %).
- **El vaso de SAM no sirve aquí.** `sam2-vaso` falla el formato oficial (Sierra Oeste 26 jul, oficial-10m a 10 m:
  2,15 %). Ningún modelo da el vaso de verdad (etapa de modelos).
- **Con render supuesto** (Madrid), `sam2-agua-oscura` quita 46,1 ha donde `orilla_estricta` quita 0,5 ha: aquí el
  modelo gana a los umbrales. En r16, los 4 casos con render supuesto no tienen orilla que quitar.
- **El formato oficial** (10 m sin escala) no rompe ninguna de las tres: peor 0,37 % (Aragón, oficial-10m a 10 m).

## Coste (minipc, medido con carga)

- **SAM 2 cuesta por masa de agua, no por tamaño**: ~4,7 s por masa con 3 hilos (≤ 12 masas). Mediana 28 s a
  3864×2564 (6 masas) y 23 s a 2500×1546 (`inferencias.jsonl`, 158 máscaras).
- **A 3864×2564** (`tiempo_caso.py`, Sierra 24 jul, 3 masas, 4 hilos; `tiempo-3864x2564.txt`): SAM 2 tarda 12,0 s
  y los pasos, 1,3–1,6 s. La primera llamada suma ~5,8 s de cargar los pesos (17,8 s).
- **A 9930×6141** (`arnes.py tiempo`, el mismo caso ampliado, 4 hilos; `tiempo-9930x6141*.txt`):
  `sam2-agua-oscura` añade 32,0 s (SAM 2 con la carga de los pesos, 22,6 s; los pasos, 9,5 s) a los 15,5 s de cargar
  y detectar y los 3,3 s de F1. Memoria máxima, 6,6 GB. `sam2-agua` añade 38,0 s.
- **Portátil**: sin medir (no tiene torch). Estimo de 1 a 1,5 veces lo del minipc con los mismos hilos.
- **Para que quepa** (sin medir): sembrar solo las masas a ≤ 500 m de lo que marca F1 (lo demás no puede quitar nada).
  Otras opciones: SAM 2 en ONNX o como extra (ADR 0008).

## Lo que falta

- **r22** (trampas sin incendio): empezado a las 14:10 con las tres congeladas. A las 14:14 iba por 16 de 180
  casos: quitaban 12,1 ha (`sam2-agua-oscura`), 12,2 ha (`…-quitar60`) y 30,2 ha (`sam2-agua`). Sigue corriendo en
  el minipc y escribe en `resultados/r22.jsonl` de allí.
- **«lagos» y el examen**: sin medir, a propósito.
- **«Otra ganancia»**: el arnés no tiene esos casos. El render supuesto solo está en r16, Madrid y r22.
