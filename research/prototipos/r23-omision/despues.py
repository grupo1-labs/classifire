"""¿Lo que falta era quemado de verdad? Mira lo que falta frente a EMS el 24 y el 26 jul en las bandas en bruto
de tres fechas posteriores (29 jul, 2 y 8 ago, ya sin humo; el incendio se estabilizó el 30 jul), por causa de
`reparto.py`. Cada fecha cubre una parte distinta: las cifras solo cuentan los píxeles con dato en las dos.

Si la fecha posterior tiene NBR < −0,1 (o dNBR ≥ 0,1 frente al 16 jul), EMS acertaba y la omisión es nuestra; si no, EMS
metía en el perímetro algo que no llegó a quemarse (o se recuperó, cosa rara en una semana). Solo diagnóstico.

Uso: uv run --project backend python -W ignore research/prototipos/r23-omision/despues.py
Escribe despues.json junto al script.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import comun
import reparto

AQUI = Path(__file__).parent
POSTERIORES = ("sierra-oeste-2026/2026-07-29_S2B", "sierra-oeste-2026/2026-08-02_S2A", "sierra-oeste-2026/2026-08-08_S2B")


def main():
    res = {}
    for fecha in comun.EN_MUESTRA:
        formato = "png-lineal"
        c, v = comun.caso(fecha, formato), comun.verdad(fecha, formato)
        dn, _ = comun.dnbr(fecha, formato)
        fn0, out0, _ = reparto.causas(c, v, dn, comun.cos_i(fecha, formato))
        for posterior in POSTERIORES:
            res.setdefault(fecha, {})[posterior.split("/")[1]] = una(c, v, fn0, out0, fecha, posterior)
            print(fecha, posterior, json.dumps(res[fecha][posterior.split("/")[1]], ensure_ascii=False), flush=True)
        comun.pide_memoria()
    (AQUI / "despues.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))


def una(c, v, fn, out, fecha, posterior):
    """Lo que falta (por causa), lo que sobra y la tasa base de fuera de EMS, frente a una fecha posterior."""
    post, T, crs = comun._bandas(posterior)
    pre, _, _ = comun._bandas(comun.FECHAS[fecha].previa)
    n_post = comun.a_malla(comun.nd(post["B8A"], post["B12"]), T, crs, c.malla)
    n_pre = comun.a_malla(comun.nd(pre["B8A"], pre["B12"]), T, crs, c.malla)
    # Solo los píxeles con dato en las dos fechas: sin dato, el NBR sale 0 y el dNBR, falso
    con_dato = (post["B8A"] > 0) & (post["B12"] > 0) & (pre["B8A"] > 0) & (pre["B12"] > 0)
    ok = comun.a_malla(con_dato, T, crs, c.malla) > 0.999
    dn = n_pre - n_post
    ha = c.ha

    def cifras(m):
        return {"ha": round(float(m.sum() * ha), 1),
                "nbr_posterior_lt_-0,1_pct": round(float((n_post[m] < -0.1).mean() * 100), 1),
                "dnbr_ge_0,1_pct": round(float((dn[m] >= 0.1).mean() * 100), 1),
                "dnbr_ge_0,27_pct": round(float((dn[m] >= 0.27).mean() * 100), 1)}

    fila = {"lo_que_falta_sin_dato_ha": round(float((fn & ~ok).sum() * ha), 1)}
    for k, m in list(out.items()) + [("total", fn)]:
        if (m & ok).any():
            fila[k] = cifras(m & ok)
    fila["fp_dominio"] = cifras(c.quemado & v.dominio & ~v.ref & ok)  # lo que sobra: ¿se quemó después?
    fila["fuera_de_ems_sin_marcar"] = cifras(v.fuera & ~c.quemado & ok)  # tasa base: la sequía del verano
    return fila


if __name__ == "__main__":
    main()
