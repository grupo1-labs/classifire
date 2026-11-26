"""¿Cuánto de lo que quita `orilla_de_agua` cae bajo el humo, y qué cambia sin la prueba de «claro» (que el
humo engaña) o con «claro» solo fuera del humo de la propia imagen (residuo azul de R06, el detector `smoke`)?"""
import json
import sys

import comun
import medir
import numpy as np

res = {}
for arg in sys.argv[1:]:
    fecha, entrada = arg.split(":")
    c = comun.cargar(fecha, entrada)
    real, fp, wc = comun.verdad_cache(c)
    base = comun.cadena(c.scene, c.fire)
    ha = lambda m: round(float(m.sum() * c.px_ha), 1)  # noqa: E731
    r = {}
    for nombre, kw in (("orilla_de_agua", {}), ("sin_claro", {"claro": np.inf})):
        q = comun.cadena(c.scene, c.fire, **medir.ganchos_orilla_de_agua(**kw))
        quita = base & ~q
        r[nombre] = {"quita_ha": ha(quita), "real_perdido_ha": ha(quita & real),
                     "real_perdido_bajo_humo_ha": ha(quita & real & c.smoke),
                     "orilla_falsa_quitada_ha": ha(quita & ~real), "bajo_humo_ha": ha(quita & c.smoke)}
    res[arg] = r
    print(arg, json.dumps(r), flush=True)
(comun.AQUI / "humo_claro.json").write_text(json.dumps(res, indent=1))
