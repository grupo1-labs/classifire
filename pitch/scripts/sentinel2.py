"""Sentinel-2 a escala real para la presentación (pitch/src/scene/Sentinel2.tsx): la geometría, sus
materiales y sus texturas, en un GLB sin Draco. No descarga nada.

    blender -b --factory-startup --python pitch/scripts/sentinel2.py -- pitch/public/models/sentinel2.glb
    blender -b --factory-startup --python pitch/scripts/sentinel2.py -- pitch/public/models/sentinel2.glb --previas .snaps/sentinel2

Con --previas pinta además, con Cycles, el satélite como la maqueta de ESA, como su render oficial y como
lo ven las diapositivas de Sentinel-2 y del cierre, para compararlo con las referencias.

Ejes (los de la escena, src/scene/coords.ts): X hacia donde vuela, Y a su izquierda y Z al cenit; en
metros. Es la disposición del satélite real, del plano de Airbus (eoPortal, «Sentinel-2 spacecraft
architecture»), con sus ejes girados a los nuestros:
- el MSI va delante (+X) y el aro del lanzador detrás. El MSI mira al nadir (−Z) por una rendija;
- el ala solar sale por la izquierda (+Y), el lado del Sol en la órbita de las 10:30. Gira sobre su eje
  (el SADM) para mirar al Sol: lo hace Sentinel2.tsx con el nodo `ala`;
- los radiadores del MSI y de la plataforma miran al espacio profundo, a la derecha (−Y);
- arriba (+Z), el terminal láser (LCT, enlace con EDRS), las antenas GPS y la de banda S, y los
  rastreadores de estrellas, en el borde del MSI que da al espacio profundo.

Medidas (lo publicado y, donde no lo hay, proporciones medidas en las fotos de ESA y Airbus):
- 3,4 × 1,8 × 2,35 m de largo, ancho y alto, con lo que sobresale (folleto de ESA): plataforma de
  2,10 × 1,30 × 1,75 m, MSI de 0,98 × 1,54 × 1,88 m que la desborda hacia el nadir y el espacio profundo,
  y el aro del lanzador (937 mm);
- el ala: tres paneles de 2,2 × 1,33 m en línea, 4,1 m en total (2,2 × 4,1 m en el folleto de ESA; 7,1 m²
  de celdas), más el yugo. Cada panel lleva su línea central, como en las fotos de IABG.
El aspecto es el de la maqueta de ESA y su render: lámina de oro arrugada, radiadores de espejos (OSR)
azulados y celdas azules con su rejilla.
"""
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

# ---------------------------------------------------------------- medidas

PLATAFORMA = dict(x=(-1.58, 0.52), y=(-0.65, 0.65), z=(-0.875, 0.875))
MSI = dict(x=(0.64, 1.62), y=(-0.80, 0.74), z=(-1.08, 0.80))
ARO = dict(x=(-1.70, -1.58), radio=0.47, grosor=0.045)
# el SADM, en el centro de la cara izquierda de la plataforma, y el ala que gira con él
SADM = Vector((-0.45, 0.75, 0.0))
PANEL = dict(largo=2.2, ancho=1.33, hueco=0.05, grueso=0.022, raiz=0.67)
# dónde mira el MSI: el centro de su rendija (lo lee Sentinel2.tsx para la franja)
OJO_MSI = Vector((0.77, -0.17, -1.09))
# el tamaño de la lámina en la textura: 1024 px son 0,8 m
TESELA_MLI = 0.8
TESELA_OSR = 0.32

rng = np.random.default_rng(0x5E2)

# ---------------------------------------------------------------- texturas


def ruido_suave(n, sigma_x, sigma_y=None):
    """Ruido periódico (se repite sin costuras): ruido blanco filtrado con una gaussiana, en píxeles."""
    sigma_y = sigma_x if sigma_y is None else sigma_y
    f = np.fft.fftfreq(n)
    filtro = np.exp(-2 * np.pi**2 * ((sigma_x * f[None, :]) ** 2 + (sigma_y * f[:, None]) ** 2))
    r = np.real(np.fft.ifft2(np.fft.fft2(rng.standard_normal((n, n))) * filtro))
    return r / r.std()


def pendiente(h):
    """La pendiente de una altura periódica, por píxel."""
    return (np.roll(h, -1, 1) - np.roll(h, 1, 1)) / 2, (np.roll(h, -1, 0) - np.roll(h, 1, 0)) / 2


def con_rms(gx, gy, rms):
    k = rms / np.sqrt(np.mean(gx**2 + gy**2))
    return gx * k, gy * k


def voronoi(n, celdas):
    """Celdas de Voronoi periódicas: la celda de cada píxel y lo cerca que está de su borde (F2 − F1)."""
    semilla = rng.random((celdas, celdas, 2))
    u = (np.arange(n) + 0.5) / n * celdas
    x, y = np.meshgrid(u, u)
    cx, cy = np.floor(x).astype(int), np.floor(y).astype(int)
    d1 = np.full((n, n), np.inf)
    d2 = np.full((n, n), np.inf)
    celda = np.zeros((n, n), int)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            ix, iy = cx + dx, cy + dy
            wx, wy = ix % celdas, iy % celdas
            d = np.hypot(x - ix - semilla[wy, wx, 0], y - iy - semilla[wy, wx, 1])
            cerca = d < d1
            d2 = np.where(cerca, d1, np.minimum(d2, d))
            celda = np.where(cerca, wy * celdas + wx, celda)
            d1 = np.where(cerca, d, d1)
    return celda, d2 - d1


def facetas(n, celdas, rms):
    """Facetas planas con una inclinación al azar cada una: la lámina arrugada en trozos."""
    celda, borde = voronoi(n, celdas)
    inclinacion = rng.normal(0, 1, (celdas * celdas, 2))
    gx, gy = con_rms(inclinacion[celda, 0], inclinacion[celda, 1], rms)
    return gx, gy, celda, borde


def lamina(n=1024):
    """La lámina aislante (MLI) arrugada: el mapa de normales y el de rugosidad y metal (G y B, como glTF)."""
    gx, gy = con_rms(*pendiente(ruido_suave(n, 60)), 0.07)           # ondas de 25–35 cm
    ax, ay = pendiente(np.abs(ruido_suave(n, 90, 9)))                 # arrugas largas, de borde vivo
    ax, ay = con_rms(ax, ay, 0.06)
    mx, my, celda, borde = facetas(n, 8, 0.08)                        # facetas de ~10 cm
    fx, fy, _, borde_fino = facetas(n, 22, 0.06)                      # y de ~4 cm
    nx, ny = -(gx + ax + mx + fx), -(gy + ay + my + fy)
    nz = np.ones_like(nx)
    largo = np.sqrt(nx**2 + ny**2 + nz**2)
    normal = np.stack([nx, ny, nz], -1) / largo[..., None] * 0.5 + 0.5
    # satinada, para que de lejos (donde las arrugas no se ven) no sea un espejo; cada faceta brilla algo
    # distinto, y los pliegues (bordes de faceta) brillan menos
    rugosidad = 0.36 + rng.normal(0, 0.04, 8 * 8)[celda] + 0.06 * np.exp(-borde / 0.04) + 0.04 * np.exp(-borde_fino / 0.04)
    mr = np.stack([np.ones_like(rugosidad), np.clip(rugosidad, 0.08, 0.6), np.ones_like(rugosidad)], -1)
    return normal, mr


def celdas_solares(ancho=1024, alto=1696, columnas=22, filas=36):
    """Un panel del ala, en sRGB: celdas azules con su rejilla clara (continua a lo largo, a trazos a lo
    ancho, como la maqueta), el marco y la línea central. u va a lo ancho del panel y v a lo largo."""
    img = np.zeros((alto, ancho, 3), np.float32)
    marco, linea = 14, 2
    x0, x1, y0, y1 = marco, ancho - marco, marco, alto - marco
    cw, ch = (x1 - x0) / columnas, (y1 - y0) / filas
    tono = 1 + rng.normal(0, 0.05, (filas, columnas))
    for f in range(filas):
        for c in range(columnas):
            a, b = int(y0 + f * ch), int(y0 + (f + 1) * ch)
            l, r = int(x0 + c * cw), int(x0 + (c + 1) * cw)
            celda = np.array([0.105, 0.165, 0.42]) * tono[f, c]
            img[a:b, l:r] = celda
            # el brillo del vidrio, más claro hacia una esquina
            gy, gx = np.mgrid[0:b - a, 0:r - l]
            img[a:b, l:r] += (0.035 * (1 - (gx / max(r - l, 1) + gy / max(b - a, 1)) / 2))[..., None]
    gris = np.array([0.66, 0.69, 0.76])
    for c in range(columnas + 1):                                    # líneas a lo largo, continuas
        x = int(x0 + c * cw)
        img[y0:y1, max(x - linea // 2, 0):x + linea // 2 + 1] = gris
    trazo = (np.arange(ancho) % int(cw)) < 0.62 * cw                 # líneas a lo ancho, a trazos
    for f in range(filas + 1):
        y = int(y0 + f * ch)
        img[max(y - 1, 0):y + 1, :][:, trazo] = gris
    img[:marco] = img[-marco:] = img[:, :marco] = img[:, -marco:] = [0.80, 0.78, 0.72]
    mitad = alto // 2
    img[mitad - 4:mitad + 4, marco:ancho - marco] = [0.74, 0.72, 0.66]  # línea central (bus)
    return np.clip(img, 0, 1)


def espejos(n=256, teselas=8):
    """Radiador de espejos (OSR): teselas de 4 cm con sus juntas. Color en sRGB y rugosidad y metal."""
    color = np.zeros((n, n, 3), np.float32)
    mr = np.ones((n, n, 3), np.float32)
    paso = n // teselas
    for i in range(teselas):
        for j in range(teselas):
            color[i * paso:(i + 1) * paso, j * paso:(j + 1) * paso] = np.array([0.66, 0.74, 0.94]) * (1 + rng.normal(0, 0.03))
            mr[i * paso:(i + 1) * paso, j * paso:(j + 1) * paso, 1] = 0.05 + rng.random() * 0.04
    junta = np.arange(n) % paso < 2
    junta = junta[:, None] | junta[None, :]
    color[junta] = [0.36, 0.40, 0.50]
    mr[junta, 1], mr[junta, 2] = 0.55, 0.0
    return color, mr


def imagen(nombre, rgb, no_color=False):
    alto, ancho, _ = rgb.shape
    img = bpy.data.images.new(nombre, ancho, alto, alpha=False)
    if no_color:                                                     # antes que los píxeles: cambiarlo los borra
        img.colorspace_settings.name = "Non-Color"
    rgba = np.ones((alto, ancho, 4), np.float32)
    rgba[..., :3] = rgb
    img.pixels.foreach_set(rgba[::-1].ravel())                       # Blender empieza por la fila de abajo
    img.pack()
    return img


# ---------------------------------------------------------------- materiales


def material(nombre, color, metal=0.0, rug=0.5, normal=None, mr=None, base=None):
    """Un Principled BSDF que el exportador de glTF entiende: color o textura de color, metal y rugosidad
    (o su textura, G y B) y un mapa de normales. Los colores van en lineal, como en Blender."""
    m = bpy.data.materials.new(nombre)
    if bpy.app.version < (5, 0, 0):                                  # en Blender 5 siempre tiene nodos
        m.use_nodes = True
    m.use_backface_culling = True                                    # glTF: doubleSided = false
    nodos, enlaces = m.node_tree.nodes, m.node_tree.links
    bsdf = nodos["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Roughness"].default_value = rug
    if base is not None:
        t = nodos.new("ShaderNodeTexImage")
        t.image = base
        enlaces.new(t.outputs["Color"], bsdf.inputs["Base Color"])
    if mr is not None:
        t = nodos.new("ShaderNodeTexImage")
        t.image = mr
        partes = nodos.new("ShaderNodeSeparateColor")
        enlaces.new(t.outputs["Color"], partes.inputs["Color"])
        enlaces.new(partes.outputs["Green"], bsdf.inputs["Roughness"])
        if metal > 0:
            enlaces.new(partes.outputs["Blue"], bsdf.inputs["Metallic"])
    if normal is not None:
        t = nodos.new("ShaderNodeTexImage")
        t.image = normal
        mapa = nodos.new("ShaderNodeNormalMap")
        enlaces.new(t.outputs["Color"], mapa.inputs["Color"])
        enlaces.new(mapa.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def materiales():
    normal, mr = lamina()
    n_mli, mr_mli = imagen("lamina_normal", normal, True), imagen("lamina_mr", mr, True)
    c_osr, mr_osr = espejos()
    i_osr, i_mr_osr = imagen("osr_color", c_osr), imagen("osr_mr", mr_osr, True)
    foil = lambda nombre, color, **k: material(nombre, color, 1.0, 0.25, normal=n_mli, mr=mr_mli, **k)  # noqa: E731
    return {
        "oro": foil("mli_oro", (0.93, 0.56, 0.16)),
        "oro_viejo": foil("mli_oro_viejo", (0.80, 0.42, 0.10)),
        "plata": foil("mli_plata", (0.86, 0.87, 0.90)),
        "negro_mli": material("mli_negro", (0.012, 0.012, 0.014), 0.0, 0.32, normal=n_mli),
        "osr": material("osr", (1, 1, 1), 1.0, 0.06, mr=i_mr_osr, base=i_osr),
        "osr_azul": material("osr_azul", (0.05, 0.10, 0.36), 0.5, 0.14),
        "celdas": material("celdas", (1, 1, 1), 0.05, 0.16, base=imagen("celdas", celdas_solares())),
        "dorso": material("dorso_panel", (0.030, 0.032, 0.036), 0.0, 0.55),
        "marco": material("marco", (0.62, 0.56, 0.44), 0.0, 0.45),
        "blanco": material("blanco", (0.72, 0.72, 0.70), 0.0, 0.45),
        "aluminio": material("aluminio", (0.90, 0.91, 0.92), 1.0, 0.32),
        "negro": material("negro", (0.010, 0.010, 0.011), 0.0, 0.6),
        "anodizado": material("anodizado", (0.025, 0.025, 0.028), 0.6, 0.38),
        "cobre": material("cobre", (0.93, 0.55, 0.38), 1.0, 0.3),
        "oro_pulido": material("oro_pulido", (1.0, 0.72, 0.30), 1.0, 0.18),
        "radomo": material("radomo", (0.02, 0.18, 0.62), 0.0, 0.3),
        "lente": material("lente", (0.004, 0.004, 0.006), 0.0, 0.05),
    }


# ---------------------------------------------------------------- geometría

PIEZAS = []        # (objeto, ¿del ala?)


def objeto(nombre, bm, mat, ala=False, tesela=TESELA_MLI):
    """Una pieza: coordenadas de textura en metros, proyectadas por la cara que más mira a cada eje,
    con un desfase al azar para que la lámina no se repita igual en todas. Con `tesela=None`, las
    coordenadas que ya traiga."""
    bm.normal_update()
    if tesela is not None:
        uv = bm.loops.layers.uv.verify()
        du, dv = rng.random(2)
        for f in bm.faces:
            eje = max(range(3), key=lambda i: abs(f.normal[i]))
            a, b = ((1, 2), (0, 2), (0, 1))[eje]
            for lazo in f.loops:
                lazo[uv].uv = (lazo.vert.co[a] / tesela + du, lazo.vert.co[b] / tesela + dv)
    me = bpy.data.meshes.new(nombre)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    o = bpy.data.objects.new(nombre, me)
    bpy.context.collection.objects.link(o)
    PIEZAS.append((o, ala))
    return o


def caja(nombre, x, y, z, mat, bisel=0.0, ala=False, tesela=TESELA_MLI):
    """Una caja entre dos valores en cada eje, con el canto biselado (la lámina no hace aristas vivas)."""
    bm = bmesh.new()
    centro = Vector(((x[0] + x[1]) / 2, (y[0] + y[1]) / 2, (z[0] + z[1]) / 2))
    medidas = (x[1] - x[0], y[1] - y[0], z[1] - z[0])
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation(centro) @ Matrix.Diagonal((*medidas, 1)))
    if bisel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(bisel, min(medidas) / 2.5), segments=2,
                        profile=0.5, affect="EDGES", clamp_overlap=True)
    return objeto(nombre, bm, mat, ala, tesela)


def girar_a(eje):
    """La rotación que lleva +Z a `eje`."""
    return Vector((0, 0, 1)).rotation_difference(Vector(eje).normalized()).to_matrix().to_4x4()


def cilindro(nombre, base, eje, largo, radio, mat, radio2=None, lados=24, ala=False, tapas=True, dentro=False):
    """Un cilindro (o un cono, con `radio2`) que sale de `base` hacia `eje`. Con `dentro`, mira hacia su
    eje: la pared de dentro de un aro, una bocina o un parasol."""
    bm = bmesh.new()
    eje = Vector(eje).normalized()
    m = Matrix.Translation(Vector(base) + eje * largo / 2) @ girar_a(eje)
    bmesh.ops.create_cone(bm, cap_ends=tapas, cap_tris=False, segments=lados, radius1=radio,
                          radius2=radio if radio2 is None else radio2, depth=largo, matrix=m)
    if dentro:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    return objeto(nombre, bm, mat, ala)


def esfera(nombre, centro, radios, mat, mitad=False):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=1.0)
    if mitad:
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < -1e-4], context="VERTS")
    bmesh.ops.transform(bm, matrix=Matrix.Translation(Vector(centro)) @ Matrix.Diagonal((*radios, 1)), verts=bm.verts)
    return objeto(nombre, bm, mat)


def tubo(nombre, a, b, radio, mat, ala=False):
    a, b = Vector(a), Vector(b)
    return cilindro(nombre, a, b - a, (b - a).length, radio, mat, lados=12, ala=ala)


def parche(nombre, cara, u, v, mat, alto=0.012, bisel=0.006, tesela=TESELA_MLI):
    """Un panel pegado a una cara de la plataforma o del MSI: `cara` es (eje, valor, signo hacia fuera)."""
    eje, valor, signo = cara
    lim = [None, None, None]
    otros = [i for i in range(3) if i != eje]
    lim[otros[0]], lim[otros[1]] = u, v
    lim[eje] = (valor, valor + alto) if signo > 0 else (valor - alto, valor)
    return caja(nombre, *lim, mat, bisel=bisel, tesela=tesela)


def plataforma(mt):
    p = PLATAFORMA
    caja("plataforma", p["x"], p["y"], p["z"], mt["oro"], bisel=0.03)
    nadir, cenit = (2, p["z"][0], -1), (2, p["z"][1], 1)
    espacio, sol = (1, p["y"][0], -1), (1, p["y"][1], 1)
    # costuras de la lámina: mantas de otro tono que se solapan
    parche("manta_cenit", cenit, (-1.50, -0.10), (-0.60, 0.60), mt["oro_viejo"], alto=0.008)
    parche("manta_sol", sol, (-1.50, 0.45), (-0.80, 0.30), mt["oro_viejo"], alto=0.008)
    parche("manta_nadir", nadir, (-0.30, 0.45), (-0.60, 0.60), mt["oro_viejo"], alto=0.008)
    # nadir: los radiadores de la maqueta, dos cajas de electrónica, la bocina de banda X y la antena S
    parche("radiador_nadir_1", nadir, (0.02, 0.32), (-0.55, 0.42), mt["osr"], tesela=TESELA_OSR)
    parche("radiador_nadir_2", nadir, (-1.44, -0.86), (-0.50, 0.42), mt["osr"], tesela=TESELA_OSR)
    caja("caja_nadir_1", (-0.70, -0.42), (-0.56, -0.24), (-0.995, -0.875), mt["oro"], bisel=0.015)
    caja("caja_nadir_2", (-0.72, -0.40), (0.04, 0.40), (-1.015, -0.875), mt["oro"], bisel=0.015)
    cilindro("bocina_x", (-0.56, -0.10, -0.875), (0, 0, -1), 0.24, 0.07, mt["oro_pulido"], radio2=0.15, lados=32, tapas=False)
    cilindro("bocina_x_dentro", (-0.56, -0.10, -0.875), (0, 0, -1), 0.24, 0.066, mt["oro_pulido"], radio2=0.145, lados=32, tapas=False, dentro=True)
    antena_s("antena_s_nadir", (0.22, -0.52, -0.875), (0, -0.45, -1), mt)
    # cenit: el terminal láser, dos antenas GPS, la antena S, los propulsores y radiadores
    cilindro("lct_pie", (-0.62, 0.05, 0.875), (0, 0, 1), 0.16, 0.12, mt["oro"])
    cilindro("lct_ala", (-0.62, 0.05, 1.035), (0, 0, 1), 0.05, 0.12, mt["oro"], radio2=0.21)
    esfera("lct_cupula", (-0.62, 0.05, 1.085), (0.21, 0.21, 0.11), mt["aluminio"], mitad=True)
    for i, y in enumerate((-0.42, -0.14)):
        cilindro(f"gps_pie_{i}", (0.05, y, 0.875), (0, 0, 1), 0.05, 0.03, mt["aluminio"], lados=12)
        cilindro(f"gps_{i}", (0.05, y, 0.925), (0, 0, 1), 0.035, 0.08, mt["blanco"], lados=24)
    antena_s("antena_s_cenit", (0.30, 0.40, 0.875), (0, 0, 1), mt, largo=0.30)
    for i, y in enumerate((-0.24, 0.24)):
        cilindro(f"propulsor_{i}", (-1.44, y, 0.875), (0, 0, 1), 0.11, 0.11, mt["aluminio"], lados=24)
        cilindro(f"propulsor_tapa_{i}", (-1.44, y, 0.985), (0, 0, 1), 0.006, 0.085, mt["negro"], lados=24)
    parche("radiador_cenit_1", cenit, (-1.14, -0.80), (0.18, 0.52), mt["osr"], tesela=TESELA_OSR)
    parche("radiador_cenit_2", cenit, (-1.10, -0.86), (-0.46, -0.16), mt["osr"], tesela=TESELA_OSR)
    parche("radiador_cenit_3", cenit, (0.04, 0.42), (-0.05, 0.40), mt["blanco"])
    cilindro("sensor_cenit", (-0.20, 0.42, 0.875), (0, 0, 1), 0.025, 0.14, mt["oro"], lados=32)
    # espacio profundo: el radiador grande de la plataforma
    parche("radiador_espacio_1", espacio, (-1.32, -0.28), (-0.58, 0.48), mt["osr"], tesela=TESELA_OSR)
    parche("radiador_espacio_2", espacio, (0.04, 0.42), (0.22, 0.66), mt["osr"], tesela=TESELA_OSR)
    # lado del Sol: el SADM y los anclajes del ala plegada
    cilindro("sadm", (SADM.x, p["y"][1], 0), (0, 1, 0), SADM.y - p["y"][1], 0.13, mt["aluminio"], lados=32)
    cilindro("sadm_brida", (SADM.x, p["y"][1], 0), (0, 1, 0), 0.03, 0.18, mt["blanco"], lados=32)
    for x in (-1.40, -0.45, 0.42):
        for z in (-0.66, 0.66):
            caja(f"anclaje_{x}_{z}", (x - 0.04, x + 0.04), (0.65, 0.70), (z - 0.035, z + 0.035), mt["cobre"], bisel=0.008)
    # detrás: el aro del lanzador y los cuatro propulsores de órbita
    cilindro("aro", (ARO["x"][1], 0, 0), (-1, 0, 0), ARO["x"][1] - ARO["x"][0], ARO["radio"], mt["anodizado"], lados=48, tapas=False)
    cilindro("aro_dentro", (ARO["x"][1], 0, 0), (-1, 0, 0), ARO["x"][1] - ARO["x"][0], ARO["radio"] - ARO["grosor"], mt["anodizado"], lados=48, tapas=False, dentro=True)
    anillo("aro_canto", ARO["x"][0], ARO["radio"], ARO["radio"] - ARO["grosor"], mt["aluminio"])
    for y in (-0.52, 0.52):
        for z in (-0.70, 0.70):
            caja(f"propulsor_caja_{y}_{z}", (-1.62, -1.52), (y - 0.06, y + 0.06), (z - 0.06, z + 0.06), mt["cobre"], bisel=0.01)
            cilindro(f"tobera_{y}_{z}", (-1.62, y, z), (-1, 0, 0), 0.07, 0.016, mt["cobre"], radio2=0.032, lados=16, tapas=False)
    # esquinas del nadir: los propulsores de la maqueta y los sensores de Sol (CESS)
    for x, y in ((0.40, 0.66), (0.40, -0.66), (-1.42, -0.66)):
        cilindro(f"cess_{x}_{y}", (x, y, -0.80), (0, math.copysign(1, y), 0), 0.10, 0.03, mt["cobre"], lados=16)


def anillo(nombre, x, r1, r2, mat, lados=48):
    bm = bmesh.new()
    ext = [bm.verts.new((x, r1 * math.cos(2 * math.pi * i / lados), r1 * math.sin(2 * math.pi * i / lados))) for i in range(lados)]
    dentro = [bm.verts.new((x, r2 * math.cos(2 * math.pi * i / lados), r2 * math.sin(2 * math.pi * i / lados))) for i in range(lados)]
    for i in range(lados):
        j = (i + 1) % lados
        bm.faces.new((ext[i], dentro[i], dentro[j], ext[j]))
    bm.normal_update()
    return objeto(nombre, bm, mat)


def antena_s(nombre, base, eje, mt, largo=0.16):
    """Una antena helicoidal de banda S: un mástil de aluminio con el radomo azul, como en la maqueta."""
    eje = Vector(eje).normalized()
    cilindro(nombre + "_pie", base, eje, 0.04, 0.045, mt["aluminio"], lados=16)
    cilindro(nombre + "_mastil", Vector(base) + eje * 0.04, eje, largo, 0.022, mt["aluminio"], lados=16)
    cilindro(nombre + "_radomo", Vector(base) + eje * (0.04 + largo), eje, 0.07, 0.032, mt["radomo"], radio2=0.026, lados=16)


def instrumento(mt):
    m = MSI
    caja("msi", m["x"], m["y"], m["z"], mt["oro"], bisel=0.035)
    nadir, cenit = (2, m["z"][0], -1), (2, m["z"][1], 1)
    espacio, frente = (1, m["y"][0], -1), (0, m["x"][1], 1)
    # la plataforma lo sostiene con tres bípodes sobre su panel de apoyo
    caja("apoyo_msi", (PLATAFORMA["x"][1], PLATAFORMA["x"][1] + 0.02), (-0.62, 0.62), (-0.84, 0.84), mt["aluminio"])
    x0, x1 = PLATAFORMA["x"][1] + 0.02, m["x"][0]
    for y, z in ((-0.50, -0.70), (0.50, -0.70), (0.0, 0.66)):
        for d in (-0.16, 0.16):
            tubo(f"bipode_{y}_{z}_{d}", (x0, y + d, z), (x1, y, z), 0.022, mt["oro_pulido"])
    # nadir: la rendija por la que mira y la puerta del difusor (el cuadrado azul de la maqueta)
    parche("rendija", nadir, (0.68, 0.86), (-0.80, 0.42), mt["negro"], alto=0.006, bisel=0.0)
    parche("rendija_canto", (1, m["y"][0], -1), (0.68, 0.86), (-1.08, -0.80), mt["negro"], alto=0.006, bisel=0.0)
    parche("puerta_marco", nadir, (1.00, 1.47), (-0.64, -0.13), mt["oro_viejo"], alto=0.010)
    parche("puerta_difusor", nadir, (1.03, 1.44), (-0.61, -0.16), mt["osr_azul"], alto=0.016, bisel=0.004)
    # arriba: la manta de plata y los rastreadores de estrellas, en el borde del espacio profundo
    parche("manta_plata", cenit, (0.70, 1.56), (-0.12, 0.68), mt["plata"], alto=0.014)
    parche("manta_frente", frente, (-0.70, 0.30), (-1.00, -0.20), mt["oro_viejo"], alto=0.008)
    caja("soporte_str", (1.02, 1.42), (-0.90, -0.80), (0.28, 0.80), mt["cobre"], bisel=0.01)
    for i, (direccion, x, z) in enumerate((((0.35, -1, 0.85), 1.32, 0.66), ((-0.35, -1, 0.85), 1.12, 0.66), ((0.0, -1, 0.35), 1.22, 0.42))):
        rastreador(f"str_{i}", Vector((x, -0.90, z)), Vector(direccion).normalized(), mt)
    cilindro("cess_msi", (1.62, 0.05, 0.40), (1, 0, 0), 0.07, 0.03, mt["cobre"], lados=16)
    # espacio profundo: los radiadores de los planos focales
    parche("radiador_msi_1", espacio, (0.74, 1.20), (-0.98, -0.40), mt["osr"], tesela=TESELA_OSR)
    parche("radiador_msi_2", espacio, (1.26, 1.54), (-0.98, -0.58), mt["negro_mli"])
    vacio = bpy.data.objects.new("msi_ojo", None)
    vacio.location = OJO_MSI
    bpy.context.collection.objects.link(vacio)
    return vacio


def rastreador(nombre, base, eje, mt):
    """Un rastreador de estrellas: cuerpo de aluminio y parasol blanco, negro por dentro."""
    cilindro(nombre + "_cuerpo", base, eje, 0.12, 0.06, mt["aluminio"], lados=16)
    cilindro(nombre + "_parasol", base + eje * 0.12, eje, 0.16, 0.065, mt["blanco"], radio2=0.11, lados=24, tapas=False)
    cilindro(nombre + "_dentro", base + eje * 0.12, eje, 0.155, 0.062, mt["negro"], radio2=0.106, lados=24, tapas=False, dentro=True)
    cilindro(nombre + "_lente", base + eje * 0.12, eje, 0.005, 0.05, mt["lente"], lados=16)


def ala(mt):
    """El yugo y los tres paneles, alrededor del eje del SADM (Y). Con las celdas hacia +Z."""
    p = PANEL
    tubo("yugo_a", (-0.10, 0.0, 0), (-0.98, p["raiz"] - 0.03, 0), 0.024, mt["marco"], ala=True)
    tubo("yugo_b", (0.10, 0.0, 0), (0.98, p["raiz"] - 0.03, 0), 0.024, mt["marco"], ala=True)
    caja("yugo_raiz", (-p["largo"] / 2, p["largo"] / 2), (p["raiz"] - 0.06, p["raiz"] - 0.01), (-0.025, 0.025), mt["marco"], bisel=0.008, ala=True)
    for i in range(3):
        y0 = p["raiz"] + i * (p["ancho"] + p["hueco"])
        y1 = y0 + p["ancho"]
        caja(f"panel_{i}", (-p["largo"] / 2, p["largo"] / 2), (y0, y1), (-p["grueso"] / 2, p["grueso"] / 2), mt["dorso"], bisel=0.004, ala=True)
        lamina_celdas(f"celdas_{i}", y0, y1, p["grueso"] / 2 + 0.0008, mt["celdas"])
        if i < 2:
            for x in (-0.86, 0.86):
                caja(f"bisagra_{i}_{x}", (x - 0.06, x + 0.06), (y1 - 0.02, y1 + p["hueco"] + 0.02), (-0.018, 0.018), mt["negro"], bisel=0.006, ala=True)


def lamina_celdas(nombre, y0, y1, z, mat):
    """La cara de celdas de un panel: un plano con la textura entera (u a lo ancho, v a lo largo)."""
    bm = bmesh.new()
    l = PANEL["largo"] / 2
    vs = [bm.verts.new(c) for c in ((-l, y0, z), (-l, y1, z), (l, y1, z), (l, y0, z))]
    cara = bm.faces.new(vs)
    cara.normal_update()
    if cara.normal.z < 0:
        cara.normal_flip()
    uv = bm.loops.layers.uv.verify()
    for lazo in cara.loops:
        x, y = lazo.vert.co.x, lazo.vert.co.y
        lazo[uv].uv = ((y - y0) / (y1 - y0), (x + l) / (2 * l))
    return objeto(nombre, bm, mat, ala=True, tesela=None)


def unir(nombre, piezas):
    """Junta las piezas en una sola malla (una llamada de dibujo por material) y la suaviza por ángulo."""
    bpy.ops.object.select_all(action="DESELECT")
    for o in piezas:
        o.select_set(True)
    bpy.context.view_layer.objects.active = piezas[0]
    bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = o.data.name = nombre
    o.data.polygons.foreach_set("use_smooth", [True] * len(o.data.polygons))
    o.data.set_sharp_from_angle(angle=math.radians(40))
    return o


def construir():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mt = materiales()
    plataforma(mt)
    ojo = instrumento(mt)
    ala(mt)
    cuerpo = unir("cuerpo", [o for o, de_ala in PIEZAS if not de_ala])
    paneles = unir("paneles", [o for o, de_ala in PIEZAS if de_ala])
    pivote = bpy.data.objects.new("ala", None)
    pivote.location = SADM
    bpy.context.collection.objects.link(pivote)
    paneles.parent = pivote
    raiz = bpy.data.objects.new("sentinel2", None)
    bpy.context.collection.objects.link(raiz)
    for o in (cuerpo, pivote, ojo):
        o.parent = raiz


def exportar(destino):
    Path(destino).parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(destino), export_format="GLB", export_yup=False, export_apply=True,
                              export_image_format="JPEG", export_jpeg_quality=90, export_cameras=False,
                              export_lights=False, export_extras=False, export_draco_mesh_compression_enable=False)
    tris = sum(len(p.vertices) - 2 for o in bpy.data.objects if o.type == "MESH" for p in o.data.polygons)
    print(f"guardado {destino}: {Path(destino).stat().st_size / 1e6:.2f} MB, {tris} triángulos")


# ---------------------------------------------------------------- previas


def camara(nombre, posicion, objetivo, arriba, lente):
    cam = bpy.data.cameras.new(nombre)
    cam.lens = lente
    o = bpy.data.objects.new(nombre, cam)
    bpy.context.collection.objects.link(o)
    o.location = posicion
    adelante = (Vector(objetivo) - Vector(posicion)).normalized()
    derecha = adelante.cross(Vector(arriba)).normalized()
    o.rotation_euler = Matrix((derecha, derecha.cross(adelante), -adelante)).transposed().to_euler()
    return o


def mundo(tipo):
    w = bpy.data.worlds.new(tipo)
    if bpy.app.version < (5, 0, 0):
        w.use_nodes = True
    nodos, enlaces = w.node_tree.nodes, w.node_tree.links
    fondo = nodos["Background"]
    if tipo == "estudio":
        fondo.inputs["Color"].default_value = (0.85, 0.85, 0.85, 1)
        fondo.inputs["Strength"].default_value = 0.5
    else:
        # como la luz de satelliteLooks.ts: la Tierra abajo, más clara hacia el horizonte, y el espacio negro
        coords = nodos.new("ShaderNodeTexCoord")
        partes = nodos.new("ShaderNodeSeparateXYZ")
        rampa = nodos.new("ShaderNodeValToRGB")
        media = nodos.new("ShaderNodeMath")
        media.operation = "MULTIPLY_ADD"
        media.inputs[1].default_value = media.inputs[2].default_value = 0.5
        enlaces.new(coords.outputs["Generated"], partes.inputs["Vector"])
        enlaces.new(partes.outputs["Z"], media.inputs[0])
        enlaces.new(media.outputs["Value"], rampa.inputs["Fac"])
        r = rampa.color_ramp
        r.elements[0].position, r.elements[0].color = 0.0, (0.07, 0.12, 0.2, 1)
        r.elements[1].position, r.elements[1].color = 0.27, (0.3, 0.38, 0.5, 1)
        e = r.elements.new(0.276)
        e.color = (0.25, 0.45, 0.85, 1)
        e = r.elements.new(0.305)
        e.color = (0, 0, 0, 1)
        enlaces.new(rampa.outputs["Color"], fondo.inputs["Color"])
        fondo.inputs["Strength"].default_value = 1.0
    return w


def previas(carpeta):
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    escena = bpy.context.scene
    escena.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for tipo in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = tipo
            prefs.get_devices()
            if any(d.type == tipo for d in prefs.devices):
                for d in prefs.devices:
                    d.use = d.type == tipo
                escena.cycles.device = "GPU"
                break
        except TypeError:
            continue
    escena.cycles.samples = 96
    escena.cycles.use_denoising = True
    escena.render.resolution_x, escena.render.resolution_y = 1280, 960
    escena.view_settings.view_transform = "AgX"
    ala = bpy.data.objects["ala"]
    # el Sol de la pasada, en los ejes del satélite (coords.ts y orbit.ts: acimut 141,4°, elevación 65,2°, rumbo 193°)
    sol_local = Vector((0.260, 0.329, 0.908))
    vistas = {
        # como la maqueta: el nadir de frente, el MSI arriba y el ala a la derecha
        "maqueta": ("estudio", (4.8, 2.8, -7.6), (0.2, 1.0, -0.2), (1, 0, 0), 50, Vector((0.35, -0.5, -1.0))),
        # como el render de ESA: desde arriba y desde el espacio profundo
        "render_esa": ("orbita", (-2.4, -7.0, 6.4), (0.2, 1.2, 0.0), (0, 0, 1), 45, sol_local),
        # como el cierre (framings.ts, closingFraming): delante y por encima, mirando atrás
        "cierre": ("orbita", (19.1, -1.6, 8), (4.8, -6, -3.7), (0, 0, 1), 24, sol_local),
        # como la diapositiva de Sentinel-2 (sentinelFraming), con el norte arriba
        "sentinel": ("orbita", (19, 0, 40), (-1, -30, -60), (-0.974, -0.225, 0), 24, sol_local),
    }
    for nombre, (luz, posicion, objetivo, arriba, lente, sol) in vistas.items():
        ala.rotation_euler.y = math.radians(196 if nombre == "maqueta" else 16)  # la maqueta enseña las celdas
        escena.world = mundo(luz)
        for o in [o for o in bpy.data.objects if o.type in ("LIGHT", "CAMERA")]:
            bpy.data.objects.remove(o)
        lampara = bpy.data.lights.new("sol", "SUN")
        lampara.energy = 4.0 if luz == "orbita" else 3.0
        lampara.angle = math.radians(0.53 if luz == "orbita" else 8)
        if luz == "estudio":
            lampara.color = (1.0, 0.86, 0.68)
        o = bpy.data.objects.new("sol", lampara)
        bpy.context.collection.objects.link(o)
        o.rotation_euler = Vector((0, 0, 1)).rotation_difference(sol).to_euler()
        escena.camera = camara(nombre, posicion, objetivo, arriba, lente)
        escena.render.film_transparent = False
        escena.render.filepath = str(carpeta / f"{nombre}.png")
        bpy.ops.render.render(write_still=True)
        print("previa", escena.render.filepath)


def main():
    argumentos = sys.argv[sys.argv.index("--") + 1:]
    destino = argumentos[0]
    construir()
    exportar(destino)
    if "--previas" in argumentos:
        previas(argumentos[argumentos.index("--previas") + 1])


main()
