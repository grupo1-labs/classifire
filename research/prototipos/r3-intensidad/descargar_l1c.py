# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "rasterio>=1.4", "pystac-client>=0.8"]
# ///
"""R03: descarga el L1C (reflectancia en el techo de la atmósfera) de escenas L2A que ya
tenemos, recortado a su misma malla de 20 m, con lo necesario para pasar a radiancia y
saber qué píxeles saturó el sensor.

Uso (desde la raíz del repo):
    uv run research/prototipos/r3-intensidad/descargar_l1c.py \\
        data/external/sentinel2/sierra-oeste-2026/2026-07-24_S2C \\
        data/external/sentinel2/sierra-oeste-2026/2026-07-26_S2B \\
        data/external/sentinel2/sierra-oeste-2026/2026-07-26_S2A

Por cada escena L2A crea data/external/sentinel2-l1c/<zona>/<fecha>_<sat>/ con:
    l1c.tif         DN de B8A, B11 y B12 (ρ_TOA = DN·1e-4 − 0,1), uint16, 0 = sin dato
    saturados.tif   capa 8 de MSK_QUALIT ("saturado en L1A") de B8A, B11 y B12, uint8
    metadatos.json  hora, ángulos medios de sol y vista, E0, U, ganancias y respuesta espectral

Solo baja la tesela 30TUK, donde cae todo el fuego (~105 MB por escena, ~10 s). Earth
Search apunta a s3://sentinel-s2-l1c, que hoy se lee por HTTPS sin cuenta.
"""

import json
import re
import sys
import tempfile
import urllib.request
from pathlib import Path

import numpy as np
import rasterio
from pystac_client import Client
from rasterio.windows import from_bounds

STAC = "https://earth-search.aws.element84.com/v1"
TESELA = "MGRS-30TUK"
BANDAS = {"B8A": "8", "B11": "11", "B12": "12"}  # nombre -> bandId del XML (B8A es el 8)
ASSETS = {"B8A": "nir08", "B11": "swir16", "B12": "swir22"}
CAPA_SATURADO = 8  # MSK_QUALIT: QT_SATURATED_PIXELS_L1A (comprobado: marca los DN más altos)


def https(href):
    return href.replace("s3://sentinel-s2-l1c/", "https://sentinel-s2-l1c.s3.amazonaws.com/")


def bajar(url, destino):
    urllib.request.urlretrieve(url, destino)
    return destino


def item_l1c(escena):
    """El item L1C de la misma fecha, satélite y tesela que la escena L2A."""
    fecha, sat = escena.name.split("_")
    plataforma = "sentinel-" + sat[1:].lower()
    items = Client.open(STAC).search(collections=["sentinel-2-l1c"], datetime=fecha,
                                      query={"grid:code": {"eq": TESELA}}).item_collection()
    elegidos = [it for it in items if it.properties["platform"] == plataforma]
    assert len(elegidos) == 1, f"{escena.name}: {len(elegidos)} items L1C de {plataforma} en {TESELA}"
    return elegidos[0]


def metadatos(xml_tesela, xml_producto):
    t, p = xml_tesela.read_text(), xml_producto.read_text()
    num = lambda patron, texto: float(re.search(patron, texto, re.S).group(1))  # noqa: E731
    sol = re.search(r"<Mean_Sun_Angle>(.*?)</Mean_Sun_Angle>", t, re.S).group(1)
    md = {
        "hora_utc": re.search(r"<SENSING_TIME[^>]*>([^<]+)<", t).group(1),
        "linea_base": re.search(r"<PROCESSING_BASELINE>([^<]+)<", p).group(1),
        "sol_cenit": num(r"<ZENITH_ANGLE[^>]*>([^<]+)<", sol),
        "sol_acimut": num(r"<AZIMUTH_ANGLE[^>]*>([^<]+)<", sol),
        "U": num(r"<U>([^<]+)</U>", p),
        "cuantificacion": num(r"<QUANTIFICATION_VALUE[^>]*>([^<]+)<", p),
        "bandas": {},
    }
    for nombre, bid in BANDAS.items():
        vista = re.search(rf'<Mean_Viewing_Incidence_Angle bandId="{bid}">(.*?)</Mean_Viewing', t, re.S).group(1)
        srf = re.search(rf'<Spectral_Information bandId="{bid}"[^>]*>(.*?)</Spectral_Information>', p, re.S).group(1)
        md["bandas"][nombre] = {
            "E0": num(rf'<SOLAR_IRRADIANCE bandId="{bid}"[^>]*>([^<]+)<', p),
            "ganancia": num(rf'<PHYSICAL_GAINS bandId="{bid}"[^>]*>([^<]+)<', p),
            "offset": num(rf'<RADIO_ADD_OFFSET band_id="{bid}">([^<]+)<', p),
            "vista_cenit": num(r"<ZENITH_ANGLE[^>]*>([^<]+)<", vista),
            "vista_acimut": num(r"<AZIMUTH_ANGLE[^>]*>([^<]+)<", vista),
            "srf_nm": [num(r"<MIN[^>]*>([^<]+)<", srf), num(r"<MAX[^>]*>([^<]+)<", srf),
                       num(r"<STEP[^>]*>([^<]+)<", srf)],
            "srf": [float(v) for v in re.search(r"<VALUES>([^<]+)<", srf).group(1).split()],
        }
    return md


def recortar(ruta, malla, banda=1):
    """Lee la ventana de la malla L2A. Las dos mallas son de 20 m alineadas: el desfase es entero."""
    with rasterio.open(ruta) as src:
        assert src.crs == malla.crs and src.res == malla.res, f"{ruta.name}: otra malla"
        v = from_bounds(*malla.bounds, transform=src.transform)
        assert abs(v.col_off - round(v.col_off)) < 1e-6 and abs(v.row_off - round(v.row_off)) < 1e-6
        v = v.round_offsets().round_lengths()
        return src.read(banda, window=v, boundless=True, fill_value=0)


def descargar(escena, salida):
    item = item_l1c(escena)
    base = https(item.assets["swir22"].href).rsplit("/", 1)[0]
    with rasterio.open(escena / "bandas.tif") as malla, tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        info = json.loads(urllib.request.urlopen(f"{base}/productInfo.json").read())
        raiz = base.split("/tiles/")[0]
        xml_t = bajar(https(item.assets["granule_metadata"].href), tmp / "tesela.xml")
        xml_p = bajar(f"{raiz}/{info['path']}/metadata.xml", tmp / "producto.xml")
        dn, sat = [], []
        for nombre, asset in ASSETS.items():
            dn.append(recortar(bajar(https(item.assets[asset].href), tmp / f"{nombre}.jp2"), malla))
            q = bajar(f"{base}/qi/QUALIT_{nombre}.jp2", tmp / f"QUALIT_{nombre}.jp2")
            sat.append(recortar(q, malla, CAPA_SATURADO))
        md = metadatos(xml_t, xml_p)
        md.update(item=item.id, producto=info["name"], tesela=TESELA, l2a=str(escena))
        perfil = dict(driver="GTiff", width=malla.width, height=malla.height, crs=malla.crs,
                      transform=malla.transform, compress="deflate", tiled=True)

    salida.mkdir(parents=True, exist_ok=True)
    for archivo, capas, tipo in (("l1c.tif", dn, "uint16"), ("saturados.tif", sat, "uint8")):
        with rasterio.open(salida / archivo, "w", **perfil, count=3, dtype=tipo,
                           nodata=0 if tipo == "uint16" else None) as dst:
            for i, (capa, nombre) in enumerate(zip(capas, ASSETS), start=1):
                dst.write(capa.astype(tipo), i)
                dst.set_band_description(i, nombre)
    (salida / "metadatos.json").write_text(json.dumps(md, indent=1, ensure_ascii=False))
    n_sat = {n: int(s.sum()) for n, s in zip(ASSETS, sat)}
    print(f"{escena.name}: {item.id} -> {salida} · saturados {n_sat}")


def main():
    for escena in map(Path, sys.argv[1:]):
        zona = escena.parent.name
        descargar(escena, Path("data/external/sentinel2-l1c") / zona / escena.name)


if __name__ == "__main__":
    main()
