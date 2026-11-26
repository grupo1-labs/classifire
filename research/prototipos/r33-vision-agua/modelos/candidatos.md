# R33: modelos de visión para el agua y el vaso, candidatos

Lo que da el escenario 1: B02, B03, B04, B8A y B12 (True Color B04-B03-B02 y SWIR B12-B8A-B04, 8 bits, sin
coordenadas). No hay B08, B11, B05–B07 ni B01/B09/B10. «Probado» = instalado en el venv del minipc y ejecutado en
Sierra Oeste con `inferir.py` (cifras en [resultados/humo.md](resultados/humo.md)). Las latencias «medidas» son del
minipc (16 hilos, compartido con otros agentes) o del portátil (onnxruntime); el resto, estimadas por el tamaño del modelo.

| Modelo | Bandas que pide → las nuestras | Licencia | Pesos | Framework | Sin conexión | CPU (3864×2564) | ¿Vaso u orilla? | Estado |
|---|---|---|---|---|---|---|---|---|
| **ml4floods WF2_unetv2_rgbi** (WorldFloods v2, U-Net multisalida) | B02, B03, B04, B08 → **B08←B8A** | CC BY-NC 4.0 (pesos); LGPL-3.0 (código) | 31 MB | PyTorch (U-Net de 7,8 M parámetros, 40 líneas: no hace falta el paquete) | sí | minipc (torch, 4 hilos, con carga): 190–215 s a 20 m, 5–10 s a 60 m | no: agua/tierra y nube/claro | **probado; descartado**: pone en el agua el 16–17 % de El Barraco quemado (16 jul) |
| **ml4floods WF2_unetv2_bgriswirs** | B02, B03, B04, B08, B11, B12 → **B08←B8A, B11←B12** (supuesto) | igual | 31 MB | igual | sí | **portátil, onnxruntime, 8 hilos**: 56,0 s a 20 m, 15,5 s a 40 m, 7,8 s a 60 m (3864×2564); 96,8 / 46,2 / 13,7 s a 20 / 30 / 60 m en 9930×6141 | no | **probado; el mejor de los rápidos**: 0,0–0,3 % del quemado dentro (salvo 16 jul JPEG, 4,1 %) |
| ml4floods WF2_unetv2_all | las 13 bandas L1C | igual | 31 MB | igual | sí | — | no | descartado: faltan 8 bandas |
| **OmniWaterMask** (base, OWM 0.6) | R, G, B, NIR → B04, B03, B02, **B08←B8A**; normaliza cada parche (media y desviación), así que no pide reflectancia absoluta | MIT | 531 MB | PyTorch (fastai + timm, ConvNeXt V2 base U-Net) | el modelo sí; su fusión con OSM/Overture, no (pide coordenadas e internet): se usa **solo el modelo** | minipc: 233 s a 60 m (4 hilos, con carga) | no | **probado; descartado**: lento y cubre el 7 % de la orilla a 0 m |
| **OmniWaterMask nano** (modelo v2 «7ds», el de la rama principal) | igual | MIT | 74 MB | PyTorch (smp + timm, ConvNeXt V2 nano) | igual | minipc: 14–19 s a 60 m | no | **probado; descartado**: pone en el agua el 65 % de El Barraco quemado (16 jul) |
| **SAM 2.1 hiera-tiny** con semillas en el agua propia | RGB de 8 bits (la True Color tal cual) + puntos | Apache-2.0 | 156 MB (31 M parámetros) | PyTorch (transformers 5) | sí | minipc: ~5 s por embalse con carga (12 embalses: 60–138 s a 20 m, 28–88 s a 60 m) | **en parte**: la máscara mayor añade orilla el 16 jul (91 % frente a 79 % a 0 m), pero a 60 m el 8 ago se mete en el quemado (5,1 %) | **probado**: seguro con la máscara de agua (0,0 % del quemado a 0 m) |
| WatNet (Luo et al. 2021) | B02, B03, B04, B08, B11, B12 → B08←B8A, **B11←B12** | **sin licencia declarada** en GitHub | 14 MB (`watnet.h5`) | TensorFlow 2.5 (Keras) | sí | ~ como ml4floods (DeepLabv3+ con MobileNetV2) | no | no probado: pide TF y B11, mismo hueco que bgriswirs; sin licencia |
| DeepWaterMap v2 (Isikdogan et al. 2020) | 6 bandas Landsat (B, G, R, NIR, SWIR1, SWIR2) → B08←B8A, **B11←B12** | **sin licencia declarada** | checkpoint en Box (`checkpoints.zip`) | TensorFlow 1.12 | sí | ~1–3× ml4floods | no | no probado: TF 1.x y B11 |
| Prithvi-EO-2.0-300M-TL-Sen1Floods11 | B02, B03, B04, B8A, **B11**, B12 (HLS) | Apache-2.0 | 1,28 GB | PyTorch + terratorch (ViT-L, 300 M) | sí | minutos (ViT-L en teselas de 512) | no | no probado: falta B11, peso > 1 GB con lo demás y fuera de presupuesto |
| Dynamic World (Brown et al. 2022) | 9 bandas L1C: B02–B08, B11, B12 | Apache-2.0 (código y SavedModel) | ~ decenas de MB | TensorFlow SavedModel | sí | ~ como ml4floods | clase «agua» de 9 clases de uso del suelo; no el vaso | descartado: faltan B05, B06, B07, B11 (4 de 9) |
| TerraMind 1.0 (IBM/ESA) | S2L2A 12 bandas (+S1, DEM…); TiM genera LULC | Apache-2.0 | tiny 212 MB, base 1,52 GB | PyTorch + terratorch | sí | lento (ViT) | LULC con agua; no el vaso | descartado: faltan 7 de 12 bandas |
| Satlas (SatlasPretrain, Allen AI) | backbone Sentinel-2 RGB (Swin-v2-B); el modelo multitarea con cabeza de cobertura pide más bandas | Apache-2.0 | ~350–500 MB por backbone | PyTorch (satlaspretrain_models) | sí | lento (Swin-B) | el backbone solo da rasgos: hace falta entrenar una cabeza | no probado: sin cabeza de agua lista para RGB |
| Clay v1.5 | cualquier banda (embebe la longitud de onda): acepta las nuestras | Apache-2.0 | 5,16 GB | PyTorch | sí | lento (ViT-L) | da rasgos; hace falta entrenar una cabeza | descartado: > 1 GB y sin cabeza de agua |

## Notas

- **El vaso no lo da ningún modelo preentrenado.** Los de agua (ml4floods, OWM, WatNet, DeepWaterMap, Prithvi
  Sen1Floods11) segmentan el agua del día. El vaso (el lecho que queda al descubierto) solo puede salir de SAM (una
  máscara mayor que agrupa el embalse con su orilla) o de dilatar el agua del modelo, que es lo que mide `humo.py`
  (0, 20, 40 y 60 m).
- **B11 no lo tenemos.** Para los modelos que lo piden se pone B12 (los dos son SWIR y el agua es oscura en
  ambos). Es un supuesto: `inferir_bandas(..., sustituir=False)` corre el mismo modelo con el B11 real del
  `bandas.tif` para medir cuánto cambia.
- **L1C frente a L2A.** ml4floods se entrenó con reflectancia TOA (L1C) y su normalización es la de WorldFloods.
  Nuestras bandas salen de des-renderizar una L2A (BOA). La diferencia es sobre todo el azul; es otro supuesto.
- **OmniWaterMask completo** fusiona el modelo con el NDWI y con vectores de OSM/Overture (agua, edificios,
  carreteras) que baja de internet para la caja de la imagen: en el escenario 1 no hay caja. Aquí se usa solo su
  red, con su normalización por parche.

## Fuentes

- ml4floods: https://huggingface.co/isp-uv-es/ml4floods (pesos, licencia y configuración leídos el 15 oct);
  arquitectura y normalización de https://github.com/spaceml-org/ml4floods (`models/architectures/unets.py`,
  `data/worldfloods/configs.py`); Portalés-Julià et al. 2023, Sci. Rep. 13:20316, doi:10.1038/s41598-023-47595-7.
- OmniWaterMask: https://github.com/DPIRD-DMA/OmniWaterMask (MIT; README: «Only requires Red, Green, Blue and NIR
  bands», 0,2–50 m), pesos en https://huggingface.co/NickWright/OmniWaterMask.
- SAM 2: https://github.com/facebookresearch/sam2 (Apache-2.0), https://huggingface.co/facebook/sam2.1-hiera-tiny.
- WatNet: https://github.com/xinluo2018/WatNet (README: bandas 2, 3, 4, 8, 11 y 12; TF 2.5; `watnet.h5` 14 MB; la API
  de GitHub no da licencia). Luo et al. 2021, Int. J. Appl. Earth Obs. Geoinf. 103:102472.
- DeepWaterMap: https://github.com/isikdogan/deepwatermap (TF 1.12, 6 bandas Landsat, checkpoint en Box; sin licencia
  en la API). Isikdogan et al. 2020, IEEE GRSL 17(10).
- Prithvi: https://huggingface.co/ibm-nasa-geospatial/Prithvi-EO-2.0-300M-TL-Sen1Floods11 (1277 MB, Apache-2.0).
- Dynamic World: https://github.com/google/dynamicworld (Apache-2.0, SavedModels); Brown et al. 2022, Sci. Data 9:251.
- TerraMind: https://huggingface.co/ibm-esa-geospatial/TerraMind-1.0-base (1519 MB), `-tiny` (212 MB), Apache-2.0.
- Satlas: https://github.com/allenai/satlaspretrain_models, https://huggingface.co/allenai/satlas-pretrain (Apache-2.0).
- Clay: https://huggingface.co/made-with-clay/Clay (`v1.5/clay-v1.5.ckpt`, 5159 MB, Apache-2.0).
