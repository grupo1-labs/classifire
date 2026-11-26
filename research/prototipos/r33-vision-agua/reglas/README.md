# R33 · reglas: el agua de SAM 2 convertida en reglas candidatas

Convierte el único modelo que pasó la puerta en la etapa de modelos (SAM 2.1 hiera-tiny sembrado con el agua oscura
del propio par, ver [../modelos/README.md](../modelos/README.md)) en reglas para el arnés de R32, las mide en las
baterías que ya existen y congela como mucho 3 en [CONGELADAS.md](CONGELADAS.md) antes de la batería «lagos» y del
examen. ml4floods-bgriswirs no entra: suspende la puerta en r16 (7 de 48 casos a 60 m; 1 de 48 en ventanas), medido
en la etapa de modelos.

**En corto (14:15):** `sam2-agua-oscura` (el agua de SAM 2 ∩ B12 < 0,05, con los tres pasos de `orilla_estricta`)
pasa la puerta en r16, Madrid, nubladas, oficial y Sierra Oeste, con 0 fallos y una pérdida máxima del 0,37 %. Quita
más orilla que `orilla_estricta` en todas menos en Sierra (r16: 241 ha frente a 11), y 46 ha con render supuesto en
Madrid (`orilla_estricta`, 0,5 ha). Añade 32 s a 9930×6141 en el minipc. Lo medido, en
[resultados/resumen.md](resultados/resumen.md).

**«lagos» (15:15), en [lagos.md](lagos.md).** Las 3 reglas congeladas de SAM 2 y las 4 del clasificador pasan la
puerta en «lagos»: 0 de 60 casos con incendio por encima del 1 %, en los dos modos. Contando todas las baterías fuera
de muestra, pasan `sam2-agua-oscura`, `…-quitar60` y `sam2-agua` (0 de 292) y `clasif_trozo_estricto` (0 de 244).
Ninguna quita el vaso al descubierto en sequía (≤ 5 % de 13.495 ha).

## Qué hay

| Archivo | Qué es |
|---|---|
| `lagos.md` | lo medido en «lagos» con las 7 congeladas de R33 (SAM 2 y clasificador), con las huellas comprobadas |
| `lagos.py` | stdlib: los JSONL de «lagos» → `resultados/lagos-tablas.md`; `--global`, la puerta en todas las baterías; `--prueba` |
| `mascaras.py` | `guardar`: lo que quita cada congelada en «lagos» → `data/external/r33-vision/mascaras/lagos/` (minipc); `vaso`: la orilla partida en agua de hoy y vaso; `diagnostico <caso> <escala>`: dónde pierde quemado |
| `resultados/lagos-*.jsonl` | la salida del arnés en «lagos» (`-sam2`, `-clasif-v1`, `-clasif-v2`) y el coste de SAM 2 (`-inferencias`); `lagos-tablas.md` y `lagos-vaso.md`, sus tablas |
| `candidatas.py` | las 7 candidatas para `arnes.py medir` (una sola inferencia de SAM 2 por caso, guardada en disco) |
| `inferencias.py` | el coste de cada inferencia guardada (segundos, masas sembradas, forma) |
| `precalcular.py` | las máscaras de una batería en orden inverso, a la vez que el arnés (no se llegó a usar) |
| `tiempo_caso.py` | los segundos de las candidatas en un caso a su tamaño real, inferencia incluida (sin escribir en la caché de R32) |
| `oscura.sh` | las dos «oscura» en todas las baterías en un proceso (se paró tras nubladas; ver «Decidido») |
| `resultados/<batería>[-oscura].jsonl` | la salida del arnés (`r22.jsonl`, parcial: seguía corriendo al cerrar); `resultados/tablas.md`, su `arnes.py resumen` |
| `resultados/inferencias.jsonl`, `resultados/tiempo-*.txt` | el coste del modelo |
| `resultados/resumen.md` | lo medido y la elección |
| `CONGELADAS.md` | las elegidas, con hora, pesos (sha256), parámetros y el sha256 de `candidatas.py` |

## Las candidatas

Todas con `georreferenciada = False` (solo la imagen). A = el agua de SAM 2 (la máscara de mayor puntuación), V = el
vaso (la mayor de las tres que cubre ≥ 80 % de la semilla sin pasar de 4 veces el agua). Inferencia a lado ≤ 1288 px.

| Nombre | Regla |
|---|---|
| `sam2-agua` | los tres pasos de `orilla_estricta` con A como agua (`arnes.ganchos_desde_zona`) |
| `sam2-vaso` | lo mismo con V |
| `sam2-agua-dil60` | lo mismo con A dilatada 60 m (en la escala de los filtros de la app) |
| `sam2-agua-quitar60` | quita todo lo marcado en A más 60 m, a más de 500 m del fuego activo (`arnes.ganchos_quitar_en_zona`) |
| `sam2-agua+propia` | los tres pasos con A ∪ el agua propia de `orilla_estricta`; con render supuesto, solo A |
| `sam2-agua-oscura` | los tres pasos con A ∩ B12 < 0,05 (añadida a las 14:08: el 26 jul SAM 2 mete ~10.000 ha de quemado oscuro en A) |
| `sam2-agua-oscura-quitar60` | «quitar dentro más 60 m» con A ∩ B12 < 0,05 |

## Cómo se ejecuta (MINIPC)

```bash
export PATH=$HOME/.local/bin:$PATH
cd ~/indra-challenge/backend
V=../data/external/r33-vision/venv/bin/python
R=../research/prototipos/r33-vision-agua/reglas
nohup $V ../research/prototipos/r32-agua-externa/arnes/arnes.py medir r16 $R/candidatas.py $R/resultados/r16.jsonl --procesos 1 \
    > ../data/external/r33-vision/logs/reglas-r16.log 2>&1 &
$V ../research/prototipos/r32-agua-externa/arnes/arnes.py resumen $R/resultados/*.jsonl > $R/resultados/tablas.md
R33_SIN_CACHE=1 R33_HILOS=4 $V ../research/prototipos/r32-agua-externa/arnes/arnes.py tiempo $R/candidatas.py --solo sam2-agua --lado 3864x2564
python3 $R/inferencias.py > $R/resultados/inferencias.jsonl
```

`--procesos 1` por batería: con 2, los dos procesos cogen las dos escalas de la misma carpeta y uno espera al
cerrojo de la máscara.

## Dónde están los datos

- **Minipc**: el venv (`data/external/r33-vision/venv`, torch 2.14.1+cpu, transformers 5.19.0), los pesos
  (`data/external/r33-vision/pesos/sam2.1-hiera-tiny/`), las máscaras (`data/external/r33-vision/mascaras/reglas/<clave>.npz`,
  agua y vaso en bits, con su coste en `info`) y los registros (`data/external/r33-vision/logs/reglas-*.log`).
- **Portátil**: solo el código y los resultados pequeños de esta carpeta. No tiene torch.

## Decidido (dime si lo cambio)

- **Solo SAM 2.** bgriswirs ya suspende la puerta en r16; rgbi y OmniWaterMask confunden el quemado con agua
  (etapa de modelos). No se vuelven a medir.
- **Lado 1288**, el que pasó la puerta en r16, Madrid y las nubladas. A 20 m (lado 3864) SAM 2 encuentra el Burguillo
  del 8 ago, pero no está medido en la puerta: queda para después.
- **La máscara se guarda por carpeta, forma y archivos del par**, no por escala: la entrada del modelo (las bandas y
  la True Color) no depende de la escala. Las bandas salen de `caso.scene`, como en la app; la True Color, del archivo.
- **Dilatar y «quitar» con 60 m**, el mismo radio que la franja de `orilla_estricta`, en la escala de los filtros de
  la app (sin escala, 60 m/px: 1 px).
- **`sam2-agua+propia` con render supuesto usa solo A**: el agua propia es la de `orilla_estricta`, que no actúa con
  render supuesto.
- **Hilos**: 3 por proceso en las baterías (el minipc lo comparten varios agentes) y 4 en `tiempo`.
- **Lo que ya midió la etapa de modelos** (sam2 y sam2-vaso en r16, Madrid y nubladas) se repite aquí con las
  máscaras en disco. Coincide al decimal (r16: 0,02 %, 154,4 ha; Sierra: los mismos 26 jul).
- **Las dos «oscura» se añadieron a las 14:08**, después de ver el 26 jul de Sierra Oeste, que es de diseño. El
  umbral de B12 es el de las semillas (0,05): no se ajustó.
- **La batería «oficial» lleva escenas de Sierra Oeste** y su fallo cuenta: `sam2-vaso` queda fuera por Sierra Oeste
  26 jul oficial-10m (2,15 %). Es más estricto que el criterio, que deja Sierra solo para el beneficio.
- **Se congelan tres, con `sam2-agua` como control** (ver CONGELADAS.md): comparte la máscara con las otras dos, así
  que no cuesta medirla, y dice en «lagos» si el filtro de B12 hace falta.
- `oscura.sh` se paró tras nubladas para medir las demás baterías en paralelo (`resultados/<batería>-oscura.jsonl`,
  con el mismo `--solo`). `precalcular.py` no hizo falta.
