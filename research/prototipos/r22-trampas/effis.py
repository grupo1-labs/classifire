"""Los incendios de EFFIS (área quemada cartografiada, `modis.ba.poly`) en el recuadro de cada sitio.

Sirve para comprobar que el sitio no ardía en la fecha de su escena y para nombrar las cicatrices que
pueda ver el detector. Guarda data/external/r22-trampas/effis.json: por sitio, la lista de incendios
(fecha, ha, municipio y polígono en lon/lat).

Uso: python3 research/prototipos/r22-trampas/effis.py
"""
import json
import re
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from sitios import SITIOS, bbox  # noqa: E402

WFS = ("https://maps.effis.emergency.copernicus.eu/effis?service=WFS&version=1.1.0&request=GetFeature"
       "&typename=ms:modis.ba.poly&bbox={s},{o},{n},{e},EPSG:4326")
SALIDA = Path("data/external/r22-trampas/effis.json")


def incendios(caja):
    o, s, e, n = caja
    xml = urllib.request.urlopen(WFS.format(o=o, s=s, e=e, n=n), timeout=180).read().decode()
    out = []
    for f in re.findall(r"<gml:featureMember>(.*?)</gml:featureMember>", xml, re.S):
        campo = lambda k: (re.search(rf"<ms:{k}>(.*?)</ms:{k}>", f) or [None, None])[1]  # noqa: E731
        anillos = []
        for pos in re.findall(r"<gml:exterior>.*?<gml:posList[^>]*>(.*?)</gml:posList>", f, re.S):
            v = list(map(float, pos.split()))
            anillos.append([[v[i + 1], v[i]] for i in range(0, len(v), 2)])  # lat lon -> lon lat
        out.append(dict(fecha=campo("FIREDATE")[:10], final=(campo("FINALDATE") or "")[:10],
                        ha=float(campo("AREA_HA")), municipio=campo("COMMUNE"), anillos=anillos))
    return out


if __name__ == "__main__":
    res = json.loads(SALIDA.read_text()) if SALIDA.exists() else {}
    for sitio in SITIOS:
        if sitio in res:
            continue
        try:
            res[sitio] = incendios(bbox(sitio))
        except Exception as exc:  # noqa: BLE001
            print(sitio, "falla", exc)
            continue
        recientes = [(i["fecha"], i["ha"], i["municipio"]) for i in res[sitio] if i["fecha"] >= "2025"]
        print(sitio, len(res[sitio]), "incendios; desde 2025:", recientes)
        SALIDA.write_text(json.dumps(res))
