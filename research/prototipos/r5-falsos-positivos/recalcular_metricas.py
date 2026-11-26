# /// script
# dependencies = ["numpy", "rasterio>=1.4", "shapely>=2", "pyproj", "scipy", "pillow>=10"]
# ///
"""R15: actualiza solo métricas de fuego afectadas por R09, sin repetir catálogos ni tiempos.

Regenera las máscaras de cada variante y coteja sus métricas con la versión 96182be.
Las métricas de cada fila deben coincidir con una medida reproducida; sus etiquetas auxiliares se conservan.
Las diferencias y resúmenes se vuelven a derivar. Aborta si queda una fila sin reproducir.

    uv run research/prototipos/r5-falsos-positivos/recalcular_metricas.py
"""
import gc
import argparse
import hashlib
import json
import subprocess
import time
from pathlib import Path
from types import ModuleType, SimpleNamespace

import numpy as np
from scipy.spatial import cKDTree

import comun
import contexto as reglas
import exportacion_real as exportacion
import fuego
import humo
import cadena
import robustez

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[2]
VERSION = "96182be"
ANTERIOR = ModuleType("r09_anterior")
exec(subprocess.check_output(["git", "show", f"{VERSION}:research/prototipos/r5-falsos-positivos/r09_ref.py"],
                             cwd=RAIZ, text=True), ANTERIOR.__dict__)
REGISTROS = []
VISTAS = set()
CAMBIOS = []
REGISTRO = None


def registrar(c, mascara, evaluar, verdad, clave):
    huella = (clave, hashlib.sha256(np.packbits(mascara).tobytes()).hexdigest())
    if huella in VISTAS:
        return
    VISTAS.add(huella)
    nueva = evaluar(mascara)["fuego"]
    h = ANTERIOR.hotspot_metrics(mascara, verdad)
    # El EDT anterior mide centros; consultar sus mismos centros con KDTree evita dos rásteres de distancia.
    predichos = np.argwhere(mascara & verdad['domain'])
    frente = np.argwhere(verdad['front'])
    distancias = (np.maximum(cKDTree(predichos).query(frente)[0] * verdad['px_m'] - verdad['px_m']/2, 0)
                  if len(predichos) else np.full(len(frente), np.inf))
    vieja = nueva | {"llamas_40m": f"{sum(d <= 40 for d in h.get('dist_m', []))}/{h['n_ref']}",
                     "frente_40m": round(float(np.mean(distancias <= 40)), 3),
                     "media_ems_a_nosotros_m": round(float(distancias.mean()), 1)}
    REGISTROS.append((vieja, nueva))
    if REGISTRO is not None:
        with REGISTRO.open('a') as archivo:
            archivo.write(json.dumps([huella, vieja, nueva]) + '\n')
    if vieja != nueva:
        CAMBIOS.append((clave, {k: [vieja[k], nueva[k]] for k in vieja if vieja[k] != nueva[k]}))


def variantes(c, evaluar, verdad, clave, familias=True):
    def guardar(m):
        registrar(c, m, evaluar, verdad, clave)
    guardar(c.fuego)
    if familias:
        for modulo in (fuego, humo, reglas):
            for paso in modulo.FILTROS:
                if paso["aplica"] != "fuego" or ("bandas" in paso["necesita"] and c.entrada != "bandas"):
                    continue
                mascara = paso["f"](c)
                guardar((mascara if paso.get("sustituye") else c.fuego & ~mascara) & c.valid)
    entrada = 'png' if hasattr(c, 'descarga') else c.entrada
    combinaciones = {tuple(cad["fuego"]) for cad in cadena.CADENAS.values() if entrada in cad["entradas"]}
    combinaciones |= {tuple(cad["fuego"]) for _, cad in cadena.ALTERNATIVAS.values() if entrada in cad["entradas"]}
    if not combinaciones:  # los casos tienen nombres propios; todos se prueban con E1
        combinaciones = {tuple(cadena.CADENAS[1]["fuego"])}
    for nombres in sorted(combinaciones):
        pasos = [cadena.PASOS[n] for n in nombres]
        for excluido in [None] + list(nombres):
            x = c
            for paso in pasos:
                if paso["nombre"] != excluido:
                    x = robustez._aplicar(x, paso, cadena.mascara_paso(x, paso))
                    guardar(x.fuego)  # incluye prefijos para la zona gris
        # Las variaciones de umbrales de quemado no alteran el fuego; basta variar sus pasos de fuego.
        for indice, paso in enumerate(pasos):
            funcion, parametros = robustez.PARAMETROS.get(paso["nombre"], (None, {}))
            for parametro, (nominal, _) in parametros.items():
                for factor in robustez.FACTORES:
                    x = c
                    for j, otro in enumerate(pasos):
                        mascara = cadena.mascara_paso(x, otro, funcion, **{parametro: round(nominal * factor, 6)}) \
                            if indice == j else cadena.mascara_paso(x, otro)
                        x = robustez._aplicar(x, otro, mascara)
                    guardar(x.fuego)
    for px in (20, 60, 85667 / max(c.shape)):
        x = robustez.con_escala(c, px)
        for paso in cadena.lista(cadena.CADENAS[1]):
            if paso["aplica"] == "fuego":
                x = robustez._aplicar(x, paso, cadena.mascara_paso(x, paso))
        guardar(x.fuego)


def eventos():
    for ev in comun.EVENTOS:
        for entrada in cadena.TODAS:
            c = comun.contexto(ev, entrada)
            evaluar = lambda f: comun.evaluar(ev, fuego=f, k=c.k)
            variantes(c, evaluar, comun.verdad(ev, c.k), f"{ev} {entrada}")
            print(f"Reproducido {ev} {entrada}: {len(REGISTROS)} máscaras", flush=True)
            comun.contexto.cache_clear()
        cadena._vaciar()
        gc.collect()


def exportaciones():
    for par in exportacion.PARES | exportacion.SIMULADOS:
        c = exportacion.contexto_exportacion(par)
        evaluar = lambda f: exportacion.evaluar_en(c, fuego=f)
        t = exportacion.referencia(c.descarga).t
        variantes(c, evaluar, t, par, familias=False)
        for paso in exportacion.filtros_familias() + exportacion.FILTROS_SUPERPOSICION:
            if paso['aplica'] == 'fuego':
                m = paso['f'](c)
                registrar(c, m & c.valid if paso.get('sustituye') else c.fuego & ~m, evaluar, t, par)
        if par in ('basica_png', 'basica_jpg'):
            superpuesta = exportacion.superposicion_utm(c)
            limpio = SimpleNamespace(**vars(c) | {'quemado': c.quemado & ~superpuesta,
                                                  'fuego': c.fuego & ~superpuesta})
            for paso in exportacion.filtros_familias():
                if paso['aplica'] == 'fuego':
                    m = paso['f'](limpio)
                    mascara = m & c.valid if paso.get('sustituye') else limpio.fuego & ~m
                    registrar(c, mascara, evaluar, t, par)
        print(f"Reproducida {par}: {len(REGISTROS)} máscaras", flush=True)
        exportacion.contexto_exportacion.cache_clear()
    cadena._vaciar()


def casos():
    guardado = json.loads((AQUI / "resultados_robustez.json").read_text())["casos"]["fechas"]
    for ev, nombres in guardado.items():
        for nombre, lecturas in nombres.items():
            for lectura in lecturas:
                d = robustez.CARPETAS[ev] / nombre
                c, _ = robustez.leer_caso(d, ev, lectura)
                clave = f"{ev} {nombre} {lectura}"
                r = robustez.referencia_caso(d, c)
                robustez._REFERENCIAS[clave] = r
                evaluar = lambda f: exportacion.evaluar_en(SimpleNamespace(descarga=clave), fuego=f)
                variantes(c, evaluar, r.t, clave, familias=False)
                robustez._REFERENCIAS.pop(clave)
                print(f"Reproducido {clave}: {len(REGISTROS)} máscaras", flush=True)
            robustez._VERDAD.clear()
        cadena._vaciar()


def sustituir(nodo, ruta, pendientes):
    if isinstance(nodo, list):
        for i, valor in enumerate(nodo):
            sustituir(valor, ruta + [str(i)], pendientes)
    elif isinstance(nodo, dict):
        if "llamas_40m" in nodo and "px" in nodo:
            candidatos = [nueva for vieja, nueva in REGISTROS
                          if all(vieja[k] == nodo[k] for k in nodo.keys() & vieja.keys())]
            # La segunda ejecución acepta las filas ya actualizadas.
            candidatos += [nueva for _, nueva in REGISTROS
                           if all(nueva[k] == nodo[k] for k in nodo.keys() & nueva.keys())]
            posibles = {json.dumps({k: nueva[k] for k in nodo.keys() & nueva.keys()}, sort_keys=True)
                        for nueva in candidatos}
            if len(posibles) != 1:
                pendientes.append(("/".join(ruta), nodo, len(posibles)))
            else:
                nodo.update(json.loads(posibles.pop()))
        else:
            for k, valor in nodo.items():
                sustituir(valor, ruta + [k], pendientes)


def actualizar():
    archivos = {p: json.loads(p.read_text()) for p in AQUI.glob('*.json') if p.name != 'resultados_media3.json'}
    pendientes = []
    for p, datos in archivos.items():
        sustituir(datos, [p.name], pendientes)
    if pendientes:
        print(json.dumps(pendientes[:30], ensure_ascii=False, indent=1))
        raise AssertionError(f"{len(pendientes)} filas sin reproducir o ambiguas; no se escribe ningún JSON")
    # En la malla nativa no cambian los aciertos de frentes/llamas a 40 m: solo la distancia media.
    # Los casos reescalados se contrastan con su control, usando ahora las distancias exactas.
    r = archivos[AQUI / "resultados_robustez.json"]
    for ev, nombres in r["casos"]["fechas"].items():
        control = nombres["cb-por-defecto"]["por_defecto"]
        for lecturas in nombres.values():
            for fila in lecturas.values():
                fila["menos_control"] = {k: cadena.diferencia(fila[k], control[k])
                                         for k in ("ingenuo",) + robustez.FILAS}
    robustez.resumenes(r)
    c = archivos[AQUI / "resultados_cadena.json"]
    c['criterio'] = cadena.CRITERIO
    for numero, definicion in cadena.CADENAS.items():
        c['cadenas'][str(numero)]['por_que'] = definicion['por_que']
    c["dos_filas"] = cadena.resumen_dos_filas(c)
    c["semilla_por_formato"] = cadena.resumen_semilla(c)
    for p, datos in archivos.items():
        texto = json.dumps(datos, indent=1, ensure_ascii=False)
        if json.loads(p.read_text()) != datos:
            p.write_text(texto)
            print("Actualizado", p.name, flush=True)
    print("Cambios de geometría:", json.dumps(CAMBIOS, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    opciones = argparse.ArgumentParser(description=__doc__)
    opciones.add_argument('--registro', type=Path, help='Registro reanudable de las máscaras ya medidas')
    opciones.add_argument('--fases', nargs='+', choices=('eventos', 'exportaciones', 'casos'),
                          default=['eventos', 'exportaciones', 'casos'], help='Fases que se vuelven a medir')
    argumentos = opciones.parse_args()
    REGISTRO = argumentos.registro
    if REGISTRO is not None and REGISTRO.exists():
        for linea in REGISTRO.read_text().splitlines():
            huella, vieja, nueva = json.loads(linea)
            VISTAS.add(tuple(huella))
            REGISTROS.append((vieja, nueva))
            if vieja != nueva:
                CAMBIOS.append((huella[0], {k: [vieja[k], nueva[k]] for k in vieja if vieja[k] != nueva[k]}))
    inicio = time.perf_counter()
    for fase in argumentos.fases:
        {'eventos': eventos, 'exportaciones': exportaciones, 'casos': casos}[fase]()
    actualizar()
    print(f"Tiempo: {time.perf_counter() - inicio:.2f} s")
