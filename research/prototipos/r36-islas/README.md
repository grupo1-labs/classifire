# R36: las islas sin quemar dentro del incendio

El entregable es [`research/teledeteccion/islas-sin-quemar.md`](../../teledeteccion/islas-sin-quemar.md). Aquí está cómo se midió.

| Archivo | Qué es |
|---|---|
| `CONGELADO.md` | las propuestas (P1–P4) y los casos de fuera, con la hora en que se congelaron, antes de medirlos |
| `islas.py` | `medir <caso> <escala>` y `recorte <caso> <escala>` (el docstring dice cómo) |
| `tabla.py` | las tablas del entregable, de `resultados/` |
| `tablas.md` | todas las tablas, a las tres escalas |
| `resultados/<caso>@<escala>.json` | las cifras de un caso: EMS, la app, las islas por tamaño y quién las marca, y P1–P4 |
| `recortes/<caso>@reg.jpg` | True Color · EMS (quemado e islas) · la app (quemado, cierre, línea y el borde de las islas de EMS) |

Las máscaras (`<caso>@<escala>.npz`, con `np.packbits`) quedan en `data/external/r36/`, fuera de git: `recorte` las lee.

## Cómo se repite

Desde `backend/`, un caso cada vez. Cada uno tarda de 4 a 10 s; Ávila-Madrid, de 32 a 48 s, 15 de ellos para llevar EMS a la rejilla:

```bash
for c in madrid-avila la-mierla-guadalajara niebla-huelva sierra-oeste-2026-07-24 fermoselle-2026-08-01 \
         effis-561098-12m effis-561098-24m effis-570518-12m effis-570518-24m; do
  for e in reg sin20 sin; do uv run python ../research/prototipos/r36-islas/islas.py medir $c $e; done
done
uv run python ../research/prototipos/r36-islas/islas.py recorte la-mierla-guadalajara reg
python3 ../research/prototipos/r36-islas/tabla.py
```

- `<escala>`: `reg`, la real (la del registro de R32 en los oficiales, la de la escena o la de `verdad.json` en los de fuera); `sin`, la supuesta de `main` (60 m/px); `sin20`, la supuesta que se adoptó después (20 m/px), simulada cambiando `scene.ASSUMED_SCALE_M`.
- Necesita en `data/external/`: `ems-emsr900`, `ems-emsr898`, `ems-emsr913`, `ems-emsr908`, `ems-emsr892` y `ems-emsr905` (`scripts/descargar_ems.py`); las escenas de `sentinel2/` (las previas de P4 y Fermoselle); `casos/sierra-oeste-2026-07-24`; y `r35/bateria/effis-561098-*` y `effis-570518-*` (R35).
- La georreferencia de los pares oficiales es la del registro de R32 (`../r32-agua-externa/examen/<par>/registro.json`).
