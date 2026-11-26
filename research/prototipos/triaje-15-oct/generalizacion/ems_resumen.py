"""Resumen de las delineaciones EMS: área, perímetro y caja del observedEventA y observedEventP (llamas)."""
import json, sys
from pathlib import Path
import numpy as np
from shapely.geometry import shape
from shapely.ops import unary_union, transform as shp_transform
from pyproj import Transformer

for carpeta in sys.argv[1:]:
    for f in sorted(Path(carpeta).glob("*/*observedEvent[AP]_v*.json")):
        fc = json.loads(f.read_text())
        geoms = [shape(ft["geometry"]) for ft in fc["features"]]
        if not geoms:
            print(f.parent.name, f.name, "vacío"); continue
        u = unary_union(geoms)
        lon, lat = u.centroid.x, u.centroid.y
        zone = int((lon + 180) // 6) + 1
        tr = Transformer.from_crs("EPSG:4326", f"EPSG:{32600+zone}", always_xy=True).transform
        um = shp_transform(tr, u)
        props = fc["features"][0].get("properties", {})
        keys = {k: v for k, v in props.items() if k.lower() in ("event_type", "obj_desc", "notation", "det_method", "dmg_src_id", "source_nam", "or_src_id")}
        print(f"{f.parent.name:14s} {f.name.split('_')[-2]:15s} n={len(geoms):4d} area={um.area/1e4:9.1f} ha perim={um.length/1e3:7.1f} km "
              f"bbox=({u.bounds[0]:.4f},{u.bounds[1]:.4f},{u.bounds[2]:.4f},{u.bounds[3]:.4f}) "
              f"tam={(um.bounds[2]-um.bounds[0])/1e3:.1f}x{(um.bounds[3]-um.bounds[1])/1e3:.1f} km {keys}")
