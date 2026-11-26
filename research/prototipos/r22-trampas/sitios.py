"""Los sitios trampa de R22: sitios que suelen engañar a los detectores de fuego y de quemado, sin incendio.

Cada sitio: centro (lat, lon), semiancho en grados (lat, lon), qué trampa es y cómo se busca la escena
(`nubes`: el rango de nubosidad de la tesela que se acepta). El recuadro sale de ~13 × 13 km.
"""

SITIOS = {
    "huelva-refineria": dict(centro=(37.19, -6.93), trampa="refinería con antorchas, balsas de fosfoyesos y polo químico"),
    "escombreras": dict(centro=(37.57, -0.94), trampa="refinería y antorchas de Cartagena-Escombreras, central de ciclo combinado"),
    "tarragona": dict(centro=(41.14, 1.19), trampa="refinería y polo petroquímico de Tarragona"),
    "sines": dict(centro=(37.95, -8.83), trampa="refinería de Sines (Portugal), antorchas y puerto"),
    "solar-usagre": dict(centro=(38.37, -6.16), trampa="planta fotovoltaica grande (Núñez de Balboa, Badajoz)"),
    "solar-sanlucar": dict(centro=(37.44, -6.25), trampa="termosolares de torre y cilindro-parabólicas (Sanlúcar la Mayor, Sevilla)"),
    "solar-guadix": dict(centro=(37.22, -3.07), trampa="termosolares cilindro-parabólicas de Andasol (Guadix, Granada)"),
    "almeria-invernaderos": dict(centro=(36.76, -2.79), trampa="invernaderos del Campo de Dalías (Almería)"),
    "riotinto": dict(centro=(37.71, -6.58), trampa="minas a cielo abierto de Riotinto: suelos rojos y aguas ácidas"),
    "torrevieja": dict(centro=(38.00, -0.70), trampa="salinas rosas de Torrevieja y La Mata"),
    "madrid": dict(centro=(40.42, -3.69), trampa="ciudad de Madrid: tejados, asfalto y vías"),
    "buendia": dict(centro=(40.40, -2.77), trampa="embalse de Buendía bajo a final de verano: orillas descubiertas"),
    "cadiz": dict(centro=(36.50, -6.22), trampa="costa y bahía de Cádiz: brillo del sol en el agua, salinas y marismas"),
    "pirineo": dict(centro=(42.64, 0.65), trampa="alta montaña (Maladeta, Pirineo): sombras, roca y nieve"),
    "nubes-iberico": dict(centro=(40.40, -1.10), trampa="escena con nubes de evolución y sus sombras (Sistema Ibérico)", nubes=(15, 60)),
}
SEMIANCHO = (0.06, 0.075)  # grados de latitud y longitud: ~13 × 13 km


def bbox(sitio):
    """(oeste, sur, este, norte) en grados WGS84."""
    lat, lon = SITIOS[sitio]["centro"]
    dlat, dlon = SEMIANCHO
    return (round(lon - dlon, 4), round(lat - dlat, 4), round(lon + dlon, 4), round(lat + dlat, 4))
