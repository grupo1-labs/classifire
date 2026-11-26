# R33 · coste de SAM 2.1 tiny en el portátil (la máquina de la demo)

Medido el 15 oct, 13:55–15:10, en el portátil (Intel i7-1165G7: **4 núcleos físicos**, 8 hilos; 31 GB de RAM).
Solo coste y RAM; la calidad la mide el examen final. Cifras en [tiempos.json](tiempos.json) (medianas de 3) y
cada medida, con su `uptime`, en tiempos.jsonl.

**Código medido** (importado, sin editar; `huellas` en cada fila):
- `modelos/inferir.py` sha256 `63e1cf031534bf3e3aa6d0eb36574b410f0dbe13d096b30ef9e234f5dfc178b9`
- `modelos/candidatas.py` sha256 `a1ab9f2785f8e6d4e3ac1c7e5a2dbfe34f27401717411185c04afcc6cdfdb954`
- pesos `facebook/sam2.1-hiera-tiny`, revisión `de431c4043854a71d8101e17995dfe596bf101a5` (la misma del minipc);
  `model.safetensors` sha256 `48c14467…c2a7`, igual que el del minipc.

## En corto

| Caso (lado) | factor | Masas que siembra «sam2» | «sam2», 4 hilos | «sam2», 8 hilos | Ventanas, 4 hilos | RAM pico del proceso |
|---|---|---|---|---|---|---|
| Niebla (2500×1546) | 2 | 1 | 4,7 s (carga 11–13) | 6,7 s (carga 12–13) | 0,16 s (0 masas en ventana) | 1,3 GB |
| Sierra 16 jul, cb-por-defecto-jpg (3864×2564) | 3 | 5 | **10,6 s** | 21,3 s (carga 6–8) | **3,5 s** (2 de 5 masas) | 1,5 GB |
| Ávila-Madrid oficial (9930×6141) | 8 | 6 | **9,9 s** | 12,6 s | **7,8 s** (3 de 6; 3,2 s son la selección) | 3,3 GB (sam2) / 4,5 GB (ventanas, con F1) |

- **El coste es lineal en las masas de agua**: cada masa es una pasada del codificador de imagen a 1024×1024,
  **1,42 s con 4 hilos** (perfil, [perfil.json](perfil.json)): el 97 % de la llamada. El procesador (0,01 s), el
  decodificador (0,04 s) y el post-proceso (0 s) no cuentan. Con 12 masas (el tope `k_max`), unos 17–20 s.
- **4 hilos va mejor que 8**: el portátil tiene 4 núcleos físicos. Con 8, Sierra pasa de 10,6 s a 21,3 s y
  Madrid de 9,9 s a 12,6 s (parte es la carga de otros agentes; ver «Cómo se midió»).
- **Las ventanas** (SAM solo en las masas, de las que siembra «sam2», cuyo recorte toca una tesela de 256 px
  donde F1 marca algo a ≤ 3 px de agua oscura) quitan 3 de 5 masas en Sierra y 3 de 6 en Madrid. En Madrid,
  `I.teselas_junto` a resolución completa (distancia euclídea sobre 9930×6141) cuesta 3,2 s por sí sola.
- **Carga del modelo**: 3,9–4,4 s en un proceso nuevo (3,7–4,0 s son `import torch` + `transformers`;
  `from_pretrained`, 0,26–0,35 s). En el mismo proceso, otra carga cuesta 0,1 s. En frío y en caliente no se
  distinguen (NVMe; ver abajo). Dentro de las medidas, con carga de otros agentes, llegó a 8,6 s.
- **Sin red funciona**: una inferencia en Niebla con `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1` y todos los
  proxies a `http://127.0.0.1:9` (puerto cerrado) termina bien (`sin_red.ok = true` en tiempos.json).
- **Lo que hay que llevar sin conexión**: el venv, 1,4 GB (de ello, 909 MB son paquetes que el venv de backend no
  tiene: torch 738 MB, torchvision, transformers 61 MB, sympy 43 MB, tokenizers, huggingface_hub…), y los pesos,
  149 MB (`model.safetensors` 156 MB más 4 json; no hace falta el `.pt`). Total ≈ 1,55 GB.

## Cuánto añade al análisis

Lo que suma SAM 2 a un análisis, con el modelo ya cargado (el servidor lo carga una vez, ~4 s al arrancar) y 4 hilos:

| Caso | «sam2» | ventanas |
|---|---|---|
| Niebla | 4,7 s medido con carga 11; ≈ 1,5 s supuesto con poca carga (1 masa × 1,42 s del perfil) | 0,16 s |
| Sierra (3864×2564) | 10,6 s | 3,5 s |
| Madrid oficial (9930×6141) | 9,9 s | 7,8 s |

No incluye leer el par (1–4 s), que la app ya hace. Las ventanas necesitan F1, que la app ya calcula (0,9 s en
Sierra y 6,3 s en Madrid, medido aparte en `f1_app_s`). La RAM pico es la del proceso entero (par + modelo +
SAM); el modelo cargado suma ~0,25–0,3 GB sobre el par (`rss_tras_par_gb` → `rss_tras_modelo_gb`), y SAM, hasta
~1,6 GB más en Madrid (supuesto: sobre todo subir las máscaras a 9930×6141 en float32; no se perfiló la RAM).

## Cómo se midió

- `medir.py todo`: carga (3 en frío y 3 en caliente, cada una en un proceso nuevo), y para cada caso × estrategia
  × hilos (4 y 8) un proceso con 3 repeticiones (el modelo cargado antes; se apunta la carga aparte). Después
  `medir.py resumen` → tiempos.json. `perfil.py 4`: una llamada partida en sus pasos, 3 veces.
- «sam2» = `I._correr("sam2", …, lado_max=C.LADO (1288), hilos)` sobre el par leído con `I.bandas_de_caso`: lo mismo
  que `I.inferir`, sin volver a leer el par en cada repetición. «ventanas» = `I.teselas_junto` (la regla de
  `humo.py ventanas`) sobre F1 de los detectores de la app, y `I._sam2` con las semillas de esas masas. Esa
  variante es de este script: `inferir.py` solo trae ventanas para ml4floods.
- Los pares oficiales traen los nombres de Copernicus Browser: `medir.py` sustituye `I._par` para encontrarlos
  (la lectura sigue siendo `wildfire.inputs.load`). Ávila-Madrid entra como 9930×6141 y Niebla como 2500×1546.
- **Candado**: cada grupo de medidas corre bajo `flock -x data/external/apoyo/locks/pesado.lock`, el que usan los
  demás agentes del portátil. Aun así, otros procesos corrían sin él: la carga media (1 min) fue de 2 a 13. Las
  medidas con carga > 5 están marcadas arriba; las de Niebla con «sam2» son las más infladas (1 masa en 4,7 s
  frente a 1,42 s por masa del perfil, con carga 2,2).
- **En frío**: `posix_fadvise(DONTNEED)` sobre el venv y los pesos antes de cada carga «en frío». No cambia nada
  (3,9 s frente a 4,4 s): o el NVMe lee rápido, o páginas mapeadas por otros procesos no salen de la caché. No se
  vació la caché del sistema (pide root): **la carga tras reiniciar el portátil está sin medir**.

## El entorno (para el verificador de R33)

```bash
cd ~/indra-challenge/backend
E=../data/external/r33-vision
export HF_HOME=$PWD/$E/cache/hf TORCH_HOME=$PWD/$E/cache/torch TMPDIR=$PWD/$E/cache/tmp UV_CACHE_DIR=$PWD/$E/cache/uv
V=$E/venv-portatil/bin/python   # Python 3.12; NO es el de backend
$V ../research/prototipos/r33-vision-agua/coste-portatil/medir.py una sierra 4 sam2 --reps 1
```

- Instalado con uv, mismas versiones que el venv del minipc: `torch==2.14.1+cpu torchvision==0.29.1+cpu`
  (índice `https://download.pytorch.org/whl/cpu`), `transformers==5.19.0 huggingface-hub==2.2.0
  safetensors==0.8.0 tokenizers==0.23.3 numpy==2.5.2 scipy==1.18.1 pillow==12.3.0
  opencv-python-headless==5.0.0.93 scikit-image==0.26.0 shapely==2.2.0 pydantic==2.14.1 rasterio==1.5.2`.
  No lleva pyproj, omniwatermask, onnxruntime ni pytest: el arnés de R32 (`arnes.py`) y `comun.py` de R17 piden
  pyproj y no corren con él tal cual.
- `inferir.py` lee los pesos de `data/external/r33-vision/pesos/` (el sitio del minipc). En el portátil están en
  `pesos-portatil/sam2.1-hiera-tiny/`: `medir.py` pone `I.PESOS = …/pesos-portatil`. Quien use `candidatas.py`
  directamente tiene que hacer lo mismo (o enlazar `pesos/sam2.1-hiera-tiny` → `pesos-portatil/sam2.1-hiera-tiny`).
- transformers avisa «You are using a model of type `sam2_video` to instantiate a model of type `sam2`»: el
  `config.json` del repo es el del modelo de vídeo; los 309 pesos cargan.
- `data/external/r33-vision/cache/` (1,4 GB: las cachés de uv y pip de la instalación) se puede borrar; no hace
  falta para ejecutar.

## Lo que se podría ganar (sin medir)

- El codificador es el coste. Una sola pasada sobre la imagen reducida entera (1288 px → 1024) con todos los
  puntos daría ~1,5 s en vez de 1,4 s × masas, pero ve cada embalse más pequeño: cambia la calidad.
- `teselas_junto` en la rejilla reducida en lugar de a resolución completa quitaría casi todos los 3,2 s de Madrid.
- Agrupar los recortes en un lote del codificador no ahorra cómputo en CPU; poner 4 hilos, sí.
