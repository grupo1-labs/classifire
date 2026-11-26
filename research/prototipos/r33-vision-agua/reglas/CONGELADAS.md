# R33 · reglas congeladas

**Congeladas el 15 oct 2026 a las 14:12** (hora del portátil y del minipc, que coinciden), antes de medir nada en la
batería «lagos» y en el examen (`data/reto`). No se ha abierto ni medido ninguna de las dos. Desde esta hora,
`candidatas.py` no cambia: si cambia su sha256, lo medido después ya no vale para estas reglas.

## Las tres

| # | Nombre en `candidatas.py` | Regla | Papel |
|---|---|---|---|
| 1 | `sam2-agua-oscura` | zona = el agua de SAM 2 ∩ B12 < 0,05; los tres pasos de `orilla_estricta` con esa zona (`arnes.ganchos_desde_zona`) | **la recomendada** |
| 2 | `sam2-agua-oscura-quitar60` | la misma zona; quita todo lo marcado a ≤ 60 m de ella y a > 500 m del fuego activo, y el cierre no lo devuelve (`arnes.ganchos_quitar_en_zona`) | la alternativa: otro mecanismo, el mismo modelo |
| 3 | `sam2-agua` | zona = el agua de SAM 2 sin filtro; los tres pasos | **control, no recomendada**: pierde hasta el 2,2 % en Sierra Oeste el 26 jul (diseño) |

La tercera va como control: dice en «lagos» si SAM 2 se mete en el quemado oscuro junto a un embalse, que es lo que
el filtro de B12 arregla. Las tres usan la misma inferencia (la máscara en disco), así que medirlas cuesta lo mismo
que medir una.

Se miden con el arnés de R32 como cualquier candidata, con `--solo` para cada una:

```bash
# MINIPC, desde backend/ (el venv de R33 tiene torch y transformers)
V=../data/external/r33-vision/venv/bin/python
R=../research/prototipos/r33-vision-agua/reglas
$V ../research/prototipos/r32-agua-externa/arnes/arnes.py medir lagos $R/candidatas.py $R/resultados/lagos.jsonl --procesos 1 \
   --solo sam2-agua-oscura --solo sam2-agua-oscura-quitar60 --solo sam2-agua
```

## El código (sha256)

| Archivo | sha256 |
|---|---|
| `research/prototipos/r33-vision-agua/reglas/candidatas.py` | `3b7178d9beb3f06f9c38c6fd065d084b853575e3efacbc8a6c3a37b34d6b8c68` |
| `research/prototipos/r33-vision-agua/modelos/inferir.py` (SAM 2 y sus semillas) | `63e1cf031534bf3e3aa6d0eb36574b410f0dbe13d096b30ef9e234f5dfc178b9` |
| `research/prototipos/r32-agua-externa/arnes/arnes.py` (`ganchos_desde_zona`, `ganchos_quitar_en_zona`) | `2ca10377f10776377d7a90dbe2bfd0f182c31e4fcfb5b8ce41075607fc364e28` |
| `research/prototipos/r17-orillas/comun.py` (la cadena con ganchos) | `12fd1a144878ed7c75713f169c239322f248974329556945915e85ec72fbf5e5` |
| `research/prototipos/r17-orillas/reglas.py` (`Orilla`, `trozos_de_orilla`) | `5100fffc0868f3e4a28f33ad2dd6436c00242ab985339c3dd70d5243588e7678` |

Iguales en el portátil y en el minipc (comprobado a las 14:12).

## El modelo y sus pesos

SAM 2.1 hiera-tiny (Meta, Apache-2.0), por `transformers` (`Sam2Model`, `Sam2Processor`), en
`data/external/r33-vision/pesos/sam2.1-hiera-tiny/` del **minipc**. Lo que carga `from_pretrained`:

| Archivo | Tamaño | sha256 |
|---|---|---|
| `model.safetensors` | 155.908.064 B | `48c14467e5cf9e51870511feb72c89688e82dd74523142c0538b663e193ac2a7` |
| `config.json` | 5.695 B | `860aff9751b139d83a4ad7df1e5535416fded533e0ead02625edbefcb9953cce` |
| `preprocessor_config.json` | 683 B | `6ebf229ee259368ce4a8d4f2fe893a72b053023710853e257253939e601f583d` |
| `processor_config.json` | 95 B | `f8a68e865cfad115c1c2763f3d93eca7b1c622da06da2a9273eb437fb2389b6d` |

Entorno medido: torch 2.14.1+cpu, transformers 5.19.0, numpy 2.5.2, scipy 1.18.1, opencv-python-headless 5.0.0
(venv `data/external/r33-vision/venv` del minipc). Lo que habría que llevar a la final: los 156 MB de pesos (≤ 1 GB)
y torch + transformers, que es un cambio de stack.

## Los parámetros

- **Entrada**: el par como lo lee la app (`caso.scene.bands` y `scene.valid`; la True Color del archivo, a la
  rejilla de la escena). Nada del bandas.tif, de la SCL ni de coordenadas: `georreferenciada = False`.
- **Reducción**: factor entero hasta lado ≤ 1288 px, por área (`inferir.reducir`); las máscaras se suben bilineal y
  se cortan en 0,5.
- **Semillas** (`inferir.semillas_agua`): NDWI(B03, B8A) > 0,2 y B12 < 0,05, dentro de lo válido, erosionado 1 px.
- **SAM 2** (`inferir._sam2`): las 12 masas mayores de ≥ 30 px; recorte del doble de la masa (mínimo 256 px) centrado
  en ella; 3 puntos interiores (máximos de la distancia); `multimask_output=True`; agua = la máscara de mayor
  puntuación.
- **Filtro oscuro** (1 y 2): B12 < 0,05 (`OSCURA_B12`).
- **Pasos de la zona** (1 y 3; los de `orilla_estricta`): franja de 60 m para los píxeles (fuera si B8A + B12 < 0,25
  o B04 > 0,15), trozos sin fuego con la mitad en la franja de 40 m, sin cierre en la franja de 40 m ni en la zona;
  todo a más de 500 m del fuego activo. Metros en la escala de los filtros de la app (sin escala, 60 m/px).
- **Quitar** (2): a ≤ 60 m de la zona (`QUITAR_M`) y a > 500 m del fuego activo.

## Lo medido antes de congelar (arnés de R32, minipc; modo «sola», sobre F1)

Fallos = casos con incendio que pierden > 1 %. Orilla = ha de orilla quitadas. Tablas completas en
`resultados/tablas.md`.

| Batería | `orilla_estricta` | 1 `sam2-agua-oscura` | 2 `…-oscura-quitar60` | 3 `sam2-agua` |
|---|---|---|---|---|
| r16 (48) | 0 fallos, 0,01 %, 11,2 ha | 0, 0,02 %, 240,7 ha | 0, 0,24 %, 239,8 ha | 0, 0,02 %, 154,4 ha |
| Madrid (96) | 0, 0,82 %, 100,8 ha | 0, 0,12 %, 205,6 ha | 0, 0,12 %, 206,7 ha | 0, 0,19 %, 105,9 ha |
| nubladas (12) | 0, 0,19 %, 0,1 ha | 0, 0,11 %, 29,6 ha | 0, 0,15 %, 28,9 ha | 0, 0,11 %, 25,0 ha |
| oficial (76; 10 m y 20 m, con escala y sin ella) | 0, 0,25 %, 66,5 ha | 0, 0,37 %, 335,0 ha | 0, 0,45 %, 344,4 ha | 0, 0,30 %, 221,1 ha |
| Sierra Oeste (36, diseño) | 0, 0,12 %, 156,2 ha | 0, 0,07 %, 143,9 ha | 0, 0,12 %, 147,9 ha | **5**, 2,22 %, 106,8 ha |
| con render supuesto (Madrid) | 0,5 ha | 46,1 ha | 46,6 ha | 27,4 ha |
| sumada a `orilla_estricta`, Sierra | — | +95,4 ha | +95,6 ha | +61,4 ha |

Descartadas: `sam2-vaso` (falla el formato oficial: Sierra Oeste 26 jul oficial-10m a 10 m, 2,15 %),
`sam2-agua-quitar60` (Sierra 26 jul, ~10 %), `sam2-agua-dil60` (menos orilla que `sam2-agua` y el mismo fallo del
26 jul) y `sam2-agua+propia` (en «sola» es `sam2-agua` sumada a `orilla_estricta`, con el mismo fallo del 26 jul).
