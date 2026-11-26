# Diagnóstico en el Burguillo: qué marca F1 dentro del agua o el vaso de cada fuente global

Generado por `diagnostico.py` (medido). Sierra Oeste es de diseño: esto no es una prueba de la puerta, solo dice qué fuente tapa la orilla falsa y cuánto quemado real tocaría.

### 16jul/png-lineal (a 20 m)

- Vaso del Burguillo (GSW max_extent): 741.48 ha. Zona a ≤ 1 km: 4545.44 ha.
- F1 marca en la zona 101.8 ha: **22.12 ha de sobra** (a > 100 m del quemado de referencia) y 7.08 ha de quemado real. En todo el caso, F1 acierta 165.52 ha de quemado real.
- orilla_estricta ya quita 9.32 ha de esa sobra; quedan 12.8 ha.

Sobra de F1 en la zona que cae dentro de la fuente, ha (% de la sobra de la zona), con 0 / 20 / 40 / 60 m de margen; después, la que cae dentro y orilla_estricta no quita; y el quemado real de F1 que cae dentro en todo el caso, ha (% del que F1 acierta: la pérdida si se quitara todo lo de dentro).

| fuente | agua en la zona ha | sobra dentro: 0 m | 20 m | 40 m | 60 m | tras orilla_estricta, 60 m | real dentro: 0 m | 20 m | 40 m | 60 m |
|---|---|---|---|---|---|---|---|---|---|---|
| GSW occurrence ≥ 1 % | 742 | 20.4 (92 %) | 22.0 (100 %) | 22.1 (100 %) | 22.1 (100 %) | 12.8 | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) |
| GSW occurrence ≥ 10 % | 724 | 19.9 (90 %) | 21.9 (99 %) | 22.1 (100 %) | 22.1 (100 %) | 12.8 | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) |
| GSW occurrence ≥ 50 % | 608 | 9.5 (43 %) | 15.0 (68 %) | 18.2 (82 %) | 19.9 (90 %) | 10.6 | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) |
| GSW max_extent | 743 | 20.4 (92 %) | 22.0 (100 %) | 22.1 (100 %) | 22.1 (100 %) | 12.8 | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) |
| GSW recurrence ≥ 1 % | 743 | 20.4 (92 %) | 22.0 (100 %) | 22.1 (100 %) | 22.1 (100 %) | 12.8 | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) |
| GSW seasonality ≥ 1 mes | 732 | 20.1 (91 %) | 22.0 (100 %) | 22.1 (100 %) | 22.1 (100 %) | 12.8 | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) |
| WorldCover 2021 agua (80) | 746 | 20.2 (91 %) | 21.9 (99 %) | 22.0 (100 %) | 22.1 (100 %) | 12.8 | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) |
| WorldCover 2020 agua (80) | 822 | 17.3 (78 %) | 21.3 (96 %) | 22.1 (100 %) | 22.1 (100 %) | 12.8 | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) |
| HRL WAW 2018 agua (1, 2) | 790 | 22.1 (100 %) | 22.1 (100 %) | 22.1 (100 %) | 22.1 (100 %) | 12.8 | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) |
| HRL WAW 2018 agua permanente (1) | 487 | 4.2 (19 %) | 6.9 (31 %) | 10.0 (45 %) | 13.0 (59 %) | 6.9 | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) |
| OSM agua (todo) | 858 | 22.1 (100 %) | 22.1 (100 %) | 22.1 (100 %) | 22.1 (100 %) | 12.8 | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) |
| OSM solo embalses | 858 | 22.1 (100 %) | 22.1 (100 %) | 22.1 (100 %) | 22.1 (100 %) | 12.8 | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) |
| HydroLAKES | 586 | 9.4 (43 %) | 13.7 (62 %) | 16.4 (74 %) | 17.7 (80 %) | 9.0 | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) |
| Global Dam Watch | 586 | 9.4 (43 %) | 13.7 (62 %) | 16.4 (74 %) | 17.7 (80 %) | 9.0 | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) |
| GeoDAR v1.1 | 586 | 9.4 (43 %) | 13.7 (62 %) | 16.4 (74 %) | 17.7 (80 %) | 9.0 | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) |
| Cualquiera de las anteriores | 873 | 22.1 (100 %) | 22.1 (100 %) | 22.1 (100 %) | 22.1 (100 %) | 12.8 | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) | 0.0 (0.00 %) |

### 8ago/png-lineal (a 20 m)

- Vaso del Burguillo (GSW max_extent): 741.48 ha. Zona a ≤ 1 km: 4545.44 ha.
- F1 marca en la zona 2494.28 ha: **25.08 ha de sobra** (a > 100 m del quemado de referencia) y 2231.76 ha de quemado real. En todo el caso, F1 acierta 41852.6 ha de quemado real.
- orilla_estricta ya quita 18.0 ha de esa sobra; quedan 7.08 ha.

Sobra de F1 en la zona que cae dentro de la fuente, ha (% de la sobra de la zona), con 0 / 20 / 40 / 60 m de margen; después, la que cae dentro y orilla_estricta no quita; y el quemado real de F1 que cae dentro en todo el caso, ha (% del que F1 acierta: la pérdida si se quitara todo lo de dentro).

| fuente | agua en la zona ha | sobra dentro: 0 m | 20 m | 40 m | 60 m | tras orilla_estricta, 60 m | real dentro: 0 m | 20 m | 40 m | 60 m |
|---|---|---|---|---|---|---|---|---|---|---|
| GSW occurrence ≥ 1 % | 742 | 20.6 (82 %) | 23.6 (94 %) | 24.5 (98 %) | 24.8 (99 %) | 6.8 | 11.6 (0.03 %) | 30.7 (0.07 %) | 77.4 (0.18 %) | 155.2 (0.37 %) |
| GSW occurrence ≥ 10 % | 724 | 19.6 (78 %) | 22.4 (89 %) | 23.3 (93 %) | 23.7 (94 %) | 5.7 | 10.6 (0.03 %) | 27.3 (0.07 %) | 68.4 (0.16 %) | 141.7 (0.34 %) |
| GSW occurrence ≥ 50 % | 608 | 11.0 (44 %) | 16.0 (64 %) | 19.2 (77 %) | 20.8 (83 %) | 3.1 | 3.3 (0.01 %) | 12.2 (0.03 %) | 30.0 (0.07 %) | 72.1 (0.17 %) |
| GSW max_extent | 743 | 20.6 (82 %) | 23.6 (94 %) | 24.5 (98 %) | 24.8 (99 %) | 6.8 | 11.8 (0.03 %) | 31.0 (0.07 %) | 78.0 (0.19 %) | 156.1 (0.37 %) |
| GSW recurrence ≥ 1 % | 743 | 20.6 (82 %) | 23.6 (94 %) | 24.5 (98 %) | 24.8 (99 %) | 6.8 | 11.8 (0.03 %) | 31.0 (0.07 %) | 78.0 (0.19 %) | 156.1 (0.37 %) |
| GSW seasonality ≥ 1 mes | 732 | 20.0 (80 %) | 22.8 (91 %) | 23.8 (95 %) | 24.2 (97 %) | 6.3 | 11.3 (0.03 %) | 29.4 (0.07 %) | 73.8 (0.18 %) | 149.8 (0.36 %) |
| WorldCover 2021 agua (80) | 746 | 20.5 (82 %) | 22.6 (90 %) | 23.0 (92 %) | 23.1 (92 %) | 5.1 | 12.8 (0.03 %) | 39.4 (0.09 %) | 97.1 (0.23 %) | 189.1 (0.45 %) |
| WorldCover 2020 agua (80) | 822 | 18.6 (74 %) | 23.5 (94 %) | 24.9 (99 %) | 25.1 (100 %) | 7.1 | 18.5 (0.04 %) | 70.4 (0.17 %) | 150.1 (0.36 %) | 261.4 (0.62 %) |
| HRL WAW 2018 agua (1, 2) | 790 | 23.6 (94 %) | 24.5 (98 %) | 24.9 (99 %) | 25.0 (100 %) | 7.0 | 15.2 (0.04 %) | 46.0 (0.11 %) | 112.5 (0.27 %) | 208.0 (0.50 %) |
| HRL WAW 2018 agua permanente (1) | 487 | 3.8 (15 %) | 7.1 (28 %) | 10.2 (41 %) | 13.5 (54 %) | 3.4 | 4.4 (0.01 %) | 15.6 (0.04 %) | 37.1 (0.09 %) | 76.8 (0.18 %) |
| OSM agua (todo) | 858 | 24.6 (98 %) | 25.0 (100 %) | 25.0 (100 %) | 25.1 (100 %) | 7.1 | 17.9 (0.04 %) | 88.7 (0.21 %) | 182.9 (0.44 %) | 317.1 (0.76 %) |
| OSM solo embalses | 858 | 24.6 (98 %) | 25.0 (100 %) | 25.0 (100 %) | 25.1 (100 %) | 7.1 | 16.8 (0.04 %) | 80.9 (0.19 %) | 162.7 (0.39 %) | 273.1 (0.65 %) |
| HydroLAKES | 586 | 10.4 (42 %) | 14.5 (58 %) | 17.2 (69 %) | 19.0 (76 %) | 1.5 | 2.6 (0.01 %) | 6.7 (0.02 %) | 16.8 (0.04 %) | 37.7 (0.09 %) |
| Global Dam Watch | 586 | 10.4 (42 %) | 14.5 (58 %) | 17.2 (69 %) | 19.0 (76 %) | 1.5 | 2.6 (0.01 %) | 6.7 (0.02 %) | 16.8 (0.04 %) | 37.7 (0.09 %) |
| GeoDAR v1.1 | 586 | 10.4 (42 %) | 14.5 (58 %) | 17.2 (69 %) | 19.0 (76 %) | 1.5 | 2.6 (0.01 %) | 6.7 (0.02 %) | 16.8 (0.04 %) | 37.7 (0.09 %) |
| Cualquiera de las anteriores | 873 | 24.7 (98 %) | 25.0 (100 %) | 25.1 (100 %) | 25.1 (100 %) | 7.1 | 28.3 (0.07 %) | 104.9 (0.25 %) | 205.1 (0.49 %) | 346.7 (0.83 %) |

Segundos de `mascara()` por fuente en la rejilla de 20 m del 16 jul (portátil o minipc, según dónde se ejecute): GSW occurrence ≥ 1 % 0.09, GSW occurrence ≥ 10 % 0.09, GSW occurrence ≥ 50 % 0.09, GSW max_extent 0.08, GSW recurrence ≥ 1 % 0.09, GSW seasonality ≥ 1 mes 0.09, WorldCover 2021 agua (80) 0.27, WorldCover 2020 agua (80) 0.27, HRL WAW 2018 agua (1, 2) 0.28, HRL WAW 2018 agua permanente (1) 0.23, OSM agua (todo) 0.07, OSM solo embalses 0.05, HydroLAKES 0.01, Global Dam Watch 0.01, GeoDAR v1.1 0.01, Cualquiera de las anteriores 0.0.
