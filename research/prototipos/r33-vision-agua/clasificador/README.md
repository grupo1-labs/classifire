# R33, clasificador ligero propio: la orilla y el vaso desde los dos JPEG

Un modelo por píxel (HistGradientBoosting de scikit-learn, 587 KB) que separa, entre lo que marca la cadena de F1,
la **orilla o el vaso** del **quemado real**. Solo usa las cinco bandas tal como las ve la app tras cargar las dos
imágenes de 8 bits. No necesita coordenadas ni escala, y vale también con render supuesto. Entrenado solo en sitios
que no están en ninguna batería de prueba. El estado y las cifras están en «Resultados».

## Qué hay

| Archivo | Qué hace | Máquina |
|---|---|---|
| `sitios.py` | Busca por STAC (Earth Search, sin cuenta) las escenas de entrenamiento y comprueba que ninguna corta una batería usada ni las zonas oficiales → `sitios-entreno.json` (21 escenas) | minipc |
| `gsw.py` | Baja GSW occurrence y max_extent de cada sitio (las etiquetas del vaso) | minipc |
| `rasgos.py` | Los 27 rasgos por píxel (bandas, índices, agua propia, vecindad a 2, 6 y 18 px, densidad de lo marcado). `python rasgos.py` se comprueba solo | las dos |
| `muestras.py` | Pasa la cadena con un gancho que solo mira, y guarda rasgos y etiquetas de lo marcado | minipc |
| `entrenar.py` | `validar`: deja cada sitio fuera y elige el umbral. `final`: entrena con todo → `modelo.pkl` y `resultados/parametros.json` | minipc |
| `candidatas.py` | v1, congelada a las 14:13 (`CONGELADO.md`): `clasif_vaso` (umbral 0,97) y `clasif_vaso_estricto` (0,99), por píxel | las dos |
| `candidatas_v2.py` | v2, el mismo modelo decidido por trozo: `clasif_trozo` y `clasif_trozo_estricto` | las dos |
| `diagnostico.py` | Dónde está el quemado real que quita una candidata (distancia al agua y conexión) | minipc |
| `resultados/` | `validacion.json`, `parametros.json` y los JSONL del arnés (`arnes-<batería>.jsonl` de la v1, `v2-<batería>.jsonl`) | — |

## Cómo se ejecuta

En el minipc, primero `export PATH=$HOME/.local/bin:$PATH`. Los pasos con red van desde la raíz del repo; los demás,
desde `backend/` con el venv de R33, que tiene scikit-learn 1.9.1: `PY=../data/external/r33-vision/venv/bin/python`.

```bash
uv run research/prototipos/r33-vision-agua/clasificador/sitios.py
G=research/prototipos/r32-agua-externa/formato-oficial/generar.py; D=data/external/r33-vision/clasificador/datos
uv run $G descargar --sitios research/prototipos/r33-vision-agua/clasificador/sitios-entreno.json --datos $D --procesos 4
uv run $G casos --datos $D
uv run research/prototipos/r33-vision-agua/clasificador/gsw.py
cd backend
$PY ../research/prototipos/r33-vision-agua/clasificador/muestras.py --procesos 4      # ~10 min
$PY ../research/prototipos/r33-vision-agua/clasificador/entrenar.py validar            # ~6 min
$PY ../research/prototipos/r33-vision-agua/clasificador/entrenar.py final --umbral 0.97
$PY ../research/prototipos/r32-agua-externa/arnes/arnes.py medir r16 ../research/prototipos/r33-vision-agua/clasificador/candidatas.py <salida.jsonl> --procesos 3
```

En el portátil no hay scikit-learn en ningún venv. Para medir allí, desde `backend/`:
`uv run --with scikit-learn==1.9.1 python ../research/prototipos/r32-agua-externa/arnes/arnes.py tiempo …`.

## Dónde están los datos

- **minipc**, en `data/external/r33-vision/clasificador/`:
  - `datos/`: escenas y casos de entrenamiento (21 escenas, 42 casos);
  - `fuentes/<sitio>/`: GSW;
  - `muestras/`: los `.npz` de rasgos y etiquetas (2,39 M muestras), y `muestras.jsonl`;
  - `modelo.pkl`, `cache/` (las referencias de EMS rasterizadas) y `logs/`.
- **Portátil**: una copia de `modelo.pkl` (el mismo sha256) y `logs/` con los tiempos.

## Decidido (dime si lo cambio)

- **Las etiquetas.**
  - Orilla o vaso: lo marcado antes de los trozos (`q`) a ≤ 30 m de GSW (occurrence > 0 o max_extent) y a > 100 m del quemado de referencia.
  - Negativo: lo marcado dentro de la referencia, también junto al agua, o a > 150 m del vaso.
  - Lo intermedio no entra.
  - Como máximo 40.000 muestras por clase y caso.
- **El entrenamiento.**
  - Sierra Oeste (diseño): las 6 fechas de «sierra», en png-lineal y cb-por-defecto-jpg.
  - 9 embalses sin incendio (2023 y 2025).
  - 3 incendios de EMS junto a embalses que la batería nueva no eligió.
  - Cada escena nueva, a 10 m (oficial-10m) y a 20 m (cb-por-defecto-jpg), sin escala.
  - Regiao Norte 2024 (EMSR760 AOI04) se quitó porque su caja, con margen, corta Touvedo.
- **Los rasgos.** Los radios van en píxeles, porque sin escala la app no sabe los metros. El agua propia es la de R17 sin el filtro de área.
- **El peso.** Cada sitio pesa lo mismo; las clases, equilibradas.
- **El umbral.** Lo fija una regla escrita antes de validar: el menor con ≤ 0,5 % de quemado real quitado en cada sitio con incendio dejado fuera (0,97). Hay además una variante prudente, de 0,99.
- **La protección.** A más de 500 m del fuego activo, en la escala de los filtros de la app, como `orilla_estricta`.
- **El modelo.** HistGradientBoosting en vez de LightGBM: ya está en el venv de R33. No hay U-Net: el por píxel no pasa la puerta por una causa que una U-Net no arregla sin etiquetas de quemado en la orilla (abajo).
- **La v2.** Sale del diagnóstico de R16 después de congelar la v1, así que **R16 no cuenta como fuera de muestra para la v2**.

## Resultados (medidos en el minipc, 15 oct, 14:13–14:40)

**En corto:**
- La **v1** (por píxel) **no pasa la puerta**: quita quemado real de la propia orilla y junto a las sombras de nube.
- La **v2 estricta** (`clasif_trozo_estricto`, por trozo, umbral 0,99) **pasa en todo lo medido**: 0 de 96 casos en madrid, 0 de 12 en nubladas y 0 de 76 en oficial. En R16, que fue su diseño, 0 de 48.
- Quita **2–6 veces más orilla que `orilla_estricta`** y también actúa con render supuesto. El margen es estrecho: la peor pérdida es del 0,74 % en madrid y del 0,84 % en nubladas.

**Validación dejando cada sitio fuera** (muestras de lo marcado, `resultados/validacion.json`). Con el umbral 0,97:
- orilla quitada, por sitio: del 8 % (Sever do Vouga) y el 11 % (Iznájar) al 87–89 % (Castelo de Bode, Norte-Centro);
- quemado real quitado: como mucho el 0,43 % (Sierra Oeste);
- con 0,99, Sierra Oeste quita el 34 % de la orilla y el 0,15 % del quemado real.

**La puerta en el arnés** (casos con incendio que pasan del 1 %; solo el modo «sola» sobre F1; «sumada» da lo mismo):

| Candidata | r16 | madrid | nubladas | oficial | sierra (diseño) |
|---|---|---|---|---|---|
| v1 `clasif_vaso` (0,97) | 12/48 (peor 8,60 %) | 13/96 (17,08 %) | 12/12 (7,92 %) | 8/76 (3,22 %) | 2/36 (2,27 %) |
| v1 `clasif_vaso_estricto` (0,99) | 6/48 (2,68 %) | 2/96 (3,70 %) | 4/12 (2,85 %) | 2/76 (1,12 %) | 2/36 (1,07 %) |
| v2 `clasif_trozo` (0,97) | 2/48 (1,90 %)\* | 2/96 (1,75 %) | 4/12 (2,70 %) | 0/76 (0,52 %) | 0/36 (0,86 %) |
| v2 `clasif_trozo_estricto` (0,99) | **0/48 (0,54 %)\*** | **0/96 (0,74 %)** | **0/12 (0,84 %)** | **0/76 (0,27 %)** | 0/36 (0,60 %) |

\* R16 es diseño para la v2. Oficial reutiliza escenas de Sierra Oeste (diseño) y de R16.

**El beneficio de `clasif_trozo_estricto`**, en hectáreas de orilla quitada (lo marcado a > 100 m de la referencia y a ≤ 60 m del agua de cualquier fuente):

| Batería | Sola | Sumada a `orilla_estricta` | `orilla_estricta` sola (referencia) | Con render supuesto |
|---|---|---|---|---|
| r16 | 269,5 | +264,0 | 11,2 | — |
| madrid | 188,3 | +115,6 | 100,8 | 24,8 |
| nubladas | 19,0 | +18,9 | 0,1 | — |
| oficial | 396,4 | +342,8 | 66,5 | — |
| sierra (diseño) | 201,1 | +79,6 | 156,2 | — |

- Casos sin incendio de madrid: quita 437 ha, 408 de ellas de orilla.
- La orilla medida solo con la SCL (sin GSW, que es la fuente de sus etiquetas): r16 259,6 ha; madrid 99,3 ha; oficial 288,4 ha.
- v1 en r22 (trampas sin incendio): quita 3.643 ha, 2.573 de ellas de orilla (`orilla_estricta`: 322 y 289). v2 `clasif_trozo_estricto` en r22: quita 2.572 ha, 2.095 de ellas de orilla (sumada: +2.265, 1.811 de orilla).

**El coste.** El modelo ocupa 587 KB (pickle de scikit-learn 1.9.1). La v2 cuesta lo mismo que la v1: la misma máscara más un `bincount`.

| Dónde | 3864 × 2564 | 9930 × 6141 |
|---|---|---|
| minipc (`arnes.py tiempo`, Sierra 24 jul, con otros procesos) | 3,8 s | 31,8 s (36,0 s la estricta); 5,7 GB |
| minipc, el reparto (`perfil.py`) | rasgos 3,0 s + modelo 4,1 s (376 mil px marcados) | rasgos 21,2 s + modelo 14,5 s (2,3 M px) |
| portátil (La Mierla 21 jul, con carga ~7 de 8 CPU) | 9,0 s (7,7 s la estricta) | 81 s; la estricta no se midió (la paré por memoria) |

- **Estimado para el portátil sin carga:** ~0,7 veces el minipc, como `orilla_estricta` en R32. Unos 3 s a 3864 × 2564 y 20–25 s a 9930 × 6141. Es un supuesto, no una medida.
- **Lo que lo bajaría, sin probar:**
  - los rasgos de vecindad en una rejilla reducida a la mitad o a un cuarto;
  - predecir solo lo marcado cerca del agua propia;
  - menos árboles (hoy 150);
  - el modelo a numpy puro, sin scikit-learn.

## Lo que falló y por qué

- **La v1 confunde la ladera quemada que llega al agua con el margen mojado.** En Aragón y Huelva 2026 (R16):
  - lo perdido está a 2–14 px del agua propia;
  - del 45 al 84 % está conectado a ella por lo quitado.

  Píxel a píxel no se separan, y el entrenamiento casi no tenía quemado en la orilla misma (3 incendios con 3–7 ha a ≤ 60 m). Decidir por trozo lo resuelve en lo medido.
- **Las nubes.** La v1 pierde quemado en las nubladas y en Vegas de Matute (con nubes). El agua propia del modelo no tiene la guarda de nubes de R31. La v2 estricta pasa, pero con el peor caso en el 0,84 %.
- **El formato de 60 m** no estaba en el entrenamiento (solo 10 y 20 m). Ahí salen los peores casos de todas las baterías.
- **En el portátil no hay scikit-learn** en ningún venv: se usó `uv run --with scikit-learn==1.9.1`. Pesar scikit-learn en el producto es un cambio de stack. La alternativa sin dependencia: exportar los árboles a numpy.
- **Sin probar:** la batería nueva («lagos») y el examen. Las dos versiones se congelaron antes (`CONGELADO.md`).
