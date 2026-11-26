# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Genera las tablas de R05 sin medir, importar prototipos ni escribir archivos.

Desde la raíz del repositorio:
    uv run research/prototipos/r5-falsos-positivos/tablas.py
    uv run research/prototipos/r5-falsos-positivos/tablas.py --comprobar research/teledeteccion/falsos-positivos.md

Solo lee los JSON vecinos. La comprobación exige cada bloque completo, con sus
marcadores y sin normalizar espacios ni redondeos del documento.
"""

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVENTS = ("24jul", "26jul")
INPUTS = ("bandas", "png", "jpg90", "png60", "jpg60")
CATALOG_NAMES = {
    "contexto.borde_ems": "Borde de EMS",
    "fuego.fuego_activo": "Fuego activo",
    "oscuras.agua": "Agua",
    "oscuras.sombra_topografica": "Sombra topográfica",
    "oscuras.suelo_oscuro": "Suelo oscuro (dudoso)",
    "humo.sombra_humo": "Sombra de humo",
    "humo.sombra_nube": "Sombra según SCL",
    "cicatriz.ajeno_previa": "Incendio ya presente en la previa",
    "cicatriz.cicatriz_effis": "Cicatriz en EFFIS",
    "cicatriz.cicatriz_sin_effis": "Cicatriz sin EFFIS (dudosa)",
    "cicatriz.cicatriz_como_suelo": "Cicatriz que parece suelo",
    "cicatriz.fresco_posterior": "Quemado posterior a la previa (dudoso)",
    "suelo.urbano": "Urbano",
    "suelo.suelo_desnudo": "Suelo desnudo",
    "suelo.orilla_embalse": "Orilla descubierta",
    "suelo.cultivo_seco_en_previa": "Cultivo seco en la previa",
    "suelo.cultivo_cosechado_tras_previa": "Cultivo cosechado después",
    "suelo.pastizal_agostado": "Pasto agostado",
    "suelo.matorral_seco": "Matorral seco",
    "suelo.arbolado_sin_verde": "Arbolado sin verde (etiqueta mixta)",
    "oscuras.vaso_de_embalse": "Resto del vaso de embalse",
    "humo.humo_denso": "Humo denso",
    "humo.nube": "Nube según SCL",
    "humo.cirro": "Cirro según SCL",
    "humo.humo": "Humo tenue",
    "sin_explicar": "Sin explicar",
}
# Necesidades de los pasos: cadenas, tabla_umbrales y escala.lee_escala.
# Son rótulos explicativos; las cifras se leen de los JSON.
NEEDS = {
    "semilla_255_b8a": "Cinco bandas de los PNG; render por defecto",
    "semilla_255_b8a_salvo_jpeg_grueso": "Cinco bandas de los PNG; formato y escala",
    "destello": "Cinco bandas de los PNG o bandas en bruto; escala",
    "b12_b11": "Bandas en bruto con B11",
    "persistencia_swir": "Cinco bandas de los PNG y previa en bruto alineada",
    "superposicion_rellenar": "Dos PNG/JPG por defecto y barra de la descarga básica",
    "nbr_indefinido": "B8A y B12 de los PNG o bandas en bruto",
    "agua_worldcover_y_nbr_indefinido": "B8A y B12; WorldCover y georreferencia",
    "cercania_evento": "Cinco bandas de los PNG o bandas en bruto; escala",
    "roteta_sin_focos_sin_fuego": "Bandas en bruto con B11 y previa alineada",
    "componente_sin_carbon": "Cinco bandas de los PNG o bandas en bruto; fuego detectado. E2/E4 heredan E1/E3",
    "cierre_40m": "Máscara de área quemada y escala",
}


def read_json(name):
    return json.loads((HERE / f"{name}.json").read_text(encoding="utf-8"))


def number(value, decimals=1):
    if value is None:
        return "—"
    return f"{value:,.{decimals}f}".translate(str.maketrans({",": ".", ".": ","}))


def interval(values, decimals=1):
    low, high = min(values), max(values)
    return number(low, decimals) if low == high else f"{number(low, decimals)} a {number(high, decimals)}"


def pair(value):
    return f"{number(value['px'], 0)}/{number(value['componentes'], 0)}"


def table(headers, rows):
    def line(cells):
        return "| " + " | ".join(str(c).replace("|", "\\|").replace("\n", " ") for c in cells) + " |"
    return "\n".join([line(headers), line(["---"] * len(headers)), *(line(row) for row in rows)])


def block(name, headers, rows):
    return f"<!-- tabla:{name} -->\n{table(headers, rows)}\n<!-- /tabla:{name} -->"


def metrics(row):
    return [number(row["iou"], 3), number(100 * row["ce"]), number(100 * row["oe"]),
            number(row["area_err_pct"]), number(row["fp_fuera_ha"]), number(row["gris_ha"]),
            row["llamas_40m"], row["falso_fuego_fuera"]]


METRICS = ["IoU", "CE %", "OE %", "Error área %", "FP fuera ha", "Gris ha", "Llamas", "Falso fuego px/comp."]


def flatten_metrics(value):
    fire = value["fuego"]
    return value["quemado"] | {"llamas_40m": fire["llamas_40m"],
                               "falso_fuego_fuera": f"{number(fire['fp_fuera_px'], 0)}/{number(fire['fp_fuera_componentes'], 0)}"}


# Fórmulas y veredictos de §3; todas las cifras se obtienen de los JSON de familia.
FILTERS = {'suelo': [('suelo_claro_sin_fuego',
            'SC ∧ ¬F; rojizo A24; media adaptada de Roteta; suelo 0,10 heurístico del BAI',
            '1–4',
            'bandas',
            'Alternativa (fuera de la cadena por el criterio): quita más del 1 % del quemado de EMS fuera de '
            'muestra; véase §4.'),
           ('suelo_claro',
            'SC; mismo origen',
            '1–4',
            'bandas',
            'Descartar; la versión protegida conserva mejor el frente.'),
           ('suelo_claro_o_swir1_sin_fuego',
            '(SC o B11 > 0,383) ∧ ¬F; B11 A24',
            '3–4',
            'bandas',
            'Alternativa (fuera de la cadena por el criterio): quita más del 1 % del quemado de EMS fuera de '
            'muestra; véase §4.'),
           ('suelo_claro_o_swir1', 'SC o B11 > 0,383; A24', '3–4', 'bandas', 'Descartar; elimina fuego.'),
           ('swir1_alto_sin_fuego',
            'B11 > 0,383 ∧ ¬F; A24',
            '3–4',
            'bandas',
            'Opcional; aporta menos que la unión.'),
           ('swir1_alto', 'B11 > 0,383; A24', '3–4', 'bandas', 'Descartar; falta proteger las llamas.'),
           ('nir_sobre_media_sin_fuego',
            'B8A > media(B8A) ∧ ¬F; adaptación de Roteta',
            '1–4',
            'bandas',
            'Opcional; casi todo lo que quita ya lo quita SC protegido.'),
           ('nir_sobre_media',
            'B8A > media(B8A); Roteta',
            '1–4',
            'bandas',
            'Descartar; preferir la protección.'),
           ('mirbi_bajo',
            'MIRBI < 1,664; A24',
            '3–4',
            'bandas',
            'Descartar; inestable y pierde quemado bajo humo.'),
           ('nbr2_alto',
            'NBR2 > 0,083; A24',
            '3–4',
            'bandas',
            'Descartar; gran pérdida oculta en la zona gris.'),
           ('dnbr_o_suelo_claro_sin_fuego',
            '(dNBR < 0,1 o SC) ∧ ¬F; EFFIS/Key y Benson + A24',
            '2, 4',
            'bandas',
            'Alternativa (fuera de la cadena por el criterio): quita más del 1 % del quemado de EMS fuera de '
            'muestra; véase §4.'),
           ('dnbr_o_suelo_claro',
            'dNBR < 0,1 o SC; mismo origen',
            '2, 4',
            'bandas',
            'Descartar; la versión protegida también queda fuera por el criterio.'),
           ('dnbr_bajo',
            'dNBR < 0,1; EFFIS y Llorens, sin ajuste',
            '2, 4',
            'bandas',
            'Alternativa (fuera de la cadena por el criterio): el dNBR solo también supera el 1 % en las '
            'cuatro entradas de E2; véase §4.'),
           ('nir_sin_caida', 'ΔB8A > −0,01; Roteta', '2, 4', 'bandas', 'Opcional; redundante con dNBR.'),
           ('worldcover_suelo',
            'Clases 40, 50 y 60; WorldCover 2021',
            '2, 4',
            'bandas',
            'Opcional sin previa; cultivos y urbano también arden.'),
           ('nbr_previa_bajo',
            'NBR previo < 0,1; heurística sin fuente',
            '2, 4',
            'bandas',
            'Descartar; el pasto seco también arde.'),
           ('roteta_sin_focos_sin_fuego',
            'Incumplir HCBP ∧ ¬F; seis condiciones de Roteta, sin ajustar',
            '4',
            'bandas',
            'Usar en E4; coste en zona gris explícito en §5.'),
           ('roteta_sin_focos', 'Incumplir HCBP; Roteta', '4', 'bandas', 'Descartar; preferir protección.'),
           ('dnbr2_bajo', 'NBR2 previo−actual < 0,05; Roteta', '4', 'bandas', 'Opcional; Roteta lo supera.'),
           ('dmirbi_bajo', 'ΔMIRBI < 0,25; Roteta', '4', 'bandas', 'Opcional; ya está en HCBP.'),
           ('brillo_visible', 'V > 0,143; A24', '1–4', 'bandas', 'Descartar; no transfiere al 26 jul.'),
           ('nir_alto', 'B8A > 0,184; A24', '1–4', 'bandas', 'Descartar; pierde quemado el 26 jul.'),
           ('ndvi_alto',
            'nd(B8A,B04) > 0,430; A24',
            '1–4',
            'bandas',
            'Descartar; limpia poco y omite quemado.'),
           ('swir_rojo_bajo', 'B12/B04 < 1,246; A24', '1–4', 'bandas', 'Descartar; escasa reducción de FP.')],
 'cicatriz': [('dnbr<0,1',
               'dNBR < 0,1; Key y Benson vía EFFIS',
               '2, 4',
               'bandas',
               'Alternativa (fuera de la cadena por el criterio): el dNBR solo también supera el 1 % en las '
               'cuatro entradas de E2; véase §4.'),
              ('previa_ya_quemada',
               'NBR previo < −0,1; detector de R09',
               '2, 4',
               'bandas',
               'Descartar; necesita lo mismo que dNBR y deja más FP.'),
              ('componente_sin_carbon',
               'Componente sin frente, mitad de píxeles con BAI < 0,3·mediana del frente; ajuste del 24 jul '
               'con previa/EFFIS, sin EMS',
               '1–4',
               'bandas',
               'Usar; limpiar antes el fuego. Sin frente no actúa. E2/E4 lo heredan de E1/E3 en todas sus entradas.'),
              ('lejos_del_frente_1km',
               'Distancia > 1 km; ajustado con EMS el 24 jul',
               '1–4',
               'bandas',
               'Opcional, fuera de la cadena: el 26 jul pierde 135 ha TP; requiere escala.'),
              ('lejos_del_frente_2km',
               'Distancia > 2 km; mismo barrido',
               '1–4',
               'bandas',
               'Descartar; conserva buena parte de El Barraco y las cicatrices.'),
              ('bai<30',
               'BAI < 30; ajuste el 26 jul, contraste el 24',
               '1–4',
               'bandas',
               'Descartar; limpia suelo, pocas cicatrices.'),
              ('bai<80', 'BAI < 80; ajuste el 24 jul', '1–4', 'bandas', 'Descartar; no transfiere al 26 jul.'),
              ('dnbr<0,27',
               'dNBR < 0,27; límite de severidad baja, Key y Benson',
               '2, 4',
               'bandas',
               'Descartar; borra quemado de baja severidad.'),
              ('lejos_1km_y_sin_carbon',
               'Unión de las dos máscaras; umbrales anteriores',
               '1–4',
               'bandas',
               'Descartar; carbón solo lo supera.')],
 'oscuras': [('nbr_indefinido',
              'B8A+B12 < 0,1; mayor valor redondo sin TP el 24 jul, contraste el 26',
              '1–4',
              'bandas',
              'Usar; elimina el cociente oscuro inestable.'),
             ('agua_worldcover_y_nbr_indefinido',
              'Anterior o WorldCover 80; mapa de 2021',
              '2, 4',
              'bandas',
              'Usar; añade el vaso seco; requiere georreferencia.'),
             ('agua_worldcover',
              'WorldCover 80; sin ajuste',
              '2, 4',
              'bandas',
              'Opcional; no ve cambios posteriores al mapa.'),
             ('ndwi_03',
              'nd(B03,B8A) > 0,3; aproximación al 0,337 de Xu en Fuzhou',
              '1–4',
              'bandas',
              'Descartar; no mejora la suma de bandas.'),
             ('ndwi_mcfeeters',
              'nd(B03,B8A) > 0; McFeeters',
              '1–4',
              'bandas',
              'Descartar; también borra carbón con humo.'),
             ('mndwi_xu',
              'nd(B03,B11) > 0; Xu',
              '3–4',
              'bandas',
              'Descartar; pierde TP sin mejora suficiente.'),
             ('agua_scl', 'SCL = 6; Sen2Cor', '3–4', 'bandas', 'Descartar; llama agua al carbón.'),
             ('sombra_scl', 'SCL = 2; Sen2Cor', '3–4', 'bandas', 'Descartar; elimina la cicatriz.'),
             ('cos_i_bajo',
              'cos(i) < 0,6; geometría solar, MDT y sol',
              '2, 4',
              'bandas',
              'Descartar; ladera menos iluminada no equivale a sombra.'),
             ('scs_c',
              'ρ corregida = ρ·(cos pendiente·cos cenit+C)/(cos i+C); C de regresión propia',
              '2, 4',
              'bandas',
              'Descartar; no hay sombra que corregir; necesita MDT y sol.')],
 'humo': [('scl_nubes', 'SCL 8, 9, 10; Sen2Cor', '3–4', 'bandas', 'Descartar; elimina quemado bajo humo.'),
          ('scl_sombra_nubes', 'SCL 3; Sen2Cor', '3–4', 'bandas', 'Descartar; mezcla sombra, humo y embalse.'),
          ('humo_hot',
           'Residuo azul = B02−(a+m·B04) > 0,05; recta p20 en 24 tramos, umbral sobre ruido azul, sin EMS',
           '1–4',
           'bandas',
           'Descartar como filtro; usar como capa de zona oculta.'),
          ('sombra_humo_color',
           'B02 < 0,6·(a+m·B04); atenuación física con espesor supuesto',
           '1–4',
           'bandas',
           'Descartar; quita más TP que FP.'),
          ('sombra_humo_geometria',
           'Anterior y proyección HOT con altura 0,5–5 km; Val Martin, sol y paso de 80 m',
           '2, 4',
           'bandas',
           'Descartar; no resuelve la confusión espectral.'),
          ('sombra_humo_previa',
           'k02 < 0,6; k04 > 1,3·k02; k8A < 0,95; B12 cae; dNBR < 0,27. k = actual/previa; física y EFFIS',
           '2, 4',
           'bandas',
           'Descartar; mejora pequeña y no transfiere.'),
          ('scl_nubes_fuego',
           'Quitar SCL 8–10 al fuego; Sen2Cor',
           '3–4',
           'bandas',
           'Descartar; pierde una llama el 24 jul.'),
          ('scl_sombra_nubes_fuego',
           'Quitar SCL 3 al fuego; Sen2Cor',
           '3–4',
           'bandas',
           'Descartar; elimina fuego sin limpiar FP.'),
          ('humo_hot_fuego',
           'Quitar residuo azul > 0,05 al fuego; misma calibración',
           '1–4',
           'bandas',
           'Descartar; oculta gran parte del fuego.')],
 'contexto': [('cercania_evento',
               'Componentes a > 5 km del ancla; radio ajustado el 26 jul, contraste el 24; ancla final de §4',
               '1–4',
               'bandas',
               'Usar condicionada al incendio principal; necesita escala.'),
              ('histeresis_nbr',
               'Conservar componentes con semilla NBR < −0,3; escenas sin incendio',
               '1–4',
               'bandas',
               'Opcional; fuera de la cadena por pérdida de señal débil.'),
              ('histeresis_y_cercania',
               'Unión de exclusiones anteriores',
               '1–4',
               'bandas',
               'Opcional; acumula sus pérdidas.'),
              ('histeresis_cercania_y_cierre',
               'Anteriores y cierre 3×3; heurística morfológica',
               '1–4',
               'bandas',
               'Opcional como alternativa; la integración separa cierre y prescinde de histéresis.'),
              ('cierre_3x3',
               'Dilatación seguida de erosión 3×3; sin ajuste',
               '1–4',
               'bandas',
               'Opcional; a 60 m sobreestima área. Preferir radio físico de §4.'),
              ('cercania_y_cierre',
               'Cercanía y cierre 3×3',
               '1–4',
               'bandas',
               'Opcional; conserva más FP que la cadena final.'),
              ('tamano_14px',
               'Eliminar componentes < 14 px; MMU declarada por EMS',
               '1–4',
               'bandas',
               'Descartar; escala frágil y efecto pequeño.'),
              ('tamano_0,56ha',
               'Eliminar componentes < 0,56 ha; misma MMU',
               '1–4',
               'bandas',
               'Descartar; efecto insuficiente. EMS no aplica de hecho esa MMU.'),
              ('apertura_3x3',
               'Erosión y dilatación 3×3; heurística',
               '1–4',
               'bandas',
               'Descartar; borra área real.'),
              ('apertura_y_cierre_3x3',
               'Apertura seguida de cierre; heurística',
               '1–4',
               'bandas',
               'Descartar en la cadena; el cierre no justifica la pérdida de la apertura.'),
              ('conexion_fuego',
               'Sin fuego a ≤ 40 m; tolerancia de R09',
               '1–4',
               'bandas',
               'Descartar; lo quemado puede estar lejos del frente.'),
              ('forma_delgada',
               'Componente ≥ 14 px sin núcleo 3×3; heurística',
               '1–4',
               'bandas',
               'Descartar; también hay quemado estrecho.'),
              ('fuego_tamano_4px',
               'Componente de fuego < 4 px; heurística',
               '1–4',
               'bandas',
               'Descartar; pierde llamas.'),
              ('fuego_sin_quemado',
               'Componente unido con < 14 px quemados sin fuego; heurística',
               '1–4',
               'bandas',
               'Descartar; pierde focos reales.'),
              ('fuego_lejos',
               'Fuego a > 5 km del mayor quemado; mismo radio de cercanía',
               '1–4',
               'bandas',
               'Descartar; elimina frentes separados.'),
              ('fuego_sin_minimo_2px',
               'Retirar la criba de 2 px del benchmark',
               '1–4',
               'bandas',
               'Opcional solo PNG grueso; el 26 jul `png60` recupera 10/22 → 13/22 llamas.')],
 'fuego': [('semilla_255_b8a',
            'B12 = 255 solo con B8A ≤ 0,30; ajuste del PNG del 24 jul con bandas, sin EMS',
            '1–2',
            'png',
            'Usar según formato (§4); frágil, elimina también fuego real.'),
           ('destello',
            'Visible ≥ 1 en holgura cuadrada ceil(40/m_por_px); hasta 56,6 m en diagonal a 20 m/px',
            '1–4',
            'png',
            'Usar; complementa la semilla y B12/B11.'),
           ('b12_b11',
            'Conservar componente con algún B12 ≥ 1,4·B11; HOTMAP vía de Almeida Pereira',
            '3–4',
            'bandas',
            'Usar; discrimina reflexión sin emisión.'),
           ('persistencia_swir',
            'B12 previo ≥ 0,35, dilatado 1 px; benchmark y desfase R07',
            '2, 4',
            'png',
            'Usar en E2; descartar en cadena E4: con bandas solo quita fuego real.'),
           ('contexto_quemado',
            'Sin quemado a ≤ 3 px; heurística de vecindad',
            '1–4',
            'png',
            'Descartar; apenas limpia.'),
           ('tamano_3px',
            'Componente < 3 px; heurística',
            '1–4',
            'png',
            'Descartar; pierde llamas con JPEG y a 60 m.'),
           ('nhi',
            'Conservar si L12 > L11 o L11 > L8A; Marchese; L proporcional a ρ·E solar',
            '3–4',
            'bandas',
            'Descartar; pierde fuego. Se aplica a L2A aunque el artículo usa radiancia TOA.'),
           ('persistencia_fuego',
            'Fuego en previa a ≤ 2 px; adaptación de persistencia, sin ajuste EMS',
            '2, 4',
            'png',
            'Descartar; no elimina píxeles; no valida DAFI.'),
           ('urbano_worldcover',
            'WorldCover = 50; sin ajuste',
            '2, 4',
            'png',
            'Opcional si falta previa; elimina fuego en interfaz urbana.'),
           ('combinado_e1',
            'Semilla + destello; umbrales anteriores',
            '1–2',
            'png',
            'Usar con la decisión de formato de §4.'),
           ('combinado_e3', 'B12/B11 + destello', '3–4', 'bandas', 'Usar en E3 y E4.'),
           ('combinado_e2_e4',
            'Semilla + destello + persistencia',
            '2, 4',
            'png',
            'Opcional; en E2 quitar semilla con JPEG grueso.'),
           ('combinado_e4',
            'B12/B11 + destello + persistencia',
            '4',
            'bandas',
            'Descartar en cadena final; persistencia no aporta FP con bandas.')]}


def filter_tables():
    """Cada magnitud y fecha en su columna; área quemada y fuego se leen de su propio detector."""
    output = {}
    for family, filters in FILTERS.items():
        source = read_json(f"resultados_{family}")
        measurements = source["medidas" if family == "oscuras" else "filtros"]
        burned, fire = [], []
        for step, formula, scenarios, variant, verdict in filters:
            values = [measurements[e][variant][step] for e in EVENTS]
            base = [measurements[e][variant]["base"] for e in EVENTS]
            prefix = [f"`{step}`", formula, scenarios, variant]
            if "quemado" in values[0]:
                numbers = [number(v["quemado"]["fp_fuera_ha"]) for v in values]
                for key, factor, decimals in (("iou", 1, 3), ("ce", 100, 2), ("oe", 100, 2)):
                    numbers += [number(factor * (v["quemado"][key] - b["quemado"][key]), decimals)
                                for v, b in zip(values, base, strict=True)]
                burned.append(prefix + numbers + [verdict])
            else:
                numbers = [number(v["fuego"][key], 0) for key in ("fp_fuera_px", "fp_fuera_componentes")
                           for v in values]
                fire.append(prefix + numbers + [v["fuego"]["llamas_40m"] for v in values] + [verdict])
        common = ["Filtro", "Fórmula, umbral y origen", "Esc.", "Entrada"]
        for detector, rows, columns in (
            ("quemado", burned, ["FP fuera 24 ha", "FP fuera 26 ha", "ΔIoU 24", "ΔIoU 26",
                                  "ΔCE 24 pp", "ΔCE 26 pp", "ΔOE 24 pp", "ΔOE 26 pp"]),
            ("fuego", fire, ["FP 24 px", "FP 26 px", "FP 24 comp.", "FP 26 comp.", "Llamas 24", "Llamas 26"]),
        ):
            if rows:
                name = f"filtros-{family}-{detector}"
                output[name] = block(name, common + columns + ["Veredicto y motivo"], rows)
    return output


def criterion_tables(chain):
    output = {}
    condition_label = lambda c: "JPEG o píxel >40 m" if c == "jpeg_o_pixel_mayor_40m" else "Todas"
    rows = [[s, " → ".join(f"`{p}`" for p in c["fuego"]),
             " → ".join(f"`{p}`" + (f" ({condition_label(c['condiciones'][p])})"
                                     if p in c.get("condiciones", {}) else "")
                        for p in c["quemado"])] for s, c in chain["cadenas"].items()]
    output["cadenas-recomendadas"] = block("cadenas-recomendadas", ["Esc.", "Fuego", "Área quemada; cierre en segunda fila"], rows)
    rows = []
    for scenario, steps in chain["criterio_por_paso"].items():
        for step, value in steps.items():
            if value["detector"] == "fuego":
                continue
            worst = max(value["fuera_de_muestra"], key=lambda x: x["quita_quemado_ems_pct"])
            events = value["eventos"]
            rows.append([scenario, f"`{step}`", value["tipo"], condition_label(value.get("condicion")),
                         *(number(max(x["quita_fp_fuera_ha"] for x in events if x["fecha"] == e)) for e in EVENTS),
                         *(number(max(x["baja_ce_puntos"] for x in events if x["fecha"] == e), 2) for e in EVENTS),
                         number(max(x["sube_oe_puntos"] for x in events), 2),
                         f"{worst['fecha'].split('/')[-1]} {worst['entrada']}",
                         number(worst["quita_quemado_ems_ha"], 2), number(worst["quemado_ems_ingenuo_ha"], 2),
                         number(worst["quita_quemado_ems_pct"], 4), "OK" if value["cumple"] else "NO"])
    output["criterio-por-paso"] = block("criterio-por-paso", ["Esc.", "Paso", "Tipo", "Entradas medidas", "Máx. FP quitado 24 ha",
        "Máx. FP quitado 26 ha", "Máx. baja CE 24 pp", "Máx. baja CE 26 pp", "Máx. sube OE pp",
        "Peor caso fuera de muestra", "Quemado quitado ha", "Quemado ingenuo ha", "Pérdida %", "a y b"], rows)
    rows = []
    for scenario, steps in chain["criterio_por_paso"].items():
        for step, value in steps.items():
            if value["detector"] != "fuego":
                continue
            events = value["eventos"]
            worst = max(value["fuera_de_muestra"], key=lambda x: x["quita_quemado_ems_pct"])
            rows.append([scenario, f"`{step}`", value["tipo"],
                         *(max(x["quita_falso_fuego_px"] for x in events if x["fecha"] == e) for e in EVENTS),
                         max(x["quita_llamas_ems"] for x in events), number(max(x["sube_oe_puntos"] for x in events), 2),
                         f"{worst['fecha'].split('/')[-1]} {worst['entrada']}",
                         number(worst["quita_quemado_ems_ha"], 2), number(worst["quita_quemado_ems_pct"], 4),
                         "OK" if value["cumple"] else "NO"])
    output["criterio-piezas-fuego"] = block("criterio-piezas-fuego", ["Esc.", "Paso", "Tipo", "Máx. falso fuego quitado 24 px",
        "Máx. falso fuego quitado 26 px", "Máx. llamas perdidas", "Máx. sube OE pp", "Peor caso fuera de muestra",
        "Quemado quitado ha", "Pérdida %", "a y b"], rows)
    rows = []
    for scenario, variant in (("2", "png"), ("4", "bandas")):
        value = chain["criterio_por_paso"][scenario]["componente_sin_carbon"]
        for record in value["fuera_de_muestra"]:
            if record["entrada"] == variant:
                rows.append([scenario, record["fecha"].split("/")[-1], variant, value["tipo"],
                             number(record["quita_quemado_ems_ha"], 2), number(record["quemado_ems_ingenuo_ha"], 2),
                             number(record["quita_quemado_ems_pct"], 4), number(record["quita_fp_fuera_ha"])])
    output["coste-carbon-heredado"] = block("coste-carbon-heredado", ["Esc.", "Fecha", "Entrada", "Tipo",
        "Quemado EMS quitado ha", "Quemado ingenuo ha", "Pérdida %", "FP quitado ha"], rows)
    rows = []
    for name, value in chain["criterio_alternativas"].items():
        if name == "2_carbon_solo_jpeg_o_grueso":
            continue  # La comparación inversa se publica debajo: evita mezclar quitar y añadir el carbón.
        variant = "bandas" if name.startswith("3+") else "png"
        events = [next(x for x in value["eventos"] if x["fecha"] == e and x["entrada"] == variant) for e in EVENTS]
        worst = max(value["fuera_de_muestra"], key=lambda x: x["quita_quemado_ems_pct"])
        rows.append([f"`{name}`", variant,
                     *(number(x["delta_iou"], 3) for x in events),
                     *(number(x["baja_ce_puntos"], 2) for x in events),
                     f"{worst['fecha'].split('/')[-1]} {worst['entrada']}", number(worst["quita_quemado_ems_ha"], 2),
                     number(worst["quita_quemado_ems_pct"], 4), number(worst["quita_fp_fuera_ha"])])
    output["alternativas-criterio"] = block("alternativas-criterio", ["Alternativa añadida", "Entrada eventos",
        "ΔIoU 24", "ΔIoU 26", "Baja CE 24 pp", "Baja CE 26 pp", "Peor caso fuera de muestra",
        "Quemado quitado ha", "Pérdida %", "FP quitado allí ha"], rows)
    restricted = chain["alternativas"]["2_carbon_solo_jpeg_o_grueso"]["resultados"]
    rows = []
    for event in EVENTS:
        for label, alt_key, row_key in (("filtros", "filtros_de_fp", "filtros_de_fp"),
                                        ("filtros + cierre", "metricas", "filtros_y_cierre")):
            before = restricted[event]["png"][alt_key]["quemado"]
            after = chain["cadenas"]["2"]["resultados"][event]["png"][row_key]["quemado"]
            rows.append([event, label, number(before["fp_fuera_ha"]), number(after["fp_fuera_ha"]),
                         number(before["ce"] * 100), number(after["ce"] * 100),
                         number(before["oe"] * 100), number(after["oe"] * 100),
                         number(before["iou"], 3), number(after["iou"], 3)])
    output["e2-carbon-antes-despues"] = block("e2-carbon-antes-despues", ["Fecha", "Fila PNG", "FP antes ha", "FP ahora ha",
        "CE antes %", "CE ahora %", "OE antes %", "OE ahora %", "IoU antes", "IoU ahora"], rows)
    values = chain["criterio_alternativas"]["2+dnbr_bajo"]["fuera_de_muestra"]
    rows = []
    for variant in ("png", "jpg90", "png60", "jpg60"):
        worst = max((x for x in values if x["entrada"] == variant), key=lambda x: x["quita_quemado_ems_pct"])
        rows.append([variant, worst["fecha"].split('/')[-1], number(worst["quita_quemado_ems_ha"], 2),
                     number(worst["quemado_ems_ingenuo_ha"], 2), number(worst["quita_quemado_ems_pct"], 4)])
    output["dnbr-criterio"] = block("dnbr-criterio", ["Entrada E2", "Peor fecha", "Quemado quitado ha",
                                                     "Quemado ingenuo ha", "Pérdida %"], rows)
    return output


def generate_tables():
    chain = read_json("resultados_cadena")
    robustness = read_json("resultados_robustez")
    gray = read_json("resultados_zona_gris")
    baseline = read_json("linea_base")
    fire = read_json("resultados_fuego")
    output = filter_tables() | criterion_tables(chain)
    catalog_inputs = [(event, variant) for event in EVENTS for variant in ("bandas", "png", "jpg60")]
    for zone in ("dominio", "fuera", "gris"):
        zones = [chain["catalogo"][e][v]["quemado"][zone] for e, v in catalog_inputs]
        rows = [[label, *(f"{number(z['ha'].get(key, 0))} / {number(z['pct'].get(key, 0))}" for z in zones)]
                for key, label in CATALOG_NAMES.items()
                if any(key in z["ha"] for z in zones)]
        rows.append(["Total ha", *(number(z["total_ha"]) for z in zones)])
        name = f"catalogo-{zone}"
        output[name] = block(name, ["Tipo (ha / %)", *(f"{e} {v}" for e, v in catalog_inputs)], rows)
    rows = [[e, v, *metrics(flatten_metrics(baseline[e][v]))] for e in EVENTS for v in INPUTS]
    output["base"] = block("base", ["Fecha", "Entrada", *METRICS], rows)
    rows = []
    for row in chain["dos_filas"]["tabla"]:
        for key, label in (("filtros_de_fp", "filtros de FP"), ("filtros_y_cierre", "filtros + cierre")):
            rows.append([row["escenario"], row["evento"], row["entrada"], label, *metrics(row[key])])
    output["dos-filas"] = block("dos-filas", ["Esc.", "Fecha", "Entrada", "Fila", *METRICS], rows)
    rows = []
    fire_types = ("semilla_255", "artefacto_8bit", "destello_especular", "paneles_solares", "otro_fuego_real")
    for event in EVENTS:
        for variant in ("bandas", "png", "jpg90"):
            values = fire["catalogo"][event][variant]["fuera_de_ems"]
            rows.append([event, variant, *(number(values[k], 2) for k in fire_types)])
    for variant in ("bandas", "png", "jpg90"):
        scenes = chain["fuego_sin_incendio_total"]["escenas"]
        rows.append(["Seis controles", variant,
                     *(number(sum(fire["escenas_sin_incendio"][s][variant]["fuera_de_ems"][k]
                                  for s in scenes), 2) for k in fire_types)])
    output["fuego-tipos"] = block("fuego-tipos", ["Fecha o grupo", "Entrada", "Semilla 255 ha", "Artefacto 8 bits ha",
                                                        "Destello ha", "Panel ha", "Otro fuego real ha"], rows)
    rows = []
    for variant in INPUTS:
        values = chain["fuego_sin_incendio_total"][variant]
        rows.append([variant, pair(values["ingenuo"]),
                     *(pair(values[f"escenario_{s}"]) if f"escenario_{s}" in values else "—" for s in (1, 2, 3, 4))])
    output["fuego-tranquilas"] = block("fuego-tranquilas", ["Entrada", "Ingenuo px/comp.", "E1", "E2", "E3", "E4"], rows)
    rows = []
    for group in ("fuego_sin_incendio", "fuego_otro_incendio"):
        for scene, values in chain[group].items():
            rows.append([scene.split("/")[-1], "Control" if group == "fuego_sin_incendio" else "Otro incendio",
                         *(pair(values[v]["ingenuo"]) for v in INPUTS)])
    output["fuego-escenas"] = block("fuego-escenas", ["Escena", "Grupo", *INPUTS], rows)
    rows = []
    unseen = chain["fuera_de_muestra"]
    for scene in unseen["fechas"] + unseen["tres_cantos"]:
        values = unseen[scene]
        for scenario in (1, 2, 3, 4):
            variants = [v for v in INPUTS if v in values and f"escenario_{scenario}" in values[v]]
            if not variants:
                continue
            stages = [[values[v][f"escenario_{scenario}"][stage] for v in variants]
                      for stage in ("filtros_de_fp", "filtros_y_cierre")]
            rows.append([scene.split("/")[-1], scenario, ", ".join(variants),
                         interval([values[v]["ingenuo"]["fp_fuera_ha"] for v in variants]),
                         *(interval([x[field] for x in stage]) for stage in stages
                           for field in ("fp_fuera_ha", "quemado_ref_pct_del_ingenuo"))])
    output["fuera-muestra"] = block("fuera-muestra", ["Escena", "Esc.", "Entradas del rango", "FP ingenuo ha",
                                                       "FP filtros ha", "Ref. conservada %", "FP + cierre ha", "Ref. + cierre %"], rows)
    rows = []
    for variant in ("analitica_png", "basica_png", "basica_jpg"):
        for stage in ("ingenuo", "escenario_1", "escenario_2"):
            rows.append([variant, stage.replace("escenario_", "E"),
                         *metrics(flatten_metrics(chain["exportacion_real"][stage][variant]))])
    output["exportaciones"] = block("exportaciones", ["Exportación", "Cadena con cierre", *METRICS], rows)
    rows = []
    for step, needs in NEEDS.items():
        scenarios = [s for s, c in chain["cadenas"].items() if step in c["fuego"] + c["quemado"]]
        if not scenarios:
            raise ValueError(f"Paso sin cadena: {step}")
        rows.append([f"`{step}`", needs, ", ".join(scenarios),
                     "Condicionada al incendio principal" if step == "cercania_evento" else
                     "Segunda fila; opcional" if step == "cierre_40m" else "Usar con las condiciones de §4"])
    output["escenario-paso"] = block("escenario-paso", ["Paso", "Necesita", "Cadenas recomendadas", "Condición"], rows)
    rows = []
    for row in robustness["sensibilidad"]["tabla"]:
        if row["veredicto"] != "frágil":
            continue
        lower, upper = row["×0,8"], row["×1,2"]
        # El cierre solo existe en la segunda fila; los demás se leen sin él.
        stage = "filtros_y_cierre" if row["paso"] == "cierre_40m" else "filtros_de_fp"
        a, b = lower[stage], upper[stage]
        rows.append([row["escenario"], f"`{row['paso']}` / {row['umbral']}", number(row["nominal"], 3),
                     f"{number(lower['valor'], 3)} / {number(upper['valor'], 3)}",
                     interval(a["ce_puntos"], 2), interval(a["oe_puntos"], 2), interval(a["llamas"], 0),
                     interval(b["falso_fuego_fuera_px"], 0)])
    output["umbrales-fragiles"] = block("umbrales-fragiles", ["Esc.", "Paso / umbral", "Nominal", "×0,8 / ×1,2",
                                                              "ΔCE pp ×0,8", "ΔOE pp ×0,8", "Δllamas ×0,8", "Δfalso fuego px ×1,2"], rows)
    rows = []
    for step, value in gray["conclusiones"].items():
        action = "anadido" if step == "cierre_40m" else "quitado"
        correction = value[f"quemado_{action}_corregido_por_la_pureza_ha"]
        purity = value["pureza_por_caso_rango"]
        rows.append([f"`{step}`", "Alternativa" if value.get("alternativa") else "Cadena",
                     "Añade" if action == "anadido" else "Quita",
                     interval(value[f"quemado_{action}_ha"]), interval([100 * x for x in purity]) if purity is not None else "—",
                     interval(correction) if correction is not None else "No estimable",
                     interval(value[f"fp_{action}_ha"]), interval(value[f"dudoso_{action}_ha"]), value["casos_sin_pureza"]])
    output["zona-gris"] = block("zona-gris", ["Paso", "Uso", "Acción", "Quemado ha", "Pureza por caso %",
                                              "Quemado corregido ha", "FP ha", "Dudoso ha", "Casos sin pureza"], rows)
    rows = []
    calibration = gray["verdad"]["calibracion_en_el_dominio"]["por_clase"]
    gray_classes = gray["verdad"]["resumen"]["zona_gris"]["clase"]
    for item in gray["clases"]:
        value = calibration.get(item["clase"], {})
        rows.append([f"`{item['clase']}`", item["grupo"], number(value.get("ha")),
                     number(100 * value["frac_m0_quemado"], 2) if value else "—",
                     number(gray_classes.get(item["clase"], 0))])
    output["gris-calibracion"] = block("gris-calibracion", ["Clase (sin M0)", "Grupo", "Dominio ha",
                                                           "Quemado de M0 %", "Zona gris ha"], rows)
    rows = []
    for scenario, variants in gray["puntuacion"].items():
        variant = "png" if "png" in variants else "bandas"
        for stage, label, action in (("filtros_de_fp_menos_ingenuo", "Filtros: quitan", "quitado"),
                                     ("cierre_menos_filtros_de_fp", "Cierre: añade", "anadido")):
            value = variants[variant]["cadena"][stage]
            corrected = next(x["quemado_corregido_ha"] for x in gray["conclusion_cadenas"][stage]["correccion_por_caso"]
                             if str(x["escenario"]) == scenario and x["entrada"] == variant)
            rows.append([scenario, variant, label, number(value["quemado"][action]), number(corrected),
                         number(value["fp"][action]), number(value["dudoso"][action])])
    output["gris-cadenas"] = block("gris-cadenas", ["Esc.", "Entrada", "Cambio", "Quemado ha",
                                                   "Quemado corregido ha", "FP ha", "Dudoso ha"], rows)
    rows = [[r["evento"], r["caso"], r["lectura"], *metrics(r["filtros_y_cierre"])]
            for r in robustness["casos"]["resumen"]["tabla"]]
    output["casos-robustez"] = block("casos-robustez", ["Fecha", "Caso", "Lectura (con cierre)", *METRICS], rows)
    rows = []
    for assumption, stages in robustness["escala"]["resumen"]["menos_correcta"].items():
        for stage, label in (("filtros_de_fp", "Filtros"), ("filtros_y_cierre", "Con cierre")):
            value = stages[stage]
            rows.append([assumption, label, interval(value["iou"], 3), interval(value["ce_puntos"], 2),
                         interval(value["oe_puntos"], 2), interval(value["fp_fuera_ha"]), interval(value["llamas"], 0)])
    output["escala-robustez"] = block("escala-robustez", ["Escala supuesta", "Fila", "ΔIoU", "ΔCE pp",
                                                         "ΔOE pp", "ΔFP fuera ha", "Δllamas"], rows)
    rows = [[name, *(number(value[key], 2) for key in (
        "total_en_frio_una_escena_s", "total_en_frio_biblioteca_s",
        "total_con_previa_ya_leida_una_escena_s", "total_con_previa_ya_leida_biblioteca_s"))]
        for name, value in robustness["tiempo_escenario_2"]["total"].items()]
    output["tiempo-e2"] = block("tiempo-e2", ["Entrada E2", "En frío, una referencia s", "En frío, biblioteca s",
                                             "Previa leída, una referencia s", "Previa leída, biblioteca s"], rows)
    rows = [["cadena.py", number(chain["segundos_total"], 1), number(chain["segundos_total"] / 60, 2)],
            ["zona_gris.py", number(gray["segundos_total"], 1), number(gray["segundos_total"] / 60, 2)],
            ["robustez.py", number(sum(robustness["segundos"].values()), 1),
             number(sum(robustness["segundos"].values()) / 60, 2)]]
    output["duraciones"] = block("duraciones", ["Medición completa, esta pasada", "Segundos", "Minutos"], rows)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comprobar", type=Path, metavar="DOCUMENTO")
    args = parser.parse_args()
    try:
        tables = generate_tables()
        if args.comprobar is None:
            print("\n\n".join(tables.values()))
            return 0
        document = args.comprobar.read_text(encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    missing = []
    for name, expected in tables.items():
        matches = re.findall(rf"<!-- tabla:{re.escape(name)} -->.*?<!-- /tabla:{re.escape(name)} -->",
                             document, flags=re.S)
        if matches != [expected]:
            missing.append(name)
    unknown = sorted(set(re.findall(r"<!-- tabla:([^ ]+) -->", document)) - tables.keys())
    if unknown:
        missing += [f"sin generador: {name}" for name in unknown]
    if missing:
        print(f"ERROR: faltan o difieren {len(missing)}/{len(tables)} tablas: {', '.join(missing)}")
        return 1
    print(f"OK: {len(tables)}/{len(tables)} tablas coinciden literalmente con {args.comprobar}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
