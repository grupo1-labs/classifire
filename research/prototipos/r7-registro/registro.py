# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "opencv-python-headless>=4.10", "rasterio>=1.4", "pillow>=10", "kornia>=0.8", "torch"]
# [tool.uv.sources]
# torch = { index = "pytorch-cpu" }
# [[tool.uv.index]]
# name = "pytorch-cpu"
# url = "https://download.pytorch.org/whl/cpu"
# explicit = true
# ///
"""Registro de R07: sitúa en el mapa una imagen sin coordenadas emparejándola con una escena
Sentinel-2 georreferenciada (de otra fecha, con otro render, recorte y escala).

Coordenadas siempre continuas, como el transform de rasterio: el píxel (col, fila) cubre
[col, col+1) × [fila, fila+1) y su centro está en col+0,5. Así, reducir una imagen a la mitad
es dividir las coordenadas entre 2, sin medios píxeles sueltos.

    q = gris(rgb_consulta)                         # la imagen sin coordenadas
    r = gris(rgb_referencia)                       # la escena georreferenciada
    reg = registrar(sift(), q, r, lado_ref=10_000)  # referencia sin reducir
    if reg.aceptado:
        crs, transform, residuo_m = georreferenciar(reg, transform_ref, "EPSG:32630")
"""

import time
from dataclasses import dataclass

import cv2
import numpy as np

LADO_TRABAJO = 1600  # lado mayor al que se reducen las imágenes para emparejar


def gris(rgb, canal="luz"):
    """Un canal en uint8 con contraste local igualado (CLAHE), para que renders distintos se parezcan."""
    g = rgb.mean(axis=-1) if canal == "luz" else rgb[..., canal]
    return cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(np.round(g).astype(np.uint8))


def reducir(img, lado_max):
    """Reduce con INTER_AREA a lado_max como mucho; devuelve la imagen y el factor (original/reducida) por eje."""
    alto, ancho = img.shape[:2]
    f = max(alto, ancho) / lado_max
    if f <= 1:
        return img, np.array([1.0, 1.0])
    peq = cv2.resize(img, (round(ancho / f), round(alto / f)), interpolation=cv2.INTER_AREA)
    return peq, np.array([ancho / peq.shape[1], alto / peq.shape[0]])


def escala(f):
    return np.diag([f[0], f[1], 1.0])


# --- Emparejadores: extraer(img) -> rasgos; emparejar(rq, rr) -> (puntos consulta, puntos referencia) ---

class _OpenCV:
    """SIFT u ORB con test de ratio de Lowe. La referencia admite más rasgos (n_ref): se extraen una
    vez por escena y antes del Día 1, así que no cuentan en el tiempo del análisis."""

    def __init__(self, crear, n, n_ref, binario):
        self.det, self.det_ref, self.binario = crear(n), crear(n_ref), binario

    def extraer(self, img, referencia=False):
        kp, desc = (self.det_ref if referencia else self.det).detectAndCompute(img, None)
        return np.float32([k.pt for k in kp]).reshape(-1, 2) + 0.5, desc

    def emparejar(self, rq, rr):
        (pq, dq), (pr, dr) = rq, rr
        if dq is None or dr is None or len(dq) < 2 or len(dr) < 2:
            return np.empty((0, 2)), np.empty((0, 2))
        matcher = (cv2.BFMatcher(cv2.NORM_HAMMING) if self.binario
                   else cv2.FlannBasedMatcher({"algorithm": 1, "trees": 4}, {"checks": 64}))
        pares = matcher.knnMatch(dq, dr, k=2)
        buenos = [m for m, n in (p for p in pares if len(p) == 2) if m.distance < 0.8 * n.distance]
        return pq[[m.queryIdx for m in buenos]], pr[[m.trainIdx for m in buenos]]


def sift(n=8000, n_ref=40000):
    return _OpenCV(lambda k: cv2.SIFT_create(nfeatures=k), n, n_ref, binario=False)


def orb(n=8000, n_ref=8000):
    return _OpenCV(lambda k: cv2.ORB_create(nfeatures=k), n, n_ref, binario=True)


class DiskLightGlue:
    """DISK (pesos 'depth') + LightGlue de kornia. Descarga los pesos la primera vez (~/.cache/torch)."""

    def __init__(self, n=4096, lado=1024):
        import kornia.feature as KF
        import torch
        self.torch, self.KF, self.n, self.lado = torch, KF, n, lado
        self.disk = KF.DISK.from_pretrained("depth").eval()
        self.lg = KF.LightGlueMatcher("disk").eval()

    def extraer(self, img, referencia=False):
        peq, f = reducir(img, self.lado)
        t = self.torch.from_numpy(peq).float()[None, None].repeat(1, 3, 1, 1) / 255
        with self.torch.inference_mode():
            r = self.disk(t, self.n, pad_if_not_divisible=True)[0]
        return (r.keypoints + 0.5) * self.torch.from_numpy(f).float(), r.descriptors, img.shape[:2]

    def emparejar(self, rq, rr):
        (kq, dq, hwq), (kr, dr, hwr) = rq, rr
        laf = lambda k: self.KF.laf_from_center_scale_ori(k[None], self.torch.ones(1, len(k), 1, 1))
        with self.torch.inference_mode():
            _, idx = self.lg(dq, dr, laf(kq), laf(kr), hw1=self.torch.tensor(hwq), hw2=self.torch.tensor(hwr))
        idx = idx.numpy()
        return kq.numpy()[idx[:, 0]], kr.numpy()[idx[:, 1]]


class LoFTR:
    """LoFTR 'outdoor' de kornia, denso y sin extracción separada: el coste va todo en emparejar."""

    def __init__(self, lado=840):
        import kornia.feature as KF
        import torch
        self.torch, self.lado = torch, lado
        self.modelo = KF.LoFTR(pretrained="outdoor").eval()

    def extraer(self, img, referencia=False):
        peq, f = reducir(img, self.lado)
        alto, ancho = (s // 8 * 8 for s in peq.shape)  # LoFTR pide múltiplos de 8
        return self.torch.from_numpy(peq[:alto, :ancho]).float()[None, None] / 255, f

    def emparejar(self, rq, rr):
        (tq, fq), (tr, fr) = rq, rr
        with self.torch.inference_mode():
            out = self.modelo({"image0": tq, "image1": tr})
        bueno = out["confidence"].numpy() > 0.5
        pq, pr = out["keypoints0"].numpy()[bueno], out["keypoints1"].numpy()[bueno]
        return (pq + 0.5) * fq, (pr + 0.5) * fr


METODOS = {"orb": orb, "sift": sift, "disk+lightglue": DiskLightGlue, "loftr": LoFTR}


# --- Estimación y registro ---

@dataclass
class Registro:
    H: np.ndarray | None  # 3x3: píxel continuo de la consulta → píxel continuo de la referencia
    inliers: int
    emparejados: int
    segundos: float
    residuo_px: float = float("nan")  # RMS de los inliers, en píxeles de la referencia
    pq: np.ndarray | None = None  # inliers en píxeles continuos de la consulta...
    pr: np.ndarray | None = None  # ...y de la referencia, a resolución completa

    @property
    def aceptado(self):
        return self.H is not None and plausible(self.H) and self.inliers >= MIN_INLIERS


MIN_INLIERS = 25


def plausible(H):
    """Una imagen de satélite exportada va con el norte arriba: sin espejo, sin giro grande, píxel casi cuadrado."""
    A = H[:2, :2] / H[2, 2]
    sx, sy = np.linalg.norm(A[:, 0]), np.linalg.norm(A[:, 1])
    giro = np.degrees(np.arctan2(A[1, 0], A[0, 0]))
    return np.linalg.det(A) > 0 and abs(giro) < 15 and 0.4 < sx / sy < 2.5


def estimar(pq, pr, modelo="afin", umbral=3.0):
    """Transformación robusta (MAGSAC++) de puntos de la consulta a puntos de la referencia."""
    if len(pq) < 6:
        return None, np.zeros(len(pq), bool)
    pq, pr = np.float32(pq), np.float32(pr)
    if modelo == "afin":
        M, inl = cv2.estimateAffine2D(pq, pr, method=cv2.USAC_MAGSAC, ransacReprojThreshold=umbral,
                                      maxIters=20000, confidence=0.9999)
        H = None if M is None else np.vstack([M, [0, 0, 1]])
    else:
        H, inl = cv2.findHomography(pq, pr, cv2.USAC_MAGSAC, umbral, maxIters=20000, confidence=0.9999)
    if H is None:
        return None, np.zeros(len(pq), bool)
    return H, inl.ravel().astype(bool)


def aplicar(H, p):
    q = np.c_[p, np.ones(len(p))] @ H.T
    return q[:, :2] / q[:, 2:]


def rms(a, b):
    return float(np.sqrt(np.mean(np.sum((a - b) ** 2, axis=1))))


def registrar(metodo, q, r, rasgos_ref=None, lado=LADO_TRABAJO, lado_ref=None, modelo="afin", umbral=3.0):
    """Empareja la consulta q con la referencia r (ambas de gris()), reducidas a `lado` y `lado_ref`.

    rasgos_ref: los de metodo.extraer(r reducida, referencia=True), si ya se calcularon (se precalculan
    una vez por escena). lado_ref grande (sin reducir) hace falta si la consulta cubre poca área.
    """
    t0 = time.perf_counter()
    qp, fq = reducir(q, lado)
    rp, fr = reducir(r, lado_ref or lado)
    rasgos_ref = rasgos_ref if rasgos_ref is not None else metodo.extraer(rp, referencia=True)
    pq, pr = metodo.emparejar(metodo.extraer(qp), rasgos_ref)
    H, inl = estimar(pq, pr, modelo, umbral)
    segundos = time.perf_counter() - t0
    if H is None:
        return Registro(None, 0, len(pq), segundos)
    final = escala(fr) @ H @ np.linalg.inv(escala(fq))
    puntos_consulta, puntos_referencia = pq[inl] * fq, pr[inl] * fr
    return Registro(final, int(inl.sum()), len(pq), segundos,
                    rms(aplicar(final, puntos_consulta), puntos_referencia), puntos_consulta, puntos_referencia)


def registrar_fino(metodo, q, r, inicial, lado=LADO_TRABAJO, modelo="afin", umbral=2.0):
    """Afina un registro grueso: deforma la referencia a la rejilla de la consulta (con eso queda
    recortada a su huella y a su misma escala) y vuelve a emparejar. Devuelve la H compuesta."""
    t0 = time.perf_counter()
    qp, fq = reducir(q, lado)
    a_ref = inicial.H @ escala(fq)  # píxel continuo de qp → píxel continuo de la referencia
    # Si la referencia es más fina que qp, se reduce antes de deformar para no crear aliasing
    s = np.sqrt(abs(np.linalg.det(a_ref[:2, :2])))
    r_red, fr = reducir(r, max(r.shape) / s) if s > 1.5 else (r, np.array([1.0, 1.0]))
    T = np.array([[1, 0, -0.5], [0, 1, -0.5], [0, 0, 1]])  # continuo → índice (centros enteros) de OpenCV
    M = T @ np.linalg.inv(escala(fr)) @ a_ref @ np.linalg.inv(T)
    tam = (qp.shape[1], qp.shape[0])
    rp = cv2.warpPerspective(r_red, M, tam, flags=cv2.WARP_INVERSE_MAP | cv2.INTER_LINEAR)
    valido = cv2.warpPerspective(np.full_like(r_red, 255), M, tam, flags=cv2.WARP_INVERSE_MAP | cv2.INTER_NEAREST)
    # rp está en la rejilla de qp: H residual de qp a rp, y la total es a_ref ∘ H
    pq, pr = metodo.emparejar(metodo.extraer(qp), metodo.extraer(rp))
    i = np.clip(pr.astype(int), 0, [tam[0] - 1, tam[1] - 1]) if len(pr) else np.zeros((0, 2), int)
    dentro = valido[i[:, 1], i[:, 0]] > 0
    pq, pr = pq[dentro], pr[dentro]
    H, inl = estimar(pq, pr, modelo, umbral)
    segundos = time.perf_counter() - t0 + inicial.segundos
    if H is None or not plausible(H) or inl.sum() < MIN_INLIERS:
        return Registro(**{**inicial.__dict__, "segundos": segundos})
    final = a_ref @ H @ np.linalg.inv(escala(fq))
    puntos_consulta, puntos_referencia = pq[inl] * fq, aplicar(a_ref, pr[inl])
    return Registro(final, int(inl.sum()), len(pq), segundos,
                    rms(aplicar(final, puntos_consulta), puntos_referencia), puntos_consulta, puntos_referencia)


CRS_CANDIDATOS = ("EPSG:32630", "EPSG:3857", "EPSG:4326")


def georreferenciar(reg, ref_transform, ref_crs, candidatos=CRS_CANDIDATOS):
    """Georreferencia final: afín píxel de la consulta → CRS, ajustada con los inliers en cada CRS candidato.

    Se queda con el CRS de menor residuo. Así se corrige que una exportación en EPSG:3857 o 4326 no es
    afín respecto a UTM (unos 100 m en 50 km). En huellas pequeñas varios CRS pueden encajar
    casi igual: el elegido no identifica necesariamente la proyección de origen.
    Devuelve (crs, Affine de rasterio, residuo RMS en metros de UTM 30N, la zona de este estudio).
    El residuo usa esa misma métrica aunque ref_crs esté en grados o en Web Mercator.
    """
    from rasterio.transform import Affine
    from rasterio.warp import transform

    e, n = np.asarray(ref_transform * (reg.pr[:, 0], reg.pr[:, 1]))
    crs_metrico = "EPSG:32630"
    este_metrico, norte_metrico = transform(ref_crs, crs_metrico, e, n) if ref_crs != crs_metrico else (e, n)
    X = np.c_[reg.pq, np.ones(len(reg.pq))]
    mejor = None
    for crs in candidatos:
        destino = np.c_[transform(ref_crs, crs, e, n)] if crs != ref_crs else np.c_[e, n]
        bien = np.ones(len(X), bool)
        for _ in range(2):  # ajuste por mínimos cuadrados y un recorte de atípicos
            M = np.linalg.lstsq(X[bien], destino[bien], rcond=None)[0]
            pred = X @ M
            pe, pn = transform(crs, crs_metrico, pred[:, 0], pred[:, 1]) if crs != crs_metrico else pred.T
            res = np.hypot(np.asarray(pe) - este_metrico, np.asarray(pn) - norte_metrico)
            bien = res <= 3 * np.median(res) + 1e-6
        residuo = float(np.sqrt(np.mean(res[bien] ** 2)))
        if mejor is None or residuo < mejor[2]:
            mejor = (crs, Affine(*M[:, 0], *M[:, 1]), residuo)
    return mejor
