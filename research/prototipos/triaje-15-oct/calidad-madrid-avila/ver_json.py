import json, sys
for v in ["none", "all"]:
    a = json.load(open(f"/tmp/triaje-15-oct/analisis/madrid-avila-{v}/analysis.json"))
    print("=====", v)
    print("top keys:", list(a.keys()))
    for k in a:
        if k not in ("layers",):
            s = json.dumps(a[k], ensure_ascii=False)
            print(f"  {k}: {s[:1500]}")
    for L in a["layers"]:
        print("--- layer", {k: (v2 if not isinstance(v2,(dict,list)) else type(v2).__name__) for k, v2 in L.items()})
        m = L.get("measures")
        if m:
            mm = {k: v2 for k, v2 in m.items() if k != "components"}
            print("   measures:", json.dumps(mm, ensure_ascii=False)[:1500])
            comps = m.get("components") or []
            print("   n components:", len(comps))
            for c in comps[:5]:
                print("     ", json.dumps(c, ensure_ascii=False)[:400])
        c = L.get("contours", {})
        for kk in c:
            fc = c[kk]
            if fc:
                print("   contours", kk, "n features", len(fc["features"]), [f["properties"].get("level") for f in fc["features"]])
        for kk in L:
            if kk not in ("contours", "measures"):
                print("   ", kk, json.dumps(L[kk], ensure_ascii=False)[:800])
