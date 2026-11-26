# R34: perfil de `orilla_estricta` con Ávila-Madrid

Medido en el portátil el 15 oct hacia las 12:45 con `perfil.py`. Ávila-Madrid mide 9930 × 6141 (61 Mpx), y cada cifra es de una sola pasada. Las medianas de 3 repeticiones están en `resultados/tiempos.json`, y los datos en bruto, en `resultados/perfil-madrid-avila@{sin,reg}.json` y `.txt` (cProfile). La carga del portátil estaba entre 1,2 y 3,3, con 16–18 GB de swap en uso por otras sesiones.

## Cada paso de `orilla_estricta` (s)

| Paso | Sin escala (60 m/px supuestos) | Con la escala del registro (12,346 m/px) |
|---|---|---|
| Agua: NBR y umbrales en toda la imagen | 1,10 | 0,45 |
| Agua: etiquetado | 0,42 | 0,19 |
| Agua: criba de ≥ 1 ha (`bincount` y `grande[lab]`) | 1,03 | 0,36 |
| Nubes: firmas en toda la imagen | 2,43 | 0,52 |
| Nubes: etiquetado | 0,59 | 0,19 |
| Nubes: criba de ≥ 10 ha | 1,67 | 0,36 |
| **Distancia a la nube estricta (EDT)** | **8,16** | **2,36** |
| **Distancia al agua (EDT)** | **10,35** | **2,77** |
| **Distancia al fuego (EDT)** | **8,46** | **2,74** |
| Franjas y máscaras | 0,54 | 0,31 |
| Suma de los pasos (primera llamada) | 34,8 | 10,3 |
| `orilla_estricta` sola (segunda llamada) | 13,3 | 9,1 |

Píxeles en juego: el agua son 192.254 px sin escala y 181.248 con escala, el 0,3 % de la imagen. La nube estricta, 42.180 y 20.134 px. El fuego activo, 12.511 px. La guarda de nubes quita 39 px de agua sin escala y ninguno con escala.

## La cadena con los tres ganchos (s)

| | Sin escala | Con escala |
|---|---|---|
| Cadena de F1 sin ganchos | 3,18 | 2,84 |
| Cadena con los tres ganchos | 13,03 | 10,98 |
| — gancho de píxel (calcula la orilla) | 11,03 | 8,66 |
| — gancho de trozo | 0,004 | 0,005 |
| — gancho de cierre | 0,000 | 0,000 |

cProfile de la cadena con ganchos, con escala (11,0 s en total):
- las tres EDT suman 6,3 s: 3,9 en la transformada de rasgos y 2,4 en `np.indices`, el paso a float64, el cuadrado y la suma;
- `agua_v2` lleva 0,91 s, `nubes_estrictas` otros 0,91 (0,33 de ellos en `reglas_v2.nubes`) y los tres `ndi.label`, 0,52;
- de F1 son `_far_from_main_fire` (1,36 s, 0,90 de ellos en la consulta del árbol k-d), `_components` (0,36) y `_close` (0,20).

## Lo que cuesta y por qué

- **Las tres transformadas de distancia de la imagen entera son el 70 % del tiempo.** Cada una mide 61 Mpx, pero solo se comparan en unos pocos píxeles: la de la nube, en el agua (el 0,3 % de la imagen); la del agua, en su franja de ≤ 5 px; la del fuego, en el agua y su franja.
- **Lo demás son pasadas a la imagen entera.** Son los umbrales, que crean varios float de 61 Mpx, el `bincount` y el `grande[lab]` con int32 de 61 Mpx, y los tres etiquetados. Juntas suman 1,8 s con escala.
- **Los ganchos de trozo y de cierre no cuestan nada.** Usan la orilla del memo: 4–5 ms. Los «~6 s más» del examen temprano de R32 son el coste de la primera llamada pesada tras cargar el par, no de los ganchos. En el bucle de R32, la cadena con ganchos iba antes que la orilla sola. Cada EDT de 61 Mpx crea unos 2,5 GB de temporales: 0,49 GB de rasgos en int32, 0,49 GB de `np.indices`, 0,98 GB de diferencias en float64 y 0,49 GB de la suma. Con el swap del portátil en uso, la primera pasada paga los fallos de página: aquí los mismos pasos tardaron 34,8 s la primera vez y 13,3 s la segunda, sin escala. La versión rápida no crea esos temporales.
