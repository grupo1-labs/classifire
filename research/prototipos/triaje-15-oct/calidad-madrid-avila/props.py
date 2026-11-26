import json
for v in ["none", "all"]:
    a = json.load(open(f"/tmp/triaje-15-oct/analisis/madrid-avila-{v}/analysis.json"))
    for L in a["layers"]:
        fc = L["contours"]["pixel"]
        for f in fc["features"]:
            g = f["geometry"]
            npoly = len(g["coordinates"]) if g["type"] == "MultiPolygon" else 1
            nverts = sum(len(r) for p in g["coordinates"] for r in p) if g["type"]=="MultiPolygon" else sum(len(r) for r in g["coordinates"])
            print(v, L["kind"], g["type"], f["properties"], "polys", npoly, "verts", nverts)
