# R33 · verificación adversaria (15 oct, 15:15–16:00)

Intenta refutar lo que dice R33 (modelos de visión): las cifras, la puerta, el coste en el portátil y las licencias.
Código propio; no usa `arnes.py` de R32 ni toca nada congelado. Las cifras de abajo son **medidas**; lo supuesto se
dice.

## En corto

- **Las cifras se reproducen exactas.** 8 casos de SAM 2 (`sam2-agua-oscura` y el control `sam2-agua`; los peores
  de cada batería, uno con render supuesto, JPEG a 10 m, 60 m y sin escala) y 6 del clasificador
  (`clasif_trozo_estricto`, sus peores). Con código propio salen iguales a 3 decimales. Identidad: la cadena sin
  ganchos da la máscara de la app (0 px), y una zona vacía, 0 cambios. SAM 2 inferido otra vez, con 4 hilos en vez de
  3, da la máscara congelada bit a bit (0 px de diferencia). El clasificador da lo mismo con 1 y con 8 hilos.
- **Se rompe con recortes pequeños.** Hice 94 pares perturbados en 9 casos (caso × escala): humo, ceniza, ceniza
  negra (B12 < 0,05) a 300 m y a 1 km del agua, sombras, otra ganancia del render y recortes de 150 a 1500 px, a 10 y
  a 20 m. Tabla en `resultados/romper.md`.
  - A tamaño completo, `sam2-agua-oscura` aguanta todo: el peor es 0,384 %.
  - Con un recorte centrado en el quemado junto al agua y con escala, falla. En Aragón oficial-10m a 10 m, el
    recorte de 600 px (6 km) pierde el 1,705 % (29,7 ha) y el de 300 px, el 7,8 % (22,4 ha); con 1000 px, 0,853 %, y
    con 1500 px, 0,451 %. En Touvedo a 20 m, el de 300 px pierde el 3,46 % (2,3 ha).
  - Lo perdido en hectáreas casi no cambia con el recorte; lo que cambia es el quemado del recorte, que es el
    denominador. En la escena entera, Aragón pasa (0,37 %) porque el incendio es grande. Allí la regla quita 34,7 ha
    de quemado de referencia junto a agua que la SCL no ve (NDWI mediano 0,31) y 0 ha de orilla.
  - Sin escala, los mismos recortes pasan (0,14 % y 0,54 %): la franja de 60 m se queda en 1 px.
  - El clasificador también falla en Aragón con 300 px (1,589 %). `orilla_estricta`, la regla que se iba a integrar en F1, falla con la
    sombra sintética (1,138 % en Odelouca oficial-10m) y en Touvedo con 300 px (1,215 %).
- **Matices.**
  - El clasificador se entrenó con Sierra Oeste. Las «nubladas» (Sierra Oeste, 20 y 23 ago), las filas de Sierra
    de «oficial» y Valmojado y Zarzalejo de Madrid caen en su zona de entrenamiento. Su peor caso, 0,84 %, es justo
    una nublada.
  - En La Mierla, SAM 2 sí tiene semillas y zona (408,6 ha). Quita 0 ha porque F1 no marca nada a ≤ 10 px de ella.
  - Lo que se quita no siempre es orilla. En Aragón oficial-10m, el 70 % de lo quitado (34,7 de 49,7 ha) es
    quemado de referencia y 0 ha son orilla.
- **Coste en el portátil**, medido sin red (en un espacio de red vacío):
  - cargar el modelo en un proceso nuevo, 3,3–3,5 s;
  - SAM 2, ~1,6 s por masa de agua: 8,2–8,7 s con 5 masas (3864×2564), 9,5–10,5 s con 6 (9930×6141) y 12,8–13,5 s
    con 8;
  - los pasos de la regla, 0,6 s a 3864×2564 y 4,4 s a 9930×6141;
  - la RAM pico del proceso, 1,8–1,9 GB y 6,1 GB.
- **Lo que hay que llevar**: 156 MB de pesos más 841 MB de paquetes que el backend no tiene (torch, 714 MB). En total,
  ≈ 1,0 GB.
- **Licencias**: SAM 2.1 tiny, Apache-2.0; transformers, Apache-2.0; torch y scikit-learn, BSD-3. ml4floods: los
  pesos son CC BY-NC 4.0 y el código, LGPL-3.0. OmniWaterMask, MIT.

## Qué hay

| Archivo | Qué hace |
|---|---|
| `verif.py` | `casos` (los 8 de SAM 2), `clasif` (los 6 del clasificador), `oficial` (los 3 pares de data/reto, solo lo congelado), `modelo` (un modelo de la etapa 1), `diag` (qué quita que no es orilla), `prueba` (assert de los pasos propios) |
| `romper.py` | las perturbaciones; escribe los pares en data/external y una fila por perturbación |
| `coste.py` | el coste en el portátil: `carga` y `caso` |
| `tabla_romper.py` | `resultados/romper.md` desde los JSONL |
| `resultados/` | `recalculo.jsonl`, `clasif.jsonl`, `oficial.jsonl`, `modelos.jsonl`, `diag*.jsonl`, `romper-*.jsonl`, `romper.md` y `coste-portatil.jsonl` |

Qué es propio y qué no:
- **Propio**:
  - la zona: el agua de SAM ∩ B12 < 0,05;
  - los tres pasos de `orilla_estricta` con esa zona y la regla por trozo;
  - las cifras;
  - la rejilla y la referencia de «lagos» y «oficial»: el GeoJSON rasterizado aquí da los mismos píxeles que la
    caché del arnés;
  - la orilla medida con la SCL.
- **Del sistema que se mide**:
  - SAM 2: `modelos/inferir._correr`, que se vuelve a inferir;
  - la cadena de R17, `comun.cadena`, la del criterio;
  - el modelo del clasificador: `candidatas_v2._fabrica`, con la cadena y las cifras propias.
- **De la caché del arnés**: la verdad de madrid, r16, nubladas y sierra (`real`, `sobra`, `cerca__*`).

## Cómo se ejecuta

En el MINIPC (datos de todas las baterías y venv con torch), desde `backend/`:

```bash
V=../data/external/r33-vision/venv/bin/python; W=../research/prototipos/r33-vision-agua/verificacion
$V $W/verif.py prueba
$V $W/verif.py casos > $W/resultados/recalculo.jsonl          # ~2 min
$V $W/verif.py clasif > $W/resultados/clasif.jsonl            # ~2 min
$V $W/verif.py oficial > $W/resultados/oficial.jsonl          # ~3 min; solo reglas congeladas
$V $W/verif.py modelo ml4floods-bgriswirs r16 tenerife-2023:evento/png-lineal 20
$V $W/verif.py diag oficial aragon-2026/2026-07-18/oficial-10m 10
$V $W/romper.py lagos odelouca-2018/2018-08-18/cb-por-defecto 20 [perturbación ...] > $W/resultados/romper-x.jsonl
python3 $W/tabla_romper.py > $W/resultados/romper.md
```

En el PORTÁTIL, sin red, desde `backend/`:

```bash
E=../data/external/r33-vision; V=$E/venv-portatil/bin/python
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HOME=$PWD/$E/cache/hf TMPDIR=$PWD/$E/cache/tmp
flock -x ../data/external/apoyo/locks/pesado.lock unshare -rn $V ../research/prototipos/r33-vision-agua/verificacion/coste.py carga
flock -x ../data/external/apoyo/locks/pesado.lock unshare -rn $V ../research/prototipos/r33-vision-agua/verificacion/coste.py caso ../data/reto/madrid-avila
```

`coste.py` usa `data/external/r33-vision/pesos-portatil/`. Los de `pesos/` del portátil están truncados
(1.359.872 B) y fallan al cargar con `SafetensorError`.

## Dónde están los datos

- **Minipc**: `data/external/r33-vision/verificacion/`, con los pares perturbados (`romper/<batería>/<caso>/<pert>@<escala>/`)
  y los registros. Las máscaras congeladas de SAM 2 siguen en `data/external/r33-vision/mascaras/reglas/`, sin
  tocar.
- **Portátil**: solo el código y `resultados/`. A `venv-portatil` le añadí `pyproj` 3.8.0 y `pytest`, que importa la
  cadena de R17. Ocupa 1,5 GB, menos de 3 GB, así que no lo borro.

## Decidido

- Los casos que se recalculan son los peores de cada batería según las filas de R33, más uno con render supuesto, uno
  sin escala y los pares oficiales.
- Las perturbaciones se fijaron antes de medirlas. Después de la primera tanda añadí tres más duras («ceniza-negra»,
  «ceniza-negra-1km», «sombra-quemada»), Aragón oficial-10m (el peor de «oficial») y recortes de 150, 450, 1000 y
  1500 px para ver la tendencia. Atacan la regla; no la ajustan. Los recortes se centran en el quemado acertado que
  está a ≤ 300 m del agua de SAM y a > 500 m del fuego: es el peor caso a propósito.
- Los pares de data/reto se miden solo con lo congelado, para comprobar las cifras del examen. No sirven para elegir
  ni ajustar nada.
- La verdad de las baterías que no son JSON sale de la caché del arnés. En «lagos» y «oficial», la propia coincide
  píxel a píxel con la de la caché.
- «Lo que hay que llevar» cuenta los paquetes que el venv de backend no tiene, más los pesos.

## Lo que no comprobé

- La v1 del clasificador por píxel (`clasif_vaso`), que ya se descartó.
- Que rgbi y OWM nano confunden el quemado con el agua (el 16–17 % y el 65 % de El Barraco).
- El IoU de 0,40 de B11←B12.
- El coste ONNX de bgriswirs en el portátil.
- La partición agua de hoy / vaso de `lagos-vaso.md`.
- 12 masas en el portátil: el coste es lineal (~1,6 s por masa medido), así que lo estimo en ~20 s.
