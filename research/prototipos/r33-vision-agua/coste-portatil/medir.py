"""R33 · coste de SAM 2.1 tiny en el PORTÁTIL (la máquina de la demo). Importa modelos/inferir.py sin tocarlo.

Uso, desde backend/ con el venv del portátil (un proceso pesado a la vez):
    V=../data/external/r33-vision/venv-portatil/bin/python
    M=../research/prototipos/r33-vision-agua/coste-portatil/medir.py
    $V $M carga                                # carga del modelo: en frío (sin caché de páginas) y en caliente
    $V $M una sierra 8 sam2 [--reps 3]         # caso ∈ sierra|madrid|niebla, hilos, estrategia ∈ sam2|ventanas
    $V $M todo                                  # todo lo anterior, en serie, a tiempos.jsonl
    $V $M resumen                               # tiempos.json (medianas) desde tiempos.jsonl

«sam2» = la candidata de candidatas.py: I.inferir con lado_max = LADO (1288) y los hilos dados.
«ventanas» = SAM solo sobre las masas de agua (de las 12 que siembra «sam2») cuyo recorte toca una tesela de 256 px
donde F1 marca algo a ≤ 3 px de agua oscura (I.teselas_junto, la regla de humo.py ventanas). F1 sale de los
detectores de la app; su coste se apunta aparte (en el producto ya está hecho).
"""
import argparse
import hashlib
import json
import os
import resource
import statistics
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
MOD = AQUI.parent / "modelos"
sys.path[:0] = [str(MOD)]
import inferir as I  # noqa: E402
import candidatas as C  # noqa: E402

REPO = I.REPO
EXT = REPO / "data/external/r33-vision"
I.PESOS = EXT / "pesos-portatil"  # los pesos bajados aquí de Hugging Face (misma revisión que el minipc)
SALIDA = AQUI / "tiempos.jsonl"
# el candado que comparten los agentes del portátil para los procesos pesados: uno a la vez
CANDADO = ["flock", "-x", str(REPO / "data/external/apoyo/locks/pesado.lock")]


def _cmd(*args):
    """Un subproceso de este script, con el candado salvo si el padre ya lo tiene (R33_CON_CANDADO=1)."""
    return ([] if os.environ.get("R33_CON_CANDADO") else CANDADO) + [sys.executable, __file__, *args]


def _con_candado(*args):
    """Un grupo de medidas bajo una sola toma del candado (flock no hace cola: menos tomas, menos espera)."""
    subprocess.run(CANDADO + [sys.executable, __file__, *args], env=os.environ | {"R33_CON_CANDADO": "1"}, check=True)
CASOS = {"sierra": REPO / "data/external/casos/sierra-oeste-2026-07-16/cb-por-defecto-jpg",
         "madrid": REPO / "data/reto/madrid-avila", "niebla": REPO / "data/reto/niebla-huelva"}

_par_original = I._par


def _par(carpeta):
    """Los pares oficiales traen los nombres de Copernicus Browser; los casos, true_color/swir."""
    carpeta = Path(carpeta)
    tc = sorted(carpeta.glob("*True_color.jpg"))
    return (tc[0], sorted(carpeta.glob("*SWIR.jpg"))[0]) if tc else _par_original(carpeta)


I._par = _par  # shortcut: solo cambia de dónde salen los nombres de archivo; la lectura sigue siendo la de la app


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def huellas():
    return {"inferir.py": sha(MOD / "inferir.py"), "candidatas.py": sha(MOD / "candidatas.py"),
            "model.safetensors": "48c14467e5cf9e51870511feb72c89688e82dd74523142c0538b663e193ac2a7"}


def uptime():
    return subprocess.run(["uptime"], capture_output=True, text=True).stdout.strip()


def rss_gb():
    for linea in Path("/proc/self/status").read_text().splitlines():
        if linea.startswith("VmRSS"):
            return round(int(linea.split()[1]) / 2**20, 2)


def pico_gb():
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20, 2)


def cargar_sam():
    """Lo mismo que hace _sam2 la primera vez (import + from_pretrained), cronometrado."""
    t = time.perf_counter()
    import torch  # noqa: F401
    from transformers import Sam2Model, Sam2Processor
    t_imp = time.perf_counter() - t
    r = I.PESOS / "sam2.1-hiera-tiny"
    t = time.perf_counter()
    I._MODELOS["sam2"] = (Sam2Processor.from_pretrained(r), Sam2Model.from_pretrained(r).eval())
    return round(t_imp, 2), round(time.perf_counter() - t, 2)


def apuntar(fila):
    fila |= dict(cuando=time.strftime("%H:%M:%S"), uptime=uptime(), huellas=huellas())
    print(json.dumps(fila, ensure_ascii=False), flush=True)
    with SALIDA.open("a") as fh:
        fh.write(json.dumps(fila, ensure_ascii=False) + "\n")


# ------------------------------------------------------------------ la carga del modelo

def _expulsar(raiz):
    """Saca de la caché de páginas los archivos de raiz (posix_fadvise DONTNEED; sin root): lectura en frío del disco."""
    for p in Path(raiz).rglob("*"):
        if p.is_file() and not p.is_symlink():
            try:
                fd = os.open(p, os.O_RDONLY)
                os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
                os.close(fd)
            except OSError:
                pass


def carga_hija(frio):
    if frio:  # dentro del candado, justo antes de importar
        _expulsar(EXT / "venv-portatil")
        _expulsar(EXT / "pesos-portatil")
    t = time.perf_counter()
    imp, desde = cargar_sam()
    total = round(time.perf_counter() - t, 2)
    imp2, desde2 = cargar_sam()  # en caliente: otra vez en el mismo proceso
    print(json.dumps(dict(frio=frio, import_s=imp, from_pretrained_s=desde, total_s=total,
                          recarga_mismo_proceso_s=desde2, rss_gb=rss_gb(), pico_gb=pico_gb())))


def carga(reps=3):
    for frio in (True, False):
        for rep in range(reps):
            out = subprocess.run(_cmd("carga-hija", *(["--frio"] if frio else [])),
                                 capture_output=True, text=True, check=True).stdout.strip().splitlines()[-1]
            apuntar(dict(medida="carga", rep=rep) | json.loads(out))


# ------------------------------------------------------------------ una medida: caso × hilos × estrategia

def _f1(carpeta):
    """F1 (la máscara de quemado de la app) con los detectores de la app, como r29 evaluar.escena_de."""
    from wildfire.core.detectors import REGISTRY, DetectionContext, check_requirements
    from wildfire.inputs import InputFile, load
    tc, sw = _par(carpeta)
    scene = load([InputFile(q.name, q.read_bytes()) for q in (tc, sw)], None)
    dets = {}
    for d in REGISTRY:
        dets[d.kind] = check_requirements(d, scene) or d.detect(scene, DetectionContext(detections=dict(dets)))
    return np.asarray(dets["burned_area"].mask)


def _semillas_en_ventanas(bandas, valid, f1, f):
    """Las semillas de «sam2» (sus 12 mayores, como _sam2) cuyo recorte toca una tesela marcada por teselas_junto."""
    from scipy import ndimage as ndi
    sel = I.teselas_junto(f1, bandas, valid)  # (ny, nx) teselas de 256 px a resolución completa
    sem = I.semillas_agua(bandas, valid, f)
    lab, n = ndi.label(sem)
    if n == 0:
        return sem, int(sel.sum()), 0, 0
    tam = ndi.sum_labels(np.ones_like(lab), lab, np.arange(1, n + 1))
    orden = [i + 1 for i in np.argsort(-tam) if tam[i] >= 30][:12]
    h, w = sem.shape
    # las teselas en la rejilla reducida
    cubre = np.kron(sel, np.ones((256, 256), bool))[:valid.shape[0], :valid.shape[1]]
    cubre = I.reducir(cubre.astype(np.uint8), f) > 0 if f > 1 else cubre
    objs, quedan = ndi.find_objects(lab), []
    for i in orden:  # el mismo recorte que _sam2
        sl = objs[i - 1]
        y0, y1, x0, x1 = sl[0].start, sl[0].stop, sl[1].start, sl[1].stop
        lado = max(y1 - y0, x1 - x0, 128) * 2
        cy, cx = (y0 + y1) // 2, (x0 + x1) // 2
        if cubre[max(cy - lado // 2, 0):min(cy + lado // 2, h), max(cx - lado // 2, 0):min(cx + lado // 2, w)].any():
            quedan.append(i)
    return np.isin(lab, quedan), int(sel.sum()), len(orden), len(quedan)


def una(caso, hilos, estrategia, reps):
    carpeta = CASOS[caso]
    t = time.perf_counter()
    bandas, valid, rgb8 = I.bandas_de_caso(carpeta)
    t_par = round(time.perf_counter() - t, 2)
    rss_par = rss_gb()
    imp, desde = cargar_sam()
    rss_modelo = rss_gb()
    base = dict(medida="inferencia", caso=caso, forma=list(valid.shape), hilos=hilos, estrategia=estrategia,
                lado_max=C.LADO, leer_par_s=t_par, carga_modelo_s=round(imp + desde, 2), rss_tras_par_gb=rss_par,
                rss_tras_modelo_gb=rss_modelo)
    if estrategia == "ventanas":
        t = time.perf_counter()
        f1 = _f1(carpeta)
        base["f1_app_s"] = round(time.perf_counter() - t, 2)
        base["f1_px"] = int(f1.sum())
    for rep in range(reps):
        if estrategia == "sam2":
            t = time.perf_counter()
            r = I._correr("sam2", bandas, valid, rgb8, C.LADO, True, hilos)  # = I.inferir sin volver a leer el par
            fila = dict(sam_s=r["segundos"], total_s=round(time.perf_counter() - t, 2), factor=r["factor"],
                        masas=len(r["extra"]["sam2"]), agua_px=int(r["agua"].sum()))
        else:
            import torch
            torch.set_num_threads(hilos)
            t = time.perf_counter()
            f = I._factor(valid.shape, C.LADO)
            sem, teselas, masas_sam2, masas = _semillas_en_ventanas(bandas, valid, f1, f)
            t_sel = time.perf_counter() - t
            a, v, info = I._sam2(I.reducir(rgb8, f), sem)
            prob = I.subir(a.astype(np.float32), valid.shape)
            fila = dict(seleccion_s=round(t_sel, 2), total_s=round(time.perf_counter() - t, 2), factor=f,
                        teselas=teselas, masas_de_sam2=masas_sam2, masas=len(info), agua_px=int((prob > 0.5).sum()))
        apuntar(base | dict(rep=rep, pico_gb=pico_gb()) | fila)


# ------------------------------------------------------------------ sin red

def sin_red():
    """Una inferencia con HF_HUB_OFFLINE=1 y los proxies a un puerto cerrado (127.0.0.1:9)."""
    env = os.environ | {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "HTTP_PROXY": "http://127.0.0.1:9",
                        "HTTPS_PROXY": "http://127.0.0.1:9", "http_proxy": "http://127.0.0.1:9",
                        "https_proxy": "http://127.0.0.1:9", "ALL_PROXY": "http://127.0.0.1:9", "NO_PROXY": ""}
    p = subprocess.run(_cmd("una", "niebla", "8", "sam2", "--reps", "1", "--etiqueta", "sin-red"),
                       capture_output=True, text=True, env=env)
    apuntar(dict(medida="sin_red", ok=p.returncode == 0, salida=(p.stdout + p.stderr)[-600:]))


def grupo(caso, estrategia):
    for hilos in (4, 8):
        subprocess.run(_cmd("una", caso, str(hilos), estrategia), check=True)


def todo():
    _con_candado("carga")
    for caso in ("niebla", "sierra", "madrid"):
        for estrategia in ("sam2", "ventanas"):
            _con_candado("grupo", caso, "0", estrategia)  # «0»: los hilos los pone grupo (4 y 8)
    _con_candado("sin-red")


def resumen():
    filas = [json.loads(x) for x in SALIDA.read_text().splitlines() if x.strip()]
    med = lambda xs: round(statistics.median(xs), 2) if xs else None  # noqa: E731
    out = {"huellas": filas[-1]["huellas"], "carga": {}, "inferencia": {}, "sin_red": None}
    for frio in (True, False):
        c = [f for f in filas if f["medida"] == "carga" and f["frio"] == frio]
        out["carga"]["frio" if frio else "caliente_proceso_nuevo"] = dict(
            n=len(c), total_s=med([f["total_s"] for f in c]), import_s=med([f["import_s"] for f in c]),
            from_pretrained_s=med([f["from_pretrained_s"] for f in c]),
            recarga_mismo_proceso_s=med([f["recarga_mismo_proceso_s"] for f in c]), pico_gb=max(f["pico_gb"] for f in c))
    for f in filas:
        if f["medida"] != "inferencia" or f.get("etiqueta"):
            continue
        k = f"{f['caso']}|{f['estrategia']}|{f['hilos']}"
        out["inferencia"].setdefault(k, []).append(f)
    for k, fs in out["inferencia"].items():
        clave = "sam_s" if fs[0]["estrategia"] == "sam2" else "total_s"
        out["inferencia"][k] = dict(
            n=len(fs), forma=fs[0]["forma"], factor=fs[0]["factor"], mediana_s=med([f[clave] for f in fs]),
            min_s=min(f[clave] for f in fs), max_s=max(f[clave] for f in fs),
            masas=fs[0]["masas"], pico_gb=max(f["pico_gb"] for f in fs), rss_tras_par_gb=fs[0]["rss_tras_par_gb"],
            rss_tras_modelo_gb=fs[0]["rss_tras_modelo_gb"], leer_par_s=fs[0]["leer_par_s"],
            carga_modelo_s=fs[0]["carga_modelo_s"], uptime=[f["uptime"].split("load average:")[-1].strip() for f in fs],
            **({k2: fs[0][k2] for k2 in ("f1_app_s", "teselas", "masas_de_sam2") if k2 in fs[0]}))
    s = [f for f in filas if f["medida"] == "sin_red"]
    out["sin_red"] = s[-1] if s else None
    (AQUI / "tiempos.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps(out, ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("orden", choices=["carga", "carga-hija", "una", "grupo", "todo", "sin-red", "resumen"])
    ap.add_argument("caso", nargs="?", choices=list(CASOS))
    ap.add_argument("hilos", nargs="?", type=int)
    ap.add_argument("estrategia", nargs="?", choices=["sam2", "ventanas"])
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--frio", action="store_true")
    ap.add_argument("--etiqueta")
    a = ap.parse_args()
    if a.etiqueta:  # la marca va en cada fila (p. ej. «sin-red»); resumen no la mezcla con las medidas
        global apuntar
        _ap = apuntar
        apuntar = lambda fila: _ap(fila | {"etiqueta": a.etiqueta})  # noqa: E731
    {"carga": carga, "carga-hija": lambda: carga_hija(a.frio), "todo": todo, "sin-red": sin_red, "resumen": resumen,
     "una": lambda: una(a.caso, a.hilos, a.estrategia, a.reps), "grupo": lambda: grupo(a.caso, a.estrategia)}[a.orden]()


if __name__ == "__main__":
    main()
