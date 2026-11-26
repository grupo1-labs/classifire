# Arnés común de R32 y R33: cómo medir una candidata

Todo se ejecuta desde `backend/`. **En el minipc**, antes: `export PATH=$HOME/.local/bin:$PATH` (por ssh no está `uv`).

```bash
cd ~/indra-challenge/backend      # o backend en el portátil
uv run python ../research/prototipos/r32-agua-externa/arnes/arnes.py medir <bateria> <modulo.py> <salida.jsonl> [--procesos N] [--solo nombre]
uv run python ../research/prototipos/r32-agua-externa/arnes/arnes.py resumen <salida.jsonl> [más.jsonl ...]
uv run python ../research/prototipos/r32-agua-externa/arnes/arnes.py tiempo <modulo.py> [--solo nombre] [--bateria sierra --caso 24jul/cb-por-defecto-jpg] [--lado 9930x6141]
```

- `<bateria>`: `sierra` | `r16` | `nubladas` | `r22` | `madrid` | `lagos` | `oficial`, o la ruta de un JSON con el
  formato de «lagos» y «oficial» (abajo). Qué hay en cada máquina: tabla «Baterías».
- `<modulo.py>`: la ruta de tu módulo de candidatas (abajo).
- `--procesos N`: casos en paralelo (por defecto 2). Minipc: como mucho 4 y mira `free -g` antes. Portátil: 2.
- `--solo nombre`: mide solo esa candidata del módulo (se puede repetir).
- La salida es una línea JSON por caso × escala × candidata × modo. `resumen` da la tabla Markdown por batería,
  candidata y modo, y debajo la lista de los casos que pasan del 1 %.
- `tiempo`: los segundos de cada candidata (fábrica y ganchos) a **9930×6141 px sin escala**, el tamaño del par
  oficial de Ávila-Madrid: el caso, reescalado por vecino más próximo, con la misma extensión y píxeles más finos.
  Da también la cadena de F1 sin ganchos y la memoria máxima (~5,5 GB a 9930×6141: de uno en uno). `--lado 3864x2564`
  es el tamaño del criterio de coste. En el portátil, con `--bateria madrid --caso la-mierla-2026/2026-07-21/cb-por-defecto-jpg`
  (no necesita la verdad de EMSR900).
- Una candidata que lanza una excepción en un caso deja una fila con `error` y `traza`; las demás se miden igual.
- Lo largo, con `nohup … > log 2>&1 &`. Las bases y las verdades de cada caso se cachean en
  `data/external/r32-agua/cache/<bateria>/` (la primera vez cuesta; luego, solo tu candidata y la cadena).

## La interfaz de una candidata

Un módulo Python con `candidatas()` que devuelve `{nombre: fabrica}`:

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "arnes"))  # ajusta a tu carpeta
import arnes  # noqa: E402  (para ganchos_desde_zona y ganchos_quitar_en_zona)

def mi_agua(caso):
    zona = ...                      # ndarray bool con forma caso.forma: el agua y el vaso
    return {"zona": zona}           # el arnés la convierte con arnes.ganchos_desde_zona(zona, caso)
    # o bien: return arnes.ganchos_quitar_en_zona(zona, caso, margen_m=60)
    # o bien: return {"quitar_pixel": f, "quitar_trozo": g, "no_cerrar": h}   (cualquiera de los tres)

mi_agua.georreferenciada = True     # opcional (por defecto False): sitúa sus datos solo con caso.T y caso.crs

def candidatas():
    return {"mi_agua": mi_agua}
```

`fabrica(caso)` devuelve **o bien** un dict de ganchos de `comun.cadena` de R17, **o bien** `{"zona": máscara}`:

- `quitar_pixel(bandas, quemado)` → máscara bool: sale antes de los trozos.
- `quitar_trozo(comps, bandas)` → bool por trozo (`comps.label`, `comps.sizes`, `comps.pixels`, `comps.on_fire`).
- `no_cerrar(bandas)` → máscara bool: donde el cierre no puede añadir píxeles.
- `bandas` = dict con `B02`, `B03`, `B04`, `B8A`, `B12`, `nbr`, `domain`, `fire`, `scale_m`, `valid`.
  `scale_m` es `scene.filter_scale_m`: la escala real o, **sin escala, los 60 m/px que supone la app**
  (`wildfire.core.scene.ASSUMED_SCALE_M`). En una imagen de 10 m sin escala, los radios en metros quedan ~6 veces
  más pequeños en el terreno: es lo que hará la app y es lo que se mide.
- `{"zona": m}`: `m` es el agua y el vaso en la rejilla del caso (bool, `caso.forma`). El arnés aplica
  `ganchos_desde_zona(m, caso)`: los tres pasos de `orilla_estricta` con `m` como agua y los mismos radios.

Funciones públicas del arnés (metros pasados a píxeles con `bandas["scale_m"]`, como `orilla_estricta`):

- `arnes.ganchos_desde_zona(zona, caso, radio_pixel_m=60, radio_trozo_m=40, radio_cierre_m=40, suma=0.25, claro=0.15, fuego_m=500)`:
  `orilla_estricta` con la zona como agua (quita lo oscuro o claro de la franja de 60 m, los trozos sin fuego con
  la mitad en la franja de 40 m, y no cierra en la franja ni en la zona), a más de 500 m del fuego activo.
- `arnes.ganchos_quitar_en_zona(zona, caso, margen_m, lejos_fuego_m=500)`: quita todo lo marcado dentro de la
  zona más `margen_m` y a más de `lejos_fuego_m` del fuego activo, y no deja que el cierre lo devuelva.
- `arnes.componer(g1, g2)`: unión de dos dicts de ganchos (la usa el modo «sumada»).
- `arnes.preparar(spec)` → `(caso, verdad, bases)` y `arnes.casos_de(bateria)` → las `spec`: para explorar a mano.

### Lo que trae `caso`

| Campo | Qué es |
|---|---|
| `caso.id`, `caso.bateria`, `caso.sitio`, `caso.fecha`, `caso.formato` | identificación (`caso.sitio` sirve para buscar tus datos por sitio) |
| `caso.escala` | la del formato (20, 60 o 10 m) o `None` (sin escala: la app supone 60 m en los filtros) |
| `caso.carpeta` | la carpeta con `true_color.png|jpg`, `swir.png|jpg` y `caso.json` |
| `caso.scene` | la escena como la ve la app (`wildfire.inputs.load`): `scene.bands`, `scene.valid`, `scene.filter_scale_m`… |
| `caso.fuego` | máscara del fuego activo de la app |
| `caso.render_supuesto` | `scene.true_color_render_assumed or scene.swir_render_assumed` |
| `caso.T`, `caso.crs`, `caso.forma` | la georreferencia de la rejilla del caso (Affine, texto del CRS, (alto, ancho)), también si el caso es un PNG o JPEG sin coordenadas (sale del `bandas.tif` de origen o del `caso.json`) |
| `caso.px_m`, `caso.px_ha` | lado y área **reales** del píxel (de `caso.T`, no de la escala supuesta) |
| `caso.caja_lonlat` | (minlon, minlat, maxlon, maxlat) de la rejilla, en EPSG:4326 |

Las verdades (`real`, `sobra`, `cerca_agua`) **no** se dan a la candidata. Una candidata **no** debe leer el
`bandas.tif` ni la SCL del caso: la app no los tiene.

**Georreferenciada.** Si `fabrica.georreferenciada = True`, la fábrica sitúa sus datos **solo** con `caso.T` y
`caso.crs`. En los casos con incendio, el arnés la vuelve a llamar con `caso.T` desplazado 20 m y 40 m al N, S, E y
O (el error de situar en el mapa, R07) y guarda la peor pérdida.

## Modos

- **sola**: sus ganchos sobre F1 (la app). Es lo que pasa con render supuesto.
- **sumada**: sus ganchos unidos (`componer`) a los de `orilla_estricta`; la base es F1 + `orilla_estricta`.
  Con render supuesto `orilla_estricta` no actúa: ahí la base es F1 y «sumada» es igual que «sola».

## Métricas por caso (cada línea del JSONL)

`perdida_pct` (del quemado de referencia que la base ya acierta; solo con incendio y referencia), `real_perdido_ha`,
`sobra_quitada_ha` (a más de 100 m de la referencia), `orilla_quitada_ha` (lo anterior a ≤ 60 m del agua de
cualquier fuente de referencia), `orilla_por_fuente` (lo mismo con cada fuente sola: `scl`, `worldcover`, `gsw`),
`quitada_ha` (todo lo que quita), `anadida_ha`, `ha_base`, `ha`, `segundos` (la fábrica y sus ganchos),
`zona_ha` (si devuelve zona), `render_supuesto`, `fuentes_agua` y, si es georreferenciada, `desplazado`
(`peor`, `peor_perdida_pct` y la pérdida y la orilla quitada de cada desplazamiento).
En sequía y sin incendio, solo el beneficio: sobra = todo lo válido.

**Circularidad de «cerca_agua».** El agua de referencia es la SCL = 6 de la propia escena, WorldCover = 80 y
GSW > 0 (los que haya en `data/external/r32-agua/fuentes/<sitio>/`, en `r25-madrid/<sitio>/worldcover.tif` o, en
Sierra Oeste, en `auxiliares/` y `r21-datos-externos/`). WorldCover y GSW son también candidatas de R32: una
candidata hecha con GSW sale favorecida en «orilla» medida con GSW. Para compararla, usa `orilla_por_fuente` sin su
propia fuente (por ejemplo, solo `scl`). La SCL no es candidata (la app no la tiene), pero el clasificador de
Sen2Cor también confunde sombras y quemado oscuro con agua. La puerta (la pérdida) no depende de esto.

## Baterías

| Batería | Qué es | Escalas | Verdad | Minipc | Portátil |
|---|---|---|---|---|---|
| `sierra` | diseño: 16 jul (control, el Burguillo), 24, 26 y 29 jul, 2 y 8 ago × png-lineal, jpg y 60 m | 20/60 y sin | EMSR900 (el 16 jul, los trozos de F1 que tocan el fuego, como R31) | sí | sí (casos en la caché) |
| `nubladas` | las de R31 (20 y 23 ago, con nubes) | 20/60 y sin | EMSR900 | sí | no |
| `r16` | 8 incendios fuera de Madrid, evento y control | 20/60 y sin | EMS de R16 | sí | no |
| `r22` | trampas sin incendio (solo beneficio) | 20/60 y sin | ninguna: todo sobra | sí | no |
| `madrid` | R25: 8 incendios, incendio y control, 4 formatos | 20/60 y sin | EFFIS o EMS (R25 `vista`) | sí (reconstruida el 15 oct, 12:20) | sí |
| `lagos` | embalses: incendios en la orilla y sequías (`../bateria/bateria.json`) | según formato | GeoJSON del JSON | cuando se congele | — |
| `oficial` | formato oficial (JPEG 2500×1546, cb-por-defecto, 10 m) y su recorte a 20 m (`cb-por-defecto-jpg`) sobre 20 escenas de sierra, r16 y madrid (`../formato-oficial/casos.json`, congelada a las 12:43: 40 casos, 80 con las escalas) | 10 o 20, y sin | GeoJSON del JSON (EMS o EFFIS) | sí | — |

Las referencias (`identidad` y `orilla_estricta`), medidas en el minipc, están en `resultados/referencia-<bateria>.jsonl`
y su resumen en `resultados/referencias.md`. En el minipc corre `vigia.sh`: mide «lagos» en cuanto se congele y vuelve
a medir las demás cuando `fuentes_globales.py` acabe de bajar WorldCover y GSW (registro en
`data/external/r32-agua/cache/logs/vigia.log`).

### Formato de una batería JSON («lagos», «oficial»)

Rutas relativas a la raíz del repo. El arnés se niega a medir si falta `congelada` o si un archivo de `sha256` falta o
cambió. La escala no va en el caso: el arnés usa la del sufijo del formato (`-60m` → 60, `-10m` → 10, si no 20) y sin
escala.

```json
{"congelada": "2026-10-15 HH:MM", "criterio_de_seleccion": "…",
 "sitios": [{"sitio": "slug", "tipo": "incendio|sequia", "embalse": "…", "caja_lonlat": [o, s, e, n], "crs": "EPSG:326xx",
             "fecha": "AAAA-MM-DD", "referencia": "ruta|null", "tipo_referencia": "ems|effis|ninguna", "notas": "…"}],
 "casos": [{"id": "sitio/fecha/formato", "sitio": "slug", "tipo": "incendio|sequia", "fecha": "AAAA-MM-DD",
            "formato": "png-lineal|cb-por-defecto|cb-por-defecto-jpg|cb-por-defecto-60m|oficial-10m",
            "carpeta": "data/external/…/casos/<escena>/<formato>", "bandas": "data/external/…/escenas/<escena>/bandas.tif",
            "referencia": "ruta a GeoJSON EPSG:4326|null", "tipo_referencia": "ems|effis|ninguna"}],
 "sha256": {"ruta": "hash"}}
```

- La rejilla del caso sale de `caso.json` (`escena` con `recorte_px_origen`/`recorte_px_tamano`, como
  `generar_casos.py`, o `transform` y `crs`) o, si no, del `bandas.tif` entero escalado al tamaño de la imagen.
- `real` = la referencia rasterizada (regla del centro) ∩ lo válido; `sobra` = lo válido a más de 100 m de ella.
  Un incendio sin referencia no da pérdida ni sobra (solo `quitada_ha`).
