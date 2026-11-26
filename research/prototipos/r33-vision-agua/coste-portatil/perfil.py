"""R33 · dónde se va el tiempo de una llamada a SAM 2 en el portátil (una masa de agua del caso de Sierra, 4 hilos).

Parte la llamada de `_sam2` en: el procesador (redimensiona a 1024), el codificador de imagen (get_image_embeddings),
el decodificador con los puntos y el post-proceso de las máscaras. Solo mide; no cambia inferir.py.
    $V ../research/prototipos/r33-vision-agua/coste-portatil/perfil.py [hilos]
"""
import json
import sys
import time

import numpy as np

import medir as M  # noqa: E402  (pone I.PESOS en pesos-portatil y los nombres de los pares oficiales)

I = M.I


def main():
    import torch
    from scipy import ndimage as ndi
    hilos = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    torch.set_num_threads(hilos)
    bandas, valid, rgb8 = I.bandas_de_caso(M.CASOS["sierra"])
    M.cargar_sam()
    proc, net = I._MODELOS["sam2"]
    f = I._factor(valid.shape, M.C.LADO)
    sem = I.semillas_agua(bandas, valid, f)
    lab, n = ndi.label(sem)
    tam = ndi.sum_labels(np.ones_like(lab), lab, np.arange(1, n + 1))
    i = int(np.argmax(tam)) + 1
    sl = ndi.find_objects(lab)[i - 1]
    crop = I.reducir(rgb8, f)[sl[0], sl[1]]
    py, px = np.unravel_index(np.argmax(ndi.distance_transform_edt(lab[sl] == i)), crop.shape[:2])
    pts = [[float(px), float(py)]]
    filas = []
    for rep in range(3):
        t = {}
        t0 = time.perf_counter()
        ent = proc(images=crop, input_points=[[pts]], input_labels=[[[1]]], return_tensors="pt")
        t["procesador_s"] = time.perf_counter() - t0
        t0 = time.perf_counter()
        with torch.no_grad():
            emb = net.get_image_embeddings(ent["pixel_values"])
        t["codificador_s"] = time.perf_counter() - t0
        t0 = time.perf_counter()
        with torch.no_grad():
            o = net(input_points=ent["input_points"], input_labels=ent["input_labels"], image_embeddings=emb,
                    multimask_output=True)
        t["decodificador_s"] = time.perf_counter() - t0
        t0 = time.perf_counter()
        proc.post_process_masks(o.pred_masks, ent["original_sizes"])
        t["postproceso_s"] = time.perf_counter() - t0
        t0 = time.perf_counter()
        with torch.no_grad():  # la llamada entera, como _sam2
            net(**{k: v for k, v in ent.items() if k != "original_sizes"}, multimask_output=True)
        t["llamada_entera_s"] = time.perf_counter() - t0
        filas.append({k: round(v, 3) for k, v in t.items()})
    print(json.dumps(dict(hilos=hilos, recorte=list(crop.shape), reps=filas, uptime=M.uptime()), ensure_ascii=False))


if __name__ == "__main__":
    main()
