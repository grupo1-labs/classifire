# R33 · modelos: modelos de visión preentrenados para el agua (y el vaso)

Prueba modelos preentrenados que delimitan el agua desde lo que da el escenario 1 (B02, B03, B04, B8A y B12 del
par de 8 bits). La tabla de candidatos, con licencias, bandas y fuentes: [candidatos.md](candidatos.md). Las cifras
de la prueba de humo en Sierra Oeste (diseño): [resultados/humo.md](resultados/humo.md).

## Qué hay

| Archivo | Qué es |
|---|---|
| `inferir.py` | `inferir(modelo, carpeta_caso)` y `inferir_bandas(modelo, bandas_tif)` → probabilidad y máscara del agua (y el vaso de SAM) en la rejilla del caso. Lee el par como la app (`wildfire.inputs.load`). Mapeo de bandas explícito (`MAPEO`, `SUSTITUTOS`) |
| `humo.py` | la prueba de humo: `correr` (métricas por caso), `tiempo` (a 9930×6141), `bandas` (par frente a bandas.tif y SCL), `ventanas` (coste de inferir solo junto a F1 y agua oscura), `tabla`, `figura` |
| `candidatas.py` | las candidatas para el arnés de R32 (`arnes.py medir <batería> candidatas.py …`), con zona = el agua del modelo: `ml4floods-rgbi`, `ml4floods-bgriswirs`, `omniwatermask-nano`, `sam2`, `sam2-vaso` (lado 1288) y `ml4floods-bgriswirs-ventanas` (20 m solo en las teselas donde F1 marca algo junto a agua oscura) |
| `onnx_ml4floods.py` | ml4floods sin torch: `exportar` a ONNX (minipc) y `medir` con onnxruntime (lo medido en el portátil) |
| `candidatos.md` | la búsqueda: 13 modelos, qué piden, licencia, pesos, framework y estado |
| `resultados/` | `humo-<modelo>.jsonl`, `humo.md`, `bandas.jsonl`, `ventanas.jsonl`, `arnes-<batería>[-ventanas].jsonl` y las figuras `burguillo-<día>-<lado>.png` (magenta F1, amarillo el borde de la referencia, cian el agua del modelo) |

## En corto (medido el 15 oct, 13:00–13:43)

- **Ningún modelo da el vaso.** Los de agua dan el agua del día. SAM 2 con semillas en el agua propia segmenta el
  embalse, y su máscara mayor añade algo de orilla el 16 jul. Con incendio el 8 ago, a 60 m se mete en el quemado:
  el 5,1 % del quemado de referencia que F1 acierta cae dentro.
- **Sin SWIR, los modelos confunden el quemado con agua.** ml4floods-rgbi pone dentro del agua el 16–17 % de El
  Barraco (16 jul). OWM nano pone el 65 %, y OWM base el 13,5 %. Quedan **ml4floods-bgriswirs** (con B11←B12) y **SAM 2**.
- **A 20 m** (lado 3864), la orilla que marca F1 cae dentro del agua del modelo así (0 m / 60 m de dilatación):
  - bgriswirs: 16 jul, 63–87 % / 92–97 %; 8 ago, 46–50 % / 65–72 %;
  - SAM 2: 16 jul, 70–79 % / 90–95 %; 8 ago, 37–45 % / 67–70 %.

  Del quemado de referencia que F1 acierta, cae dentro ≤ 0,3 % a 60 m. La excepción es bgriswirs el 16 jul en JPEG:
  4,1 % a 0 m y 6,2 % a 60 m.
- **A 60 m** (lado 1288), bgriswirs se queda en el 2–7 % / 17–21 % el 8 ago. SAM 2 no encuentra el Burguillo
  el 8 ago (0 %).
- **El coste no cabe.** bgriswirs con onnxruntime en el portátil, con 8 hilos:
  - a 3864×2564: 56,0 s a 20 m, 15,5 s a 40 m y 7,8 s a 60 m;
  - a 9930×6141: 96,8 s a 20 m, 46,2 s a 30 m y 13,7 s a 60 m, con hasta 9,8 GB de RAM.

  SAM 2 tarda 5–11 s por embalse en el minipc con carga (12 embalses: 60–138 s a 20 m). No se midió en el
  portátil.
- **Inferir solo donde F1 marca algo junto a agua oscura** (`humo.py ventanas`) ocupa 2–18 teselas de 256 px
  (1–10 % de la escena). Eso son 1,2–10,4 s estimados a 20 m en el portátil y cubre el 87–100 % de la orilla de F1.
- **B11←B12 cambia mucho la máscara** de bgriswirs. La IoU entre el `bandas.tif` con B11 sustituido y con el B11
  real es 0,395. Frente al agua de la SCL, la IoU es 0,56–0,60 con el par y con B11←B12, y 0,37 con el B11 real.
  B8A por B08 apenas cambia la de rgbi (IoU 0,81).
- **La puerta con el arnés de R32** (zona = el agua del modelo, en `ganchos_desde_zona`): **SAM 2 la pasa** en
  r16 (0 de 48, peor 0,02 %, 154 ha de orilla), en Madrid (0 de 96, peor 0,19 %, 106 ha; 27 ha con render
  supuesto, donde `orilla_estricta` no actúa) y en las nubladas. **bgriswirs la suspende**: a 60 m, en 7 de 48
  casos de r16 (Trancoso 2025, 1,3–3,2 %; Tenerife 2023, 2,8–6,0 %); a 20 m solo en ventanas, en 1 de 48
  (Tenerife png @20, 1,34 %), aunque quita más orilla (190 ha). Ver «Puerta» abajo.

## Puerta (arnés de R32; las referencias, en `r32-agua-externa/arnes/resultados/referencias.md`)

Casos con incendio que pasan del 1 % de pérdida y la peor pérdida. Orilla = ha de orilla quitada (lo marcado a
> 100 m de la referencia y a ≤ 60 m del agua de SCL, WorldCover o GSW). Modo «sola» sobre F1.
`orilla_estricta` sola, como referencia: r16 0 de 48 (0,01 %, 11,2 ha); nubladas 0 de 12 (0,19 %, 0,1 ha);
madrid 0 de 96 (0,82 %, 100,8 ha, 0,5 con render supuesto); sierra 0 de 36 (0,12 %, 156,2 ha).

| Batería | Candidata | > 1 % | Peor pérdida | Orilla (ha) | Sin incendio: quitada (ha) | s máx. por caso (minipc con carga) |
|---|---|---|---|---|---|---|
| r16 (fuera de muestra) | sam2 (lado 1288) | **0 de 48** | 0,02 % | 154,4 | 11,8 | 114 |
| r16 | sam2-vaso | **0 de 48** | 0,24 % | 159,4 | 34,7 | (comparte la inferencia) |
| r16 | ml4floods-bgriswirs (lado 1288) | **7 de 48** | 5,98 % (Tenerife, png @20) | 147,1 | 21,8 | 23 |
| r16 | ml4floods-bgriswirs-ventanas (20 m) | **1 de 48** | 1,34 % (Tenerife, png @20; @sin 0,65 %) | 190,3 | 96,9 | 32 |
| madrid (R25) | sam2 (1288) | **0 de 96** | 0,19 % (Puentes Viejas, 60 m) | 105,9 (27,4 con render supuesto) | 356,7 | 52 |
| madrid | sam2-vaso | **0 de 96** | 0,19 % | 138,7 (43,9 con render supuesto) | 356,7 | — |
| nubladas | sam2 | 0 de 12 | 0,11 % | 25,0 | — | 55 |
| nubladas | sam2-vaso | 0 de 12 | 0,45 % | 35,3 | — | — |
| nubladas | ml4floods-bgriswirs (1288) | 0 de 12 | 0,26 % | 20,6 | — | 28 |
| nubladas | ml4floods-bgriswirs-ventanas | 0 de 12 | 0,80 % | 31,6 | — | 112 |
| sierra (diseño) | ml4floods-bgriswirs (1288) | 1 de 36 | 1,00 % (24 jul png @20) | 114,3; sumada a estricta, +44,2 | — | 33 |
| sierra (diseño) | ml4floods-bgriswirs-ventanas | 1 de 36 | 1,72 % (24 jul png @20) | 156,7; sumada a estricta, +65,2 | — | 48 |

- En Trancoso, las ventanas no se abren: F1 no marca nada junto a agua oscura. El agua «oscura» del par actúa
  como filtro de seguridad; el modelo entero a 60 m llama agua a parte del quemado.
- **Corriendo al cerrar (13:43, minipc)**: SAM 2 y SAM 2-vaso en Sierra (`resultados/arnes-sierra-sam2.jsonl`,
  registro `data/external/r33-vision/logs/arnes-sierra-sam2.log`). bgriswirs no se midió en Madrid: ya
  suspende en r16. La batería nueva de embalses («lagos») no estaba congelada: sin medir.
- Ningún caso con render supuesto en estas baterías: lo que hace el modelo ahí está sin medir.
- Los resultados están en `resultados/arnes-<batería>[-ventanas].jsonl`. Para la tabla, `arnes.py resumen <jsonl>`.

## Dónde están los datos (todo en el MINIPC)

- venv con torch 2.14 CPU: `~/indra-challenge/data/external/r33-vision/venv` (además: omniwatermask 0.6.2,
  omnicloudmask 1.7.1, segmentation-models-pytorch, timm, transformers 5.19, rasterio, opencv headless, pytest, pyproj).
  **No** es el de backend; importa `wildfire` desde `backend/src` y el arnés de R32 funciona con él.
- pesos: `data/external/r33-vision/pesos/` — `ml4floods/WF2_unetv2_{rgbi,bgriswirs}/model.pt` y `model.onnx` (31 MB cada uno),
  `omniwatermask/*.pth` (base, 531 MB) y `*.safetensors` (nano, 74 MB), `sam2.1-hiera-tiny/` (HF, ~300 MB con el .pt).
- máscaras de la prueba de humo: `data/external/r33-vision/mascaras/sierra/<caso>__<modelo>__<lado>.npz`.
- registros: `data/external/r33-vision/logs/`.
- El portátil no tiene torch ni el venv. Sí tiene `data/external/r33-vision/pesos/ml4floods/WF2_unetv2_bgriswirs/model.onnx`
  (copiado del minipc, mismo tamaño) y los pesos que bajó la primera ejecución (669 MB). Allí se mide con
  `uv run --with onnxruntime` desde backend/, sin tocar el entorno de backend.

## Cómo se ejecuta (minipc)

```bash
export PATH=$HOME/.local/bin:$PATH
cd ~/indra-challenge/backend
V=../data/external/r33-vision/venv/bin/python
M=../research/prototipos/r33-vision-agua/modelos
$V $M/inferir.py ml4floods-bgriswirs ../data/external/r17-casos/2026-08-08_S2B/png-lineal --lado-max 1288 --salida /ruta/x.npz
nohup $V $M/humo.py correr ml4floods-bgriswirs --lados 3864 1932 1288 --hilos 4 > ../data/external/r33-vision/logs/x.log 2>&1 &
$V $M/humo.py tiempo ml4floods-bgriswirs --lados 4965 3310 1655 --hilos 8
$V $M/humo.py tabla
# la puerta con el arnés de R32 (otra batería: r16, madrid, nubladas, lagos, oficial):
nohup $V ../research/prototipos/r32-agua-externa/arnes/arnes.py medir sierra $M/candidatas.py $M/resultados/arnes-sierra.jsonl --procesos 2 --solo ml4floods-bgriswirs > log 2>&1 &
```

`lado_max` fija el tamaño de inferencia sin saber la escala: se reduce por área con un factor entero hasta que el
lado mayor sea ≤ lado_max, y la probabilidad se sube bilineal. En los casos de 3864 px a 20 m: 3864 → 20 m,
1932 → 40 m, 1288 → 60 m. En el oficial de 9930 px a 10 m: 4965 → 20 m, 3310 → 30 m, 1655 → 60 m.

## Decidido (dime si lo cambio)

- **El tiempo no es puerta desde las 13:15**: se mide en el portátil a 3864×2564 y a
  9930×6141, y se optimiza después. Siguen siendo puerta: sin conexión y ≤ 1 GB.
- **Las ventanas** (`inferir_ventanas`): teselas de 256 px con algún píxel de F1 a ≤ 3 px de agua oscura
  (NDWI(B03, B8A) > 0 y B12 < 0,05), con 32 px de borde. F1 sale de `comun.cadena` sin ganchos.

- **Solo el modelo de OmniWaterMask**, sin su fusión con OSM/Overture: esa fusión pide la caja de la imagen e
  internet, que el escenario 1 no tiene.
- **B08 ← B8A y B11 ← B12** para los modelos que los piden; el efecto se mide con `humo.py bandas`.
- **Las semillas de SAM** salen de una regla de agua oscura del propio par (NDWI(B03, B8A) > 0,2 y B12 < 0,05,
  erosionada 1 px), las 12 masas mayores; 3 puntos interiores por masa; recorte del doble de la masa.
  «Agua» = la máscara de mayor puntuación; «vaso» = la mayor de las tres que cubre ≥ 80 % de la semilla sin pasar
  de 4 veces el agua (sin ese tope, la mayor es el recorte entero).
- **Casos de la prueba de humo**: los del arnés (png-lineal y cb-por-defecto-jpg; el arnés no tiene la caché de
  cb-por-defecto en PNG), el 16 jul y el 8 ago, a 20 m y sin escala. «Junto al Burguillo» = a ≤ 200 m del polígono
  del MITECO, como `r32-agua-externa/fuentes-calculadas/diagnostico.py`.
- **Hilos**: 4 por proceso en las corridas (el minipc lo comparten varios agentes), 8 en las de tiempo (como el
  portátil). Los segundos de `humo-*.jsonl` están medidos con carga; los de `tiempos-*.jsonl`, con menos.
- Los modelos con TensorFlow (WatNet, DeepWaterMap, Dynamic World) no se instalan: piden B11 (o B05–B07) como
  bgriswirs, y no tienen licencia declarada (WatNet, DeepWaterMap).
