"""Las estrellas del fondo: el catálogo Hipparcos (ESA, 1997; I/239 en el CDS), las ~118 000 más
brillantes del cielo, en un binario compacto para pitch/src/scene/Stars.tsx.

    curl -sSO https://cdsarc.cds.unistra.fr/ftp/I/239/hip_main.dat      (en una carpeta aparte)
    python3 -I pitch/scripts/estrellas.py <carpeta>/hip_main.dat pitch/public/stars.bin

Cada estrella ocupa 6 bytes, little-endian, de la más brillante a la más débil:
    ascensión recta  uint16  AR / 360 · 65535
    declinación      int16   Dec / 90 · 32767
    magnitud V       uint8   (V + 2) · 20
    B−V              uint8   (B−V + 0,5) · 80   (0,6 si no la tiene)
Las posiciones son ICRS en la época J1991,25: lo que se han movido desde entonces no se ve.
Columnas según el ReadMe del catálogo.
"""
import struct
import sys


def numero(texto):
    texto = texto.strip()
    return float(texto) if texto else None


def main():
    origen, destino = sys.argv[1], sys.argv[2]
    estrellas = []
    with open(origen, encoding="ascii") as f:
        for linea in f:
            vmag, ra, dec, bv = numero(linea[41:46]), numero(linea[51:63]), numero(linea[64:76]), numero(linea[245:251])
            if None in (vmag, ra, dec):
                continue
            estrellas.append((vmag, ra, dec, 0.6 if bv is None else bv))
    estrellas.sort()
    limita = lambda x, a, b: max(a, min(b, x))  # noqa: E731
    with open(destino, "wb") as f:
        for vmag, ra, dec, bv in estrellas:
            f.write(struct.pack("<HhBB", round(ra / 360 * 65535) % 65536, round(dec / 90 * 32767),
                                limita(round((vmag + 2) * 20), 0, 255), limita(round((bv + 0.5) * 80), 0, 255)))
    print(f"{len(estrellas)} estrellas, de magnitud {estrellas[0][0]} a {estrellas[-1][0]}")


if __name__ == "__main__":
    main()
