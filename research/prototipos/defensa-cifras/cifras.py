"""Las cifras de la defensa: los tres pares oficiales frente a Copernicus EMS, con la app de `main`.

Uso (desde backend/):
  uv run python ../research/prototipos/defensa-cifras/cifras.py [--out /tmp/defensa-cifras] [--pares a,b] [--reusar]

Por cada par oficial de `data/reto/par-oficial.json`:
1. `wildfire analyze` con las opciones del par, como la web: sin escala, con su fecha y todas las fuentes
   externas. Si el registro lo sitúa en el mapa, el análisis vuelve con su georreferencia (ADR 0009).
2. La rejilla de la imagen en la UTM local, recortada a la caja del AOI de EMS, y la verdad de R09 en esa malla:
   el dominio es lo que EMS analizó (AOI ∩ huella de su imagen − lo no analizado) y tiene dato en la nuestra.
   Es el camino de `tests/acceptance/ems.py::burned_area_in_utm` y de `triaje-15-oct/ems-madrid/metricas.py`.
3. El área quemada (todos los niveles y solo el probable): IoU, Dice, precisión, recall y error de área. El fuego
   activo frente a las líneas (frentes) y los puntos (llamas activas) de EMS, si el producto los trae.
4. En Niebla y La Mierla, el fuego activo frente al fuego de la imagen Wildfires, que no es una entrada, con las
   dos reglas del triaje: por focos, la de `triaje-15-oct/calidad-la-mierla-guadalajara/fuego_wf.py` (naranja o
   amarillo saturado que la True Color no tiene; focos de ≥ 3 px a ≤ 3 px de lo nuestro), y por píxeles, la de
   `triaje-15-oct/calidad-niebla-huelva/07_wildfires_ref.py` (rojo saturado, sin los sueltos; a ≤ 3 px).
Escribe `cifras.json` y `cifras.md` en --out. Con --reusar, no repite un análisis que ya esté en --out.
"""

import argparse
import json
import math
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import shapely
from PIL import Image
from pyproj import Transformer
from rasterio.features import rasterize
from rasterio.transform import Affine
from scipy import ndimage as ndi
from shapely.geometry import shape

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "backend"))  # las ayudas de la aceptación (`tests.acceptance`)

from tests.acceptance import r09_ref  # noqa: E402
from tests.acceptance.ems import _apply, pixel_grid_in_utm  # noqa: E402
from wildfire.inputs import InputFile, load  # noqa: E402

RETO = REPO / "data" / "reto"
EXTERNAL = REPO / "data" / "external"

# La verdad de cada par: la activación de EMS y los productos con que se compara. Ávila-Madrid y La Mierla, con
# la delineación sobre el mismo Sentinel-2 que la imagen oficial. Niebla no la tiene: su imagen (8 ago, ~11:15 UTC)
# queda entre dos delineaciones de Legion, una de 4,5 h antes y otra de 25,5 h después, y se compara con las dos.
REFERENCES = {
    "avila-madrid-2026-07-26": [
        ("EMSR900", ["AOI02_DEL_M2", "AOI03_DEL_M2"], "Sentinel-2 del 26 jul, 10:56: la misma pasada"),
    ],
    "la-mierla-2026-07-21": [
        ("EMSR898", ["AOI01_DEL_M1", "AOI02_DEL_M0"], "Sentinel-2 del 21 jul, 10:56: la misma pasada"),
    ],
    "niebla-2026-08-08": [
        ("EMSR913", ["AOI01_DEL_M0"], "Legion del 8 ago, 06:43: 4,5 h antes"),
        ("EMSR913", ["AOI01_DEL_M1"], "Legion del 9 ago, 12:48: 25,5 h después"),
    ],
}


def git_head() -> str:
    head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True, text=True)
    dirty = subprocess.run(
        ["git", "status", "--porcelain", "backend/src"], cwd=REPO, capture_output=True, text=True
    )
    return head.stdout.strip() + (" (con cambios sin subir en backend/src)" if dirty.stdout.strip() else "")


def analyze(pair: dict, out: Path, reuse: bool) -> tuple[dict, float]:
    folder = out / pair["slug"]
    if reuse and (folder / "analysis.json").exists():
        A = json.loads((folder / "analysis.json").read_text())
        A["commit"] = (folder / "commit.txt").read_text() if (folder / "commit.txt").exists() else "?"
        return A, float("nan")
    cmd = [
        "uv",
        "run",
        "wildfire",
        "analyze",
        str(RETO / pair["true_color"]),
        str(RETO / pair["swir"]),
        "--external",
        ",".join(pair["external_sources"]),
        "-o",
        str(folder),
    ]
    cmd += ["--main-fire-only"] if pair.get("main_fire_only", True) else ["--no-main-fire-only"]
    cmd += ["--date", pair["date"]] if pair.get("date") else []
    cmd += ["--scale-m", str(pair["scale_m"])] if pair.get("scale_m") else []
    t0 = time.perf_counter()
    run = subprocess.run(cmd, capture_output=True, text=True)
    seconds = time.perf_counter() - t0
    print(run.stdout.strip(), run.stderr.strip()[-2000:], sep="\n")
    if run.returncode:
        sys.exit(f"wildfire analyze falló con {pair['slug']}")
    (folder / "commit.txt").write_text(git_head())
    A = json.loads((folder / "analysis.json").read_text())
    A["commit"] = git_head()
    return A, seconds


def compare(A: dict, valid: np.ndarray, activation: str, products: list[str]) -> dict:
    r09_ref.EMS = EXTERNAL / f"ems-{activation.lower()}"  # ems_layer lee la activación de este global
    W, H = A["grid"]["width"], A["grid"]["height"]
    geo = A["georeference"]
    crs, T = geo["crs"], tuple(geo["transform"])
    layers = {L["kind"]: L for L in A["layers"]}
    grid, utm = pixel_grid_in_utm(crs, T, W, H)
    to_utm = Transformer.from_crs("OGC:CRS84", utm, always_xy=True)

    def project(geoms):
        move = lambda xy: np.column_stack(to_utm.transform(xy[:, 0], xy[:, 1]))  # noqa: E731
        return [shapely.transform(g, move) for g in geoms]

    aoi = shapely.union_all(
        project([g for p in products for g in r09_ref.ems_layer(p, "areaOfInterestA")[0]])
    )
    c0, r0, c1, r1 = shapely.transform(
        aoi, lambda xy: np.column_stack(_apply(~grid, xy[:, 0], xy[:, 1]))
    ).bounds
    c0, r0 = max(0, math.floor(c0)), max(0, math.floor(r0))
    c1, r1 = min(W, math.ceil(c1)), min(H, math.ceil(r1))
    shp = (r1 - r0, c1 - c0)
    if min(shp) <= 0:
        return dict(overlap=False)
    window = grid @ Affine.translation(c0, r0)

    # Lo válido, en el centro de cada celda: de la UTM a la georreferencia de la imagen y a su píxel.
    rows, cols = (i.ravel() + 0.5 for i in np.mgrid[0 : shp[0], 0 : shp[1]])
    xs, ys = (
        np.asarray(w)
        for w in Transformer.from_crs(utm, crs, always_xy=True).transform(*_apply(window, cols, rows))
    )
    col, row = (np.floor(w).astype(int) for w in _apply(~Affine(*T), xs, ys))
    inside = (row >= 0) & (row < H) & (col >= 0) & (col < W)
    cells = np.zeros(row.size, bool)
    cells[inside] = valid[row[inside], col[inside]]
    truth = r09_ref.ems_ground_truth_on((window, utm, shp), products, cells.reshape(shp))
    if not truth["domain"].any():
        return dict(overlap=False)

    def mask(kind, levels=None):
        feats = layers[kind]["contours"]["lonlat"]["features"]
        geoms = project(
            [shape(f["geometry"]) for f in feats if levels is None or f["properties"]["level"] in levels]
        )
        return (
            rasterize(geoms, out_shape=shp, transform=window, dtype="uint8").astype(bool)
            if geoms
            else np.zeros(shp, bool)
        )

    res = dict(
        overlap=True,
        window_px=[c0, r0, c1, r1],
        domain_ha=float(truth["domain"].sum()) * truth["px_m"] ** 2 / 1e4,
    )
    for name, levels in (
        ("burned", None),
        ("burned_sin_bajo", {"high", "nominal"}),
        ("burned_high", {"high"}),
    ):
        m = r09_ref.burned_area_metrics(mask("burned_area", levels), truth)
        m.update(precision=1 - m["ce"], recall=1 - m["oe"])
        m["iou_sin_2px_de_borde"] = r09_ref.burned_area_metrics(
            mask("burned_area", levels), truth, buffer_px=2
        )["iou"]
        res[name] = m
    fire = mask("active_fire")
    hs = r09_ref.hotspot_metrics(fire, truth)
    res["fire"] = dict(
        ha_in_domain=float((fire & truth["domain"]).sum()) * truth["px_m"] ** 2 / 1e4,
        pct_inside_ems_burned=100
        * float((fire & truth["burned"]).sum())
        / max(1, int((fire & truth["domain"]).sum())),
        front=r09_ref.active_front_metrics(fire, truth),
        flames={str(k): v for k, v in hs.items()},
    )
    return res


def wildfires(A: dict, pair: dict) -> dict | None:
    """El fuego activo frente a los focos de la imagen Wildfires, en la rejilla de la imagen."""
    wf_path = RETO / pair["true_color"].replace("True_color", "Wildfires")
    if not wf_path.exists():
        return None
    wf = np.asarray(Image.open(wf_path).convert("RGB")).astype(int)
    tc = np.asarray(Image.open(RETO / pair["true_color"]).convert("RGB")).astype(int)
    wfire = (wf[..., 0] >= 180) & (wf[..., 0] - wf[..., 2] >= 110) & (np.abs(wf - tc).sum(-1) >= 60)
    layer = next(L for L in A["layers"] if L["kind"] == "active_fire")
    geoms = [shape(f["geometry"]) for f in layer["contours"]["pixel"]["features"]]
    fire = (
        rasterize(geoms, out_shape=wfire.shape, dtype="uint8").astype(bool)
        if geoms
        else np.zeros(wfire.shape, bool)
    )
    eight = np.ones((3, 3), bool)
    lab, n = ndi.label(wfire, eight)
    sizes = np.asarray(ndi.sum(wfire, lab, range(1, n + 1)))
    hit = np.asarray(ndi.maximum(ndi.binary_dilation(fire, eight, iterations=3), lab, range(1, n + 1)), bool)
    big = sizes >= 3
    flab, fn = ndi.label(fire, eight)
    fhit = np.asarray(
        ndi.maximum(ndi.binary_dilation(wfire, eight, iterations=3), flab, range(1, fn + 1)), bool
    )
    red = ndi.binary_opening(
        (wf[..., 0] >= 200) & (wf[..., 2] <= 110) & (wf[..., 0] - wf[..., 2] >= 120), np.ones((2, 2))
    )
    red_hit = float((red & ndi.binary_dilation(fire, iterations=3)).sum()) / max(1, int(red.sum()))
    return dict(
        wf_foci=int(big.sum()),
        wf_foci_hit=int(hit[big].sum()),
        wf_px=float(sizes[big].sum()),
        wf_red_px=int(red.sum()),
        wf_red_px_hit_pct=100 * red_hit,
        wf_px_hit=float(sizes[big & hit].sum()),
        our_components=int(fn),
        our_components_hit=int(fhit.sum()),
    )


def ficha(A: dict) -> dict:
    layers = {L["kind"]: L for L in A["layers"]}
    geo = A.get("georeference")
    reg = next((e for e in A.get("extras", []) if e["name"] == "registration"), None)
    out = dict(
        scale_m=A.get("scale_m"),
        assumed_scale_m=A.get("assumed_scale_m"),
        situada=geo is not None,
        basic_s=A["timings"]["total"],
        registration=reg and {k: reg.get(k) for k in ("status", "reason", "seconds")},
    )
    for kind in ("burned_area", "active_fire", "smoke"):
        L = layers.get(kind)
        if L and L["status"] == "ok":
            out[kind] = dict(area=L["measures"]["area"], by_level=L["measures"].get("by_level"))
            if L.get("fire_perimeter"):  # el perímetro del incendio: la línea limpia, solo en el área quemada
                out[kind]["fire_perimeter"] = L["fire_perimeter"]["length"]
        elif L:
            out[kind] = dict(status=L["status"], reason=L.get("reason"))
    out["warnings"] = [*A.get("warnings", []), *(w for L in A["layers"] for w in L.get("warnings", []))]
    return out


def fmt(v, pct=False, nd=2):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "—"
    return f"{100 * v:.0f} %" if pct else f"{v:.{nd}f}"


def markdown(results: dict) -> str:
    commits = ", ".join(f"{slug} `{r['commit']}`" for slug, r in results["pairs"].items())
    lines = [
        f"Análisis con el código de: {commits}. Generado: {results['when']}.",
        "",
        "| Par | Verdad EMS | IoU | Dice | Precisión | Recall | Nuestra (ha) | EMS (ha) | Error de área | IoU sin ±2 px de borde |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for slug, r in results["pairs"].items():
        for c in r["comparisons"]:
            if not c.get("overlap"):
                lines.append(
                    f"| {slug} | {c['activation']} {'+'.join(c['products'])} | sin solape | | | | | | | |"
                )
                continue
            b = c["burned"]
            lines.append(
                f"| {slug} | {c['activation']} {'+'.join(c['products'])} ({c['note']}) | {fmt(b['iou'])} | "
                f"{fmt(b['dice'])} | {fmt(b['precision'])} | {fmt(b['recall'])} | {b['a_pred_ha']:.0f} | "
                f"{b['a_ref_ha']:.0f} | {b['area_err_pct']:+.1f} % | {fmt(b['iou_sin_2px_de_borde'])} |"
            )
    lines += [
        "",
        "| Par | Verdad EMS | Sin el nivel bajo: IoU / precisión / recall | Solo «probable»: IoU / precisión / recall | "
        "Fuego en el dominio (ha) | % dentro de lo quemado de EMS | Frente EMS a ≤ 40 m | Llamas EMS a ≤ 40 m / 100 m |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for slug, r in results["pairs"].items():
        for c in r["comparisons"]:
            if not c.get("overlap"):
                continue
            high, sin_bajo, fire = c["burned_high"], c["burned_sin_bajo"], c["fire"]
            front = fire["front"].get("completeness", {}).get(40)
            fl, fl100 = fire["flames"].get("40", {}), fire["flames"].get("100", {})
            n = fire["flames"].get("n_ref", 0)
            lines.append(
                f"| {slug} | {'+'.join(c['products'])} | {fmt(sin_bajo['iou'])} / {fmt(sin_bajo['precision'])} / {fmt(sin_bajo['recall'])} | "
                f"{fmt(high['iou'])} / {fmt(high['precision'])} / {fmt(high['recall'])} | "
                f"{fire['ha_in_domain']:.0f} | {fire['pct_inside_ems_burned']:.0f} % | "
                f"{fmt(front, pct=True) if front is not None else 'EMS sin frentes'} ({fire['front'].get('n_ref', 0)} celdas) | "
                f"{(fmt(fl.get('recall'), pct=True) + ' / ' + fmt(fl100.get('recall'), pct=True) + f' de {n}') if n else 'EMS sin llamas'} |"
            )
    wf_rows = [(slug, r["wildfires"]) for slug, r in results["pairs"].items() if r.get("wildfires")]
    if wf_rows:
        lines += [
            "",
            "| Par | Focos de la Wildfires (≥ 3 px) que cogemos a ≤ 3 px | Sus píxeles | Píxeles rojos de la Wildfires a ≤ 3 px "
            "| Trozos nuestros con un foco de la Wildfires |",
            "|---|---|---|---|---|",
        ]
        for slug, w in wf_rows:
            lines.append(
                f"| {slug} | {w['wf_foci_hit']} de {w['wf_foci']} ({100 * w['wf_foci_hit'] / max(1, w['wf_foci']):.0f} %) | "
                f"{100 * w['wf_px_hit'] / max(1, w['wf_px']):.0f} % | {w['wf_red_px_hit_pct']:.0f} % de {w['wf_red_px']} | "
                f"{w['our_components_hit']} de {w['our_components']} |"
            )
    lines += [
        "",
        "| Par | Situada | Escala | Área quemada (imagen entera) | Perímetro del incendio | Fuego activo | Resultado básico | Análisis entero (con extras) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for slug, r in results["pairs"].items():
        card = r["ficha"]
        ba, af = card.get("burned_area", {}), card.get("active_fire", {})
        area = ba.get("area")
        per = ba.get("fire_perimeter")
        fa = af.get("area")
        area_txt = f"{area['value']:.0f} {area['unit']}" if area else "—"
        per_txt = (
            "—"
            if not per
            else (
                f"{per['value'] / 1000:.1f} km" if per["unit"] == "m" else f"{per['value']:.0f} {per['unit']}"
            )
        )
        fire_txt = f"{fa['value']:.1f} {fa['unit']}" if fa else "—"
        lines.append(
            f"| {slug} | {'sí' if card['situada'] else 'no'} | {fmt(card['scale_m'])} m/px | {area_txt} | {per_txt} | "
            f"{fire_txt} | {card['basic_s']:.1f} s | {fmt(r['analyze_s'], nd=1)} s |"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--out", default="/tmp/defensa-cifras")
    p.add_argument("--pares", default=",".join(REFERENCES))
    p.add_argument("--reusar", action="store_true")
    args = p.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    pairs = {q["slug"]: q for q in json.loads((RETO / "par-oficial.json").read_text())}
    results = dict(when=time.strftime("%Y-%m-%d %H:%M"), pairs={})
    for slug in args.pares.split(","):
        print(f"== {slug}", flush=True)
        A, seconds = analyze(pairs[slug], out, args.reusar)
        r = dict(commit=A["commit"], ficha=ficha(A), analyze_s=seconds, comparisons=[])
        if A.get("georeference"):
            pair = pairs[slug]
            scene = load(
                [InputFile(Path(f).name, (RETO / f).read_bytes()) for f in (pair["true_color"], pair["swir"])]
            )
            valid = np.asarray(scene.valid, bool)
            r["wildfires"] = wildfires(A, pair)
            for activation, products, note in REFERENCES[slug]:
                c = compare(A, valid, activation, products)
                c.update(activation=activation, products=products, note=note)
                r["comparisons"].append(c)
                if c.get("overlap"):
                    b = c["burned"]
                    print(
                        f"   {activation} {'+'.join(products)}: IoU {b['iou']:.3f} Dice {b['dice']:.3f} "
                        f"precisión {b['precision']:.3f} recall {b['recall']:.3f} error {b['area_err_pct']:+.1f} %",
                        flush=True,
                    )
        else:
            print("   sin georreferencia: no se compara con EMS")
        results["pairs"][slug] = r
    (out / "cifras.json").write_text(json.dumps(results, indent=1, default=float, ensure_ascii=False))
    (out / "cifras.md").write_text(markdown(results))
    print(markdown(results))


if __name__ == "__main__":
    main()
