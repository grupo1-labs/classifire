"""Pluma sintética compartida por el estudio y las pruebas, sin depender de pytest."""

import numpy as np


def sintetica(angulo, largo_frente=0):
    filas, columnas = np.indices((301, 301))
    a = np.deg2rad(angulo)
    longitudinal = (columnas - 150) * np.sin(a) - (filas - 150) * np.cos(a)
    transversal = (columnas - 150) * np.cos(a) + (filas - 150) * np.sin(a)
    ancho = 6 + largo_frente / 2
    densidad = np.exp(-0.5 * ((longitudinal - 48) / 23) ** 2 - 0.5 * (transversal / ancho) ** 2)
    densidad *= (longitudinal > 3) & (longitudinal < 110) & (abs(transversal) < max(25, largo_frente / 2 + 6))
    fuego = (abs(longitudinal) < 1.2) & (abs(transversal) < max(2, largo_frente / 2))
    return densidad, fuego

