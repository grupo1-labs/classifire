"""R33 verificación: el coste de SAM 2 (la regla `sam2-agua-oscura`) en el PORTÁTIL, medido por mí, en un proceso nuevo
y sin red. Una línea JSON por llamada.

    carga               importar torch y transformers y cargar los pesos; dice las claves que faltan o sobran
    caso <carpeta> [--escala E] [--hilos 4]
                        el análisis de la app (cargar el par, detectores) y lo que añade la regla: SAM 2 (la inferencia
                        congelada, inferir._correr) y la cadena con la zona; la RAM pico del proceso

Uso (PORTÁTIL, desde backend/; venv de R33 sin red: un espacio de red vacío y HF sin conexión):
    E=../data/external/r33-vision; V=$E/venv-portatil/bin/python
    export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HOME=$PWD/$E/cache/hf
    flock -x ../data/external/apoyo/locks/pesado.lock unshare -rn \
        $V ../research/prototipos/r33-vision-agua/verificacion/coste.py caso ../data/external/casos/sierra-oeste-2026-07-16/cb-por-defecto-jpg
"""
import argparse
import json
import os
import resource
import socket
import sys
import time
from pathlib import Path

T0 = time.perf_counter()
AQUI = Path(__file__).resolve().parent
PESOS = AQUI.parents[3] / "data/external/r33-vision/pesos-portatil"  # los del portátil con el sha256 congelado


def _rss_gb():
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6, 2)


def _red():
    """¿Hay red? Intenta abrir una conexión a 1.1.1.1:443 (2 s)."""
    s = socket.socket()
    s.settimeout(2)
    try:
        return s.connect_ex(("1.1.1.1", 443)) == 0
    except OSError:
        return False
    finally:
        s.close()


def carga():
    t = time.perf_counter()
    import torch
    t_torch = time.perf_counter() - t
    from transformers import Sam2Model, Sam2Processor
    t_tr = time.perf_counter() - t - t_torch
    t1 = time.perf_counter()
    r = PESOS / "sam2.1-hiera-tiny"
    Sam2Processor.from_pretrained(r)
    _, info = Sam2Model.from_pretrained(r, output_loading_info=True)
    return dict(import_torch_s=round(t_torch, 2), import_transformers_s=round(t_tr, 2),
                from_pretrained_s=round(time.perf_counter() - t1, 2),
                faltan=sorted(info.get("missing_keys", [])), sobran=len(info.get("unexpected_keys", [])),
                sobran_ejemplo=sorted(info.get("unexpected_keys", []))[:5], mal_forma=[str(x) for x in info.get("mismatched_keys", [])],
                torch=torch.__version__, hilos_torch=torch.get_num_threads(), rss_gb=_rss_gb())


def caso(carpeta, escala, hilos):
    import numpy as np
    sys.path.insert(0, str(AQUI))
    import verif as V
    V.I.PESOS = PESOS
    out = {}
    t = time.perf_counter()
    import torch  # noqa: F401
    import transformers  # noqa: F401
    out["importar_s"] = round(time.perf_counter() - t, 2)
    tc, sw = V._par(Path(carpeta))
    t = time.perf_counter()
    scene = V.load([V.InputFile(q.name, q.read_bytes()) for q in (tc, sw)], escala)
    out["leer_par_s"] = round(time.perf_counter() - t, 2)
    t = time.perf_counter()
    dets = {}
    for d in V.comun.REGISTRY:
        dets[d.kind] = V.comun.check_requirements(d, scene) or d.detect(scene, V.comun.DetectionContext(detections=dict(dets)))
    out["detectores_s"] = round(time.perf_counter() - t, 2)
    out["forma"] = list(scene.valid.shape)
    out["rss_tras_app_gb"] = _rss_gb()
    t = time.perf_counter()
    agua, info = V.sam2_agua(scene, tc, hilos)  # la primera llamada carga los pesos
    out["sam2_s"] = round(time.perf_counter() - t, 2)
    out["sam2"] = info
    out["rss_tras_sam2_gb"] = _rss_gb()
    t = time.perf_counter()
    agua2, info2 = V.sam2_agua(scene, tc, hilos)  # con los pesos ya cargados
    out["sam2_cargado_s"] = round(time.perf_counter() - t, 2)
    out["sam2_repetible_xor_px"] = int((agua ^ agua2).sum())
    fuego = dets["active_fire"].mask
    zona = agua & (np.asarray(scene.bands["B12"], np.float32) < V.OSCURA_B12)
    t = time.perf_counter()
    m = V.aplicar(scene, fuego, zona, False, False)
    out["cadena_con_zona_s"] = round(time.perf_counter() - t, 2)
    t = time.perf_counter()
    V.comun.cadena(scene, fuego)
    out["cadena_sin_ganchos_s"] = round(time.perf_counter() - t, 2)
    out["quitada_px"] = int((dets["burned_area"].mask & ~m).sum())
    out["rss_pico_gb"] = _rss_gb()
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("que", choices=("carga", "caso"))
    ap.add_argument("carpeta", nargs="?")
    ap.add_argument("--escala", type=float)
    ap.add_argument("--hilos", type=int, default=4)
    a = ap.parse_args()
    fila = dict(que=a.que, carpeta=a.carpeta, hilos=a.hilos, red=_red(),
                env={k: os.environ.get(k) for k in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "https_proxy")},
                carga_media=os.getloadavg()[0], hora=time.strftime("%H:%M:%S"))
    fila.update(carga() if a.que == "carga" else caso(a.carpeta, a.escala, a.hilos))
    fila["proceso_s"] = round(time.perf_counter() - T0, 2)
    print(json.dumps(fila, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
