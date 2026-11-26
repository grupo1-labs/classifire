# Las imágenes oficiales del reto

## Lo que llegó el 15 oct

Indra dio tres pares oficiales, todos JPEG de 8 bits sin coordenadas ni escala, y el enunciado. Van con sus nombres originales, una carpeta por zona:

| Carpeta | Zona y fecha | Tamaño | Imágenes |
|---|---|---|---|
| `madrid-avila/` | Ávila-Madrid, 26 jul (el par oficial principal) | 9930×6141 | True Color, SWIR |
| `niebla-huelva/` | Niebla (Huelva), 8 ago | 2500×1546 | True Color, SWIR, Wildfires |
| `la-mierla-guadalajara/` | La Mierla (Guadalajara), 21 jul | 2500×1546 | True Color, SWIR, Wildfires |

- **La Mierla es el tercer par oficial.** El mentor lo añadió a última hora, y por eso no sale en el enunciado.
- **La imagen Wildfires no es una entrada.** El análisis usa solo la True Color y la SWIR. La Wildfires resalta el incendio y es casi la solución: sirve solo para comprobar que lo nuestro está bien ([ADR 0011](../../docs/adr/0011-el-escenario-2-es-el-objetivo.md)).

## Lo que dijo el triaje

- **`wildfire triage`**, en los tres pares: JPEG, RGB de 8 bits; la True Color, L2A optimizada, y la SWIR, HighlightCompress, las dos detectadas; sin escala ni georreferencia; el B04 cuadra entre las dos imágenes.
- **Los mentores permitieron todos los datos externos.** Es el escenario 2 ([ADR 0011](../../docs/adr/0011-el-escenario-2-es-el-objetivo.md)).

## `par-oficial.json`

Es la lista de los pares oficiales que van en la galería, en su orden. Se escribió el 15 oct con lo que dio el triaje y los datos externos que permitieron los mentores. El primero es Ávila-Madrid, el principal:

```json
[
  {
    "slug": "avila-madrid-2026-07-26",
    "true_color": "madrid-avila/2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_True_color.jpg",
    "swir": "madrid-avila/2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_SWIR.jpg",
    "scale_m": null,
    "swir_composite": "B12-B8A-B04",
    "date": "2026-07-26",
    "external_sources": ["all"],
    "main_fire_only": true,
    "title": "Ávila-Madrid, 26 jul 2026",
    "description": "El par oficial principal: los JPEG de Indra, sin coordenadas ni escala, analizados con datos externos."
  }
]
```

Detrás van Niebla (`niebla-2026-08-08`) y La Mierla (`la-mierla-2026-07-21`), con las mismas opciones, cada uno con su carpeta, su fecha y su título.

`make precompute` lo lee: analiza cada par con sus opciones y los pone los primeros en la galería, en este orden, marcados como pares oficiales y con sus opciones en el índice. Después va el caso del 24 jul.

- **El principal, el primero**, es el que abre la raíz de la URL pública y el que pone sus opciones en el formulario de la web, menos la fecha: la web la saca del nombre de los archivos.
- **El plan B encuentra los tres.** Busca en la galería el resultado del mismo par con las opciones con que se calculó, así que lo encuentra aunque en el formulario se haya cambiado alguna.
- **Cada par se abre por su `slug`**: `?resultado=niebla-2026-08-08`, por ejemplo.
- **Sin `par-oficial.json`**, el precálculo no trae pares oficiales.
- **Un solo par** también vale como un objeto, sin la lista. Así se escribió el primer `par-oficial.json`, con el `slug` `par-oficial`.

Las claves de cada par:

- `true_color` y `swir` (obligatorios): los nombres de los dos archivos dentro de esta carpeta, tal como vienen. Admiten la subcarpeta (`madrid-avila/…`).
- `slug`: cómo se llama su resultado en la galería y en la dirección: minúsculas, cifras y guiones. Dos pares no pueden llevar el mismo. Por defecto, `par-oficial` para el primero y `par-oficial-2`, `par-oficial-3`… para los demás.
- `scale_m`: metros por píxel, de 1 a 1000. Con `null`, como aquí, la escala sale de la georreferencia si el registro sitúa la imagen en el mapa; si no, las medidas van en píxeles.
- `swir_composite`: la composición de la SWIR. Por defecto, `B12-B8A-B04`, la única admitida de momento.
- `date`: la fecha de la imagen, `AAAA-MM-DD`. En los pares oficiales es la del nombre de los archivos, la misma que pone la web al subirlos. Sin ella, `null`.
- `external_sources`: las fuentes externas permitidas, `reference_library`, `ems`, `basemap`, `settlements` y `previous_scene`, o `["all"]`. Por defecto, ninguna (`[]`). `settlements` da qué hay cerca y la ciudad; la ciudad necesita además los contornos de la caja de cada par en `data/external/ciudades/` ([`docs/preparacion.md`](../../docs/preparacion.md) §4).
- `main_fire_only`: solo el incendio principal, `true` o `false` (sin comillas). Por defecto, `true`.
- `title` y `description`: lo que dice la galería. Tienen un texto por defecto.

Lo que falte va con su valor por defecto. Una clave que no está en esta lista, o un valor mal escrito, para el precálculo con una línea que dice qué par, qué clave y qué se esperaba.
