# Superresolución del SWIR, de 20 a 10 m (R08)

R08. Investigación del 11 oct 2026. Prototipo, pruebas, resultados y figuras en [`research/prototipos/r8-superresolucion/`](../prototipos/r8-superresolucion/).

**Pregunta.** ¿Merece la pena llevar B11, B12 y B8A a 10 m para afinar frentes y perímetros, y con qué método cabe en el presupuesto de tiempo?

## En corto

- **Para medir, no merece la pena.** Medido en la pasada del 24 jul, con las bandas nativas de 10 y 20 m:
  - **El pansharpening clásico no demuestra una mejora espacial del fuego.** En el ensayo reducido de Wald (media de 2×2, de 40 a 20 m), la ganancia con signo baja el RMSE de B11/B12 apenas un 0,16 % / 0,016 %, pero empeora la correlación del detalle. Los demás métodos no mejoran ambos errores frente al bilineal.
    - Brovey la empeora: la correlación del detalle de B12 con el real baja de 0,55 a 0,19.
    - El detalle que Brovey añade dentro del fuego no tiene relación con el real (r = 0,01).
  - **A 10 m cambian las máscaras, sin demostrar una localización más fina.** Con los métodos distintos del vecino, el área del fuego sube un 2–4 % y su contorno se acorta un 4–8 % respecto a la máscara de 20 m repetida y medida a 10 m. Frente al contorno medido en la malla nativa de 20 m, el acortamiento es del 1–5 %. En Wald, el vecino más próximo es el que más se parece a la verdad (IoU 0,847 frente a 0,833–0,839).
  - **Frente a Copernicus EMS la ganancia es pequeña.** Los 4 frentes y las 11 llamas del 24 jul ya caen al 100 % dentro de la máscara de 20 m. La IoU del área quemada pasa de 0,709505 a 0,714695 como mucho, ambas en la malla de 10 m: una ganancia de 0,00519.
  - **Y cuesta casi la mitad del presupuesto de 10 s:** afinar la escena entera tarda 3,3–3,6 s, más 0,9 s de pasar la regla de fuego a 10 m.
- **La física lo explica (cuenta de Planck).** B08, de 10 m, solo ve la llama si arde muy caliente y ocupa mucha superficie.
  - Con la textura mediana del fondo, τ↑ = 0,9 y emisividad 1, el umbral de 3σ es un 21 % del píxel de 10 m a 1200 K o un 7 % a 1300 K. A 1000 K supera el píxel entero bajo esos supuestos. No es un umbral universal: cambia con la textura y la transmisión.
  - Con las parejas (T, p) reales de R03, solo 12 de 1501 llamas se verían en B08 aunque cayeran enteras en un subpíxel. Las 12 tienen T de 2000–2440 K, la cola ruidosa de Dozier.
  - En los datos, el fuego no tiene más excesos de B08 que un fuego simulado (1,6 % frente a 1,9 %).
  - **Estos ensayos no confirman una localización de la llama dentro del píxel de 20 m.**
- **Lo que sí sale** (consulta a un modelo de IA, comprobada con nuestro código): **el reflejo de B8A, B11 y B12 de cada píxel de 20 m se predice con las bandas de 10 m mejor que con los vecinos** que usa R03.
  - En fuegos simulados, el error en B11/B12 baja de 0,046/0,035 a 0,027/0,023 con un predictor espectral y a 0,023/0,020 combinando los dos.
  - Así baja un 36–51 % la fracción ardiendo mínima que se detecta a 20 m. Es una mejora para la intensidad (R03, F3), no una superresolución.
- **Recomendación: analizar a 20 m y presentar a 10 m**, con los contornos vectoriales del fuego sobre la True Color de 10 m. No afinar el SWIR para medir. Si se quiere una SWIR más nítida en pantalla, el filtro paso alto con B04 añade detalle real lejos del fuego (correlación del detalle de 0,75 frente a 0,55), siempre recortado al incendio y rotulado como visualización.

![Un frente del 24 jul con cada método](../prototipos/r8-superresolucion/figuras/frente_pansharpening.jpg)

## 1. Lo que ve B08 de la llama: la cuenta de Planck

**Modelo** (el de R03). Una fracción efectiva p del píxel ardiendo a T (emisividad 1) suma Δρ = τ↑·p·B_banda(T) / K al sol reflejado, con K = E0·U·cos θs / π.

- Planck se promedia con la respuesta espectral real de S2C, sacada del XML del L1C ([`srf.py`](../prototipos/r8-superresolucion/srf.py)), con `planck` y `radiancia_banda` de R03.
- τ↑ = 0,9 en el VNIR es un supuesto; pesa poco frente a T.
- El reflejo y la textura se miden en los píxeles de fuego del 24 jul:
  - ρ del fondo: media de los vecinos limpios;
  - textura σ: su desviación local, con la función `fondo` de R03, a 10 m nativos.
- Ruido del instrumento: el SNR de requisito de S2C (ESA), no el medido.

**B08 el 24 jul** (K = 290,5 W·m⁻²·sr⁻¹·µm⁻¹; ρ del fondo P50 = 0,194; textura σ P50 = 0,038, P10–P90 0,017–0,070; σ del instrumento ≈ 0,002):

| T | Δρ con el píxel entero ardiendo | p con la que la llama iguala al sol | p mínima a 3σ de la textura | p mínima a 3σ del instrumento |
|---|---|---|---|---|
| 1000 K | 0,033 | imposible (6) | imposible (3,5) | 0,19 |
| 1100 K | 0,152 | imposible (1,3) | 0,75 | 0,040 |
| 1200 K | 0,552 | 0,35 | 0,21 | 0,011 |
| 1300 K | 1,64 | 0,12 | 0,069 | 0,0037 |

Cociente llama/sol en B08, con ρ = 0,194:

| T \ p | 0,1 % | 0,3 % | 1 % | 3 % | 10 % | 30 % | 100 % |
|---|---|---|---|---|---|---|---|
| 1000 K | 0,0002 | 0,0005 | 0,0017 | 0,005 | 0,017 | 0,05 | 0,17 |
| 1100 K | 0,0008 | 0,0023 | 0,0078 | 0,023 | 0,078 | 0,23 | 0,78 |
| 1200 K | 0,0028 | 0,0085 | 0,028 | 0,085 | 0,28 | 0,85 | 2,8 |
| 1300 K | 0,0085 | 0,025 | 0,085 | 0,25 | 0,85 | 2,5 | 8,5 |

- **Las llamas medidas por R03 no llegan.** R03 mide una mediana de 0,95 m² de llama por píxel de 20 m (p = 0,24 %) a 1073 K.
  - Aunque toda cayera en un solo subpíxel de 10 m, B08 subiría 0,001: 0,03σ de la textura.
  - Con las 1501 parejas (T, p) de Dozier, en su sitio y sin mezclar percentiles, solo 12 pasarían de 3σ concentradas y ninguna repartida. Las 12 tienen T de 2000–2440 K y p ≈ 0,01 %: la cola que R03 ya identificó como ruido (T > 1600 K).
- **Si el reflejo de B08 se pudiera predecir hasta el ruido del instrumento**, se vería p ≳ 1 % del píxel de 10 m a 1200 K o ≳ 0,4 % a 1300 K. Con las parejas de R03 serían 312 de 1501, pero solo como predicción del modelo.
  - No hay predictor que llegue a ese error: el mejor que hemos medido deja 0,013 en B8A (§4).
- **B04**, la banda de 10 m común al True Color y al SWIR del escenario 1, aún ve menos: le hace falta p ≥ 0,65 a 1300 K.
- **B8A, a 20 m, falla en el cierre.** R03 predice emisión visible en el NIR en 3 píxeles, pero tienen T de 2048–2199 K y lo observado queda en 1,6σ, 2,3σ y 0,4σ. No hay ninguna detección NIR confirmada.
- **Matices** (de la revisión del modelo, comprobados):
  - Δρ está en reflectancia aparente en el techo de la atmósfera y el fondo, en BOA. Con el ajuste TOA–BOA de R03 en B8A, el ρ del fondo cambia un +0,4 % en la mediana y entre −3 y +7 % de P10 a P90: irrelevante frente a los órdenes de magnitud que mueve T. El mismo ajuste da τ↑ = 0,93 en B8A, cerca del 0,9 supuesto.
  - Si bajo el humo τ↑ fuera 0,3 en vez de 0,9, todas las p mínimas se multiplicarían por 3.
  - Un fondo de carbón caliente también emite en el SWIR: a 500 K añade 0,175 en B12 con el píxel entero, y a 600 K, 1,55. Separar reflejo de emisión no separa suelo caliente de llama.

**Correcciones a la primera versión del paso 1**, que se mandó al modelo:

- La textura se medía en `bandas.tif`, cuyas bandas de 10 m son medias de 2×2 (§2): σ = 0,036. A 10 m nativos es 0,038.
- El SNR era el de S2A/B; ahora es el de S2C (B04 175 y B8A 117, en vez de 142 y 72).
- Los percentiles salen de los 13.744 píxeles de fuego que tienen fondo, no de los 21.027.

Ninguna corrección cambia la recomendación de analizar esta escena a 20 m. Con la textura P10–P90, el umbral de B08 a 1200 K varía aproximadamente entre el 9 % y el 38 %; a 1300 K, entre el 3 % y el 13 %.

## 2. Datos: las bandas nativas

- **`bandas.tif` no sirve para esto.** Todas sus bandas están a 20 m, y las de 10 m (B02, B03, B04 y B08) son la **media de 2×2**, no el vecino más próximo: la diferencia con la media de las nativas es ≤ 1,25 DN en el P99. Es la vista general (*overview*) del COG que lee odc-stac.
- **[`descargar_10m.py`](../prototipos/r8-superresolucion/descargar_10m.py)** lee de los COG del L2A de Earth Search, sin cuenta y en lecturas parciales, la ventana del fuego del 24 jul en la tesela 30TUK: 51,9 × 41,9 km.
  - Guarda B02–B08 a 10 m (4188 × 5186) y B8A, B11, B12 y SCL a 20 m (2094 × 2593), en mallas alineadas.
  - Tardó ~5,5 min y ocupa 150 MB.
  - Lo comprueba solo: las de 20 m son las de `bandas.tif` salvo ±1 DN de redondeo, al 100 % al sur del solape con la tesela 30TUL.
- **Referencia**: Copernicus EMS `AOI03_DEL_M0`, dibujado sobre la malla nativa de 10 m (R09).
  - Las métricas son las de R09 (`r09_ref.py`) en nuestra malla.
  - La base a 20 m reproduce su cifra: IoU 0,709, área −6,2 %, dominio de 35.335 ha.

## 3. Pansharpening clásico sobre los frentes del 24 jul

**Métodos** ([`pansharpening.py`](../prototipos/r8-superresolucion/pansharpening.py)). X es una banda de 20 m y P la banda de 10 m que hace de pancromática. P̃ es P bajada a 20 m y subida igual que X.

| Método | Qué hace |
|---|---|
| `vecino` | Repite cada píxel 2×2: la información de 20 m, sin más |
| `bilineal` | Interpola; no añade detalle |
| `brovey_P` | X·P/P̃ (razón), con P = B08 o B04 |
| `hpf_P` | X + g·(P − P̃), filtro paso alto con g = σ(X)/σ(P) |
| `hpfreg_B08` | Lo mismo con g = cov(X, P)/var(P): la ganancia lleva el signo de la correlación |
| `mixto_B08` | B08 de 10 m en lugar de B8A, con B11 y B12 bilineales (lo habitual para el NBR a 10 m) |

La regla de fuego sigue la validación de R01: excluye negativos y valores no finitos incluso si la máscara marca saturación. A 10 m se escalan su crecimiento (2 pasos) y su tamaño mínimo (2 px), que están en píxeles de 20 m. Eso conserva las distancias y áreas nominales, pero no hace idéntica la morfología discreta: incluso con vecino el área aumenta un 0,9 %. A escala 1 coincide con R01 en las pruebas. El NBR devuelve NaN para reflectancias negativas o no finitas y para suma cero.

### 3.1 Protocolo de Wald: ¿el detalle añadido es real?

Se degrada todo ×2 con una **media de 2×2** (las bandas de 10 m a 20 m y las de 20 m a 40 m), se afina de 40 a 20 m y se compara con el 20 m real. Es un ensayo de resolución reducida: **no iguala la PSF/MTF de S2C**, así que la extrapolación a 10 m depende también de ese supuesto. Si algún píxel de B12 está saturado, se marca todo su bloque de 40 m: es una propagación conservadora de la marca, no una simulación de la saturación del sensor.

- **RMSE**: error en reflectancia. [`auditar_revision.py`](../prototipos/r8-superresolucion/auditar_revision.py) lo recalcula de forma independiente para el bilineal y el paso alto con B04. En B12 da 0,151677 y 0,151799; en B11, 0,123776 y 0,125074.
- **sCC**: correlación del detalle (laplaciano) con el real. 1 significa correlación lineal perfecta, incluso con una amplitud incorrecta; por eso se compara también el RMSE.
- **"En el fuego"**: los 21.024 píxeles detectados válidos del recorte par. El JSON guarda además `rmse_entorno` y `scc_entorno` para los 33.005 píxeles de fuego más dos dilataciones en cruz; esa era la selección de la primera versión. No es un radio euclídeo de 40 m en todas las direcciones.

| Método | RMSE B11 / B12 lejos del fuego | RMSE B11 / B12 en el fuego | sCC de B12 lejos / en el fuego | IoU del fuego | Área del fuego | Contorno del fuego | IoU del quemado |
|---|---|---|---|---|---|---|---|
| `vecino` | 0,0211 / 0,0166 | 0,134 / 0,167 | 0,34 / 0,31 | **0,847** | +3,7 % | −4,3 % | 0,862 |
| `bilineal` | 0,0201 / 0,0158 | 0,124 / 0,152 | 0,55 / 0,55 | 0,833 | +8,7 % | −10,2 % | 0,860 |
| `brovey_B08` | 0,0213 / 0,0170 | 0,150 / 0,193 | 0,40 / 0,19 | 0,835 | +8,1 % | −10,1 % | 0,860 |
| `brovey_B04` | 0,0270 / 0,0162 | 0,141 / 0,183 | 0,74 / 0,26 | 0,834 | +8,1 % | −9,7 % | 0,860 |
| `hpf_B08` | 0,0253 / 0,0210 | 0,126 / 0,153 | 0,31 / 0,46 | 0,839 | +9,2 % | −9,8 % | **0,868** |
| `hpf_B04` | **0,0156 / 0,0125** | 0,125 / 0,152 | 0,75 / 0,51 | 0,837 | +9,0 % | −10,2 % | 0,859 |
| `hpfreg_B08` | 0,0194 / 0,0154 | 0,124 / 0,152 | 0,49 / 0,54 | 0,838 | +9,3 % | −9,3 % | **0,868** |
| `mixto_B08` | 0,0201 / 0,0158 | 0,124 / 0,152 | 0,55 / 0,55 | 0,834 | +10,4 % | −8,0 % | 0,833 |

- **Lejos del fuego, B04 es la mejor guía para el SWIR.** En el terreno limpio, B12 se correlaciona con B04 a 20 m (r = 0,87) y apenas con B08 (r = 0,28). B11 se correlaciona con B04 a 0,88 y con B08 a 0,48.
  - El paso alto con B04 baja el error de B11/B12 un 21–22 % y sube la correlación del detalle de 0,55 a 0,75.
  - Para B8A, la guía buena es B08 (r = 0,99): el error baja a la mitad (0,0073 frente a 0,0148).
- **En el fuego, el paso alto con ganancia con signo reduce muy poco el RMSE**: B11 pasa de 0,123776 a 0,123574 y B12 de 0,151677 a 0,151652. La sCC de B12 baja de 0,551 a 0,542; no demuestra recuperación espacial. Brovey empeora ambas métricas. El detalle que añade Brovey con B08 no tiene correlación lineal apreciable con el real (r = 0,01, 21.024 píxeles).
  - Por cuartiles de la guía (P/P̃), Brovey añade −0,118, −0,019, +0,009 y +0,089, mientras que el detalle real no sigue esa pauta (+0,049, +0,030, +0,034, +0,063).
  - La emisión no está donde el NIR es más brillante, como predijo el modelo.
- **Ningún método supera al vecino en IoU de la máscara de fuego.** El vecino es el que más se parece a la máscara de referencia, porque los métodos interpoladores la suavizan: +8–10 % de área y −8 a −10 % de contorno.
- **El área quemada gana como mucho 0,006 de IoU** (`hpf_B08` y `hpfreg_B08`). `mixto_B08` empeora, porque el umbral de NBR está calibrado con B8A.

![Lo que el pansharpening añade a B12](../prototipos/r8-superresolucion/figuras/detalle_wald.png)

### 3.2 A 10 m, frente a la máscara de 20 m y a EMS

Base a 20 m: 841 ha de fuego activo en 138 grupos, con 130,5 km de contorno. Los cambios porcentuales de contorno de esta tabla toman como base esa máscara repetida y medida a 10 m (134,9 km). Área quemada frente a EMS: IoU 0,710 y −6,3 % de área, medida en la malla de 10 m.

| Método | Área del fuego (frente a 20 m) | Contorno del fuego | Grupos | IoU del quemado con EMS | Error de área del quemado | Nitidez B12 / NBR | Segundos, escena entera a 10 m |
|---|---|---|---|---|---|---|---|
| `vecino` | 848 ha (+0,9 %) | 135 km (+0,0 %) | 137 | 0,710 | −6,3 % | 0,52 / 0,60 | 0,2 |
| `bilineal` | 863 ha (+2,6 %) | 124 km (−7,8 %) | 123 | 0,713 | −6,6 % | 0,44 / 0,49 | 2,2 |
| `brovey_B08` | 859 ha (+2,2 %) | 125 km (−7,3 %) | 126 | 0,713 | −6,6 % | 0,51 / 0,49 | 3,3 |
| `brovey_B04` | 860 ha (+2,2 %) | 125 km (−7,1 %) | 123 | 0,713 | −6,6 % | 0,53 / 0,49 | 3,3 |
| `hpf_B08` | 864 ha (+2,7 %) | 125 km (−7,3 %) | 123 | 0,714 | −6,5 % | 0,47 / 0,52 | 3,5 |
| `hpf_B04` | 864 ha (+2,8 %) | 125 km (−7,5 %) | 123 | 0,714 | −6,6 % | 0,46 / 0,51 | 3,5 |
| `hpfreg_B08` | 865 ha (+2,9 %) | 126 km (−6,3 %) | 122 | 0,715 | −5,8 % | 0,44 / 0,54 | 3,6 |
| `mixto_B08` | 873 ha (+3,8 %) | 129 km (−4,1 %) | 124 | 0,709 | −3,5 % | 0,44 / 0,58 | 1,5 |

- **Frentes y llamas de EMS**: los 4 frentes (1,74 km) y las 11 llamas del 24 jul caen al 100 % dentro de la máscara con cualquier método, también a 20 m. La referencia de frentes y llamas no distingue entre métodos. La máscara cubre los 11 puntos originales, aunque el dominio rasterizado de R09 admite 9 a 20 m y 11 a 10 m; el 100 % de las métricas usa esos denominadores.
- **Nitidez aparente no es información.** El gradiente medio de B12 (ρ por 100 m, a ≤ 200 m del fuego) sube con Brovey (0,51–0,53 frente a 0,44 del bilineal), pero §3.1 muestra que ese detalle es falso en el fuego.
  - La nitidez del NBR se calcula solo donde su gradiente es finito. Brovey no cambia el NBR (0,49, igual que el bilineal), porque multiplica B8A y B12 por el mismo factor y se cancela en el índice. Por la misma razón tampoco cambia el cociente B12/B8A de la regla de fuego. Era una predicción del modelo.
- **Tiempo**: medido en la ventana (21,7 Mpx a 10 m) y llevado a la escena entera (39,6 Mpx).
  - Lo que más pesa es la interpolación bilineal (`scipy.ndimage.zoom`).
  - La regla de fuego pasa de 0,23 s a 20 m a 1,15 s a 10 m.
  - Medido una vez, en un portátil con otras sesiones en marcha.

### 3.3 La longitud del frente depende de cómo se mida

| Medida | Máscara de 20 m medida a 20 m | La misma máscara medida a 10 m | Métodos a 10 m, sin vecino |
|---|---|---|---|
| Esqueleto | 65,6 km | 103,1 km (+57 %) | 63,8–71,8 km |
| Perímetro en píxeles (scikit-image) | 127,3 km | 151,3 km (+19 %) | 132,0–138,2 km |
| Contorno simplificado a 20 m | 130,5 km | 134,9 km (+3 %) | 124,5–129,4 km |

- La primera versión confundía la máscara repetida con la obtenida al volver a pasar la regla sobre bandas repetidas: esta última mide 94,3 km de esqueleto, tiene un 0,9 % más de área y es otra máscara. `fuego_repetido_a_10m` guarda ahora la referencia exacta.
- El esqueleto y el perímetro en píxeles dependen de los escalones de la malla: la misma máscara mide un 57 % más de esqueleto solo por medirla a 10 m. **El contorno simplificado a 20 m** (`perimetro_suave`) mide el perímetro de la zona detectada, no la longitud de la línea del frente: cuenta ambos lados de una franja de fuego. Una franja recta de 2 km y 40 m de ancho da unos 4 km de contorno. La prueba del disco solo comprueba la estabilidad de ese perímetro entre mallas.
- Con esa medida, afinar a 10 m acorta el contorno un 4–8 % frente a la máscara repetida y medida también a 10 m; frente a los 130,55 km de la malla nativa, un 1–5 %. El cambio de contorno no valida una localización más fina del frente.

## 4. Separar reflejo y emisión: la consulta a un modelo de IA, comprobada

**Cómo se hizo.**

- **Consulta.** Se preguntó a un modelo de IA (razonamiento máximo, solo lectura del repo; ~40 min) cómo separar, en cada píxel de 20 m, el reflejo (predecible con las bandas de 10 m) de la emisión de la llama, y qué parte del frente se puede recuperar a 10 m, con qué error y con qué coste.
  - El enunciado incluía el paso 1.
- **Reproducción.** Sus tres comandos (A: selección y física; B: predictor; C: coste) **se reprodujeron tal cual con la misma salida**; C tardó 2,65 s, frente a sus 2,93 s.
- **Contraste.** Sus conclusiones se pusieron a prueba con experimentos propios, en [`comprobar_consulta.py`](../prototipos/r8-superresolucion/comprobar_consulta.py). Usan datos que él no tenía (las bandas nativas de 10 m) y controles: "fuegos simulados", la máscara real desplazada 3 km a terreno sin fuego, con la misma forma y tamaño de huecos.

### 4.1 Qué es comprobado y qué es derivado

| Afirmación del modelo | Tipo | Estado tras comprobarla |
|---|---|---|
| R03 tiene fondo para 14.994 de los 21.027 píxeles de fuego; los otros 6.033 no tienen fondo (3.400 con B12 saturado) | Comprobado | **Reproducido.** Hay 10.837 píxeles con B12 saturado en total. R15-R03 ya registra por separado el fuego total, con fondo y sin fondo |
| El paso 1 calculaba sus percentiles sobre 13.744 valores | Comprobado | **Reproducido** y corregido en el texto |
| Con las parejas (T, p) de R03, solo 14 de 1501 llamas se verían en B08 a 10 m, todas con T > 1500 K | Comprobado | **Reproducido.** Con la textura a 10 m nativos son 12, con T de 2000–2440 K |
| Ninguna detección NIR de R03 se confirma (cierre de B8A en 1,6σ, 2,3σ y 0,4σ) | Comprobado | **Reproducido** |
| Un predictor afín local, con las bandas de 10 m, predice el reflejo con RMSE de 0,030 (B11) y 0,035 (B12) cerca del fuego | Comprobado | **Reproducido.** Con nuestro experimento, el predictor espectral da 0,027 / 0,023 y **mejora a los vecinos de R03 en un 36–40 %** (§4.2) |
| No hay que reutilizar la correlación de 0,94 entre los errores de B11 y B12 de R03 | Comprobado | **Confirmado**: 0,93 con vecinos, 0,74 con el predictor espectral y 0,82 combinados |
| B8A − B08 tiene σ ≈ 0,0085 fuera del fuego; corregida, sería ~0,005–0,010 | Comprobado / supuesto | **Confirmado**: NMAD 0,0071 tal cual, 0,0056 con regresión, −14 % ajustando la PSF. Pero su B08 no era una muestra, sino la media de 2×2 (§2), así que ya estaba agregada |
| B8A − B08 no localiza la emisión: a 1300 K hace falta p ≥ 2,3 % a 20 m (σ = 0,005) | Derivado | **Confirmado.** La emisión prevista no pasa de 3σ en ninguno de los 1501 píxeles de Dozier, y lo observado no tiene relación con lo previsto (Spearman 0,09) |
| Brovey reparte la emisión según el NIR, no según la llama | Derivado | **Confirmado** con Wald (r = 0,01; §3.1) |
| Brovey no cambia el NBR ni B12/B8A | Derivado | **Confirmado** (nitidez del NBR idéntica a la del bilineal) |
| La máscara afinada puede fragmentarse y alargar su contorno | Derivado | **No ocurre aquí**: hay menos grupos (137 → 122–126) y el contorno se acorta un 4–8 % |
| El campo de emisión a 10 m no es identificable: 4 subpíxeles y una medida por banda | Derivado | Coherente con todo lo medido; no se puede comprobar directamente |
| PSF gaussiana con MTF 0,25 en Nyquist: σ = 5,3 / 10,6 m; la banda de 20 m transmite 0,25⁴ = 0,004 a un periodo de 20 m | Derivado | **Cuenta comprobada** (es un ejemplo, no la MTF medida de S2C) |
| Ruido instrumental de B8A − B08 ≈ 0,00196 | Derivado | **Cuenta comprobada** con los SNR de S2C |
| Error de posición de un borde ≈ √(2π)·σh/SNR: 8,4 m (SNR 3) y 2,5 m (SNR 10) | Derivado | **Cuenta comprobada** (cota de Cramér-Rao): 8,2–9,7 m y 2,5–2,9 m según la fase |
| Un ±20 % en el cociente B12/B11 mueve T ≈ 90 K | Derivado | **Corregido**: −83 K y +122 K |
| SNR de S2C: B08 174, B8A 117, B04 175 | Supuesto | **Confirmado en la fuente** (ESA, tabla 4) |
| Desfases entre bandas: B08–B8A 1,79 s, B08–B12 1,82 s, B8A–B12 0,03 s | Supuesto | **Confirmado en la fuente** (ESA, tabla 2, por diferencias respecto a B02) |
| Corregistro entre bandas: 0,3 píxeles de la banda gruesa a 3σ (6 m en 10/20 m) | Supuesto | **Confirmado en la fuente** como requisito, no como medida. Desplazar B08 10 m en cualquier dirección sube la NMAD de B8A − B08 de 0,007 a 0,011–0,014: no hay un desajuste grueso |
| Humo a 5–15 m/s: 9–27 m entre B08 y B12 | Derivado | Cuenta correcta; la velocidad del humo es un supuesto |
| Con lo disponible no hay un porcentaje defendible de longitud del frente recuperada a 10 m | Derivado | **Coherente**: B08 no ve la llama (§1), el fuego no tiene más excesos de B08 que el simulado y Wald no mejora en el fuego |

### 4.2 El reflejo sí se predice con las bandas de 10 m

Error del reflejo TOA en 47.561 evaluaciones de píxeles de fuegos simulados (4 desplazamientos de 3 km; pueden repetirse posiciones entre desplazamientos). Cada máscara de prueba y un margen de dos píxeles se excluyen del entrenamiento y del fondo de vecinos: la validación es fuera de muestra dentro de esta escena, no entre escenas. Comparamos el fondo de vecinos de R03, un predictor espectral afín por teselas de 5 km con las bandas de 10 m agregadas, y un híbrido (los vecinos más la anomalía espectral del píxel por las pendientes de su tesela):

| Predictor del reflejo | RMSE B8A | RMSE B11 | RMSE B12 | Sesgo B11 / B12 | p mínima a 1000 K, B11 / B12 | p mínima a 1200 K, B11 / B12 |
|---|---|---|---|---|---|---|
| Vecinos (R03) | 0,0356 | 0,0456 | 0,0354 | +0,0032 / +0,0017 | 0,68 % / 0,084 % | 0,154 % / 0,028 % |
| Espectral | 0,0207 | 0,0272 | 0,0226 | −0,0043 / −0,0033 | 0,41 % / 0,053 % | 0,092 % / 0,018 % |
| Híbrido | **0,0134** | **0,0225** | **0,0202** | +0,0020 / +0,0019 | **0,34 % / 0,048 %** | **0,076 % / 0,016 %** |

- La p mínima es la fracción de un píxel de 20 m que hace falta para pasar de 3 RMSE, con la τ↑ de R03.
- **Es la parte útil de la idea**: el reflejo de los píxeles de 20 m se predice mejor, y la emisión mínima detectable baja un 36–40 % con el predictor espectral y un 43–51 % con el híbrido. Con eso, R03 podría medir más píxeles con Dozier, porque su ventana se abre por abajo. No se ha probado.
- **Coste en la escena entera** ([`tiempo_fondo.py`](../prototipos/r8-superresolucion/tiempo_fondo.py)):
  - fondo de vecinos de R03 con el SWIR: 4,6 s;
  - híbrido: 11,0 s;
  - predictor espectral solo: ~0,2 s (comando C del modelo, reproducido).
  - El híbrido solo cabe calculado en los alrededores del fuego. Sin medir.
- **Límite.** Los fuegos simulados caen en terreno limpio (SCL 4/5). En el fuego real, el humo cambia B02–B04 mucho más que el SWIR, y el carbón tiene otro espectro. Antes de usarlo hay que validarlo en el fuego real.

### 4.3 Qué parte del frente se recupera a 10 m

- **El campo de emisión: nada medible en esta escena.**
  - B08 no ve la llama: §1, y en los datos el fuego tiene un 1,6 % de excesos > 3σ frente al 1,9 % del fuego simulado, a 10 m nativos.
  - B8A − B08 tampoco: la emisión prevista queda por debajo del ruido en todos los píxeles de Dozier.
  - El pansharpening no reparte bien: en Wald, la pequeña reducción del RMSE con ganancia con signo no viene acompañada de mejor correlación del detalle.
- **La posición de la línea del frente**: solo con un modelo geométrico (borde, continuidad), y su error sería el del modelo.
  - Referencias del modelo, comprobadas como cuentas: un punto desconocido dentro de 20 × 20 m tiene 8,2 m de error RMS; un borde con PSF de σ = 10 m se sitúa con 8–10 m a SNR 3 y 2,5–3 m a SNR 10.
  - No hay una referencia contemporánea más fina que permita validarlo.
- **El borde del área quemada** sí aprovecha el detalle visible de 10 m. Aun así, frente a EMS gana como mucho 0,00519 de IoU con estos métodos.

## 5. Recomendación

1. **Analizar a 20 m.** La detección del fuego, el área quemada y las medidas se hacen con las bandas a su resolución. Ningún método probado demuestra una localización más fina del fuego, y afinar cuesta ~4,5 s de los 10 s.
2. **Presentar a 10 m sin inventar.** Contornos vectoriales del fuego y del quemado, sacados a 20 m y suavizados, sobre la True Color de 10 m. La nitidez la pone la imagen de fondo, que es real.
3. **Si se quiere una SWIR nítida en pantalla**, paso alto con B04, solo en el recorte del incendio y rotulado como visualización.
   - Lejos del fuego el detalle es real (correlación de 0,75).
   - En el fuego no demuestra una mejora espacial.
   - Coste: ~0,1 s por millón de píxeles a 10 m.
4. **Para la intensidad (R03, F3)**: predecir el fondo SWIR con las bandas de 10 m (agregadas a 20 m) en vez de solo con los vecinos. Es la parte de la consulta al modelo que sí funciona; hay que validarla en el fuego real.
5. **Para dar el perímetro de la zona detectada**, usar el contorno simplificado a 20 m y nombrarlo así (§3.3). La longitud del frente requiere extraer y validar una línea; ninguna de estas medidas la valida por sí sola.
6. **No incorporar redes ni difusión para medir fuego sin validación específica.** No las hemos probado. La falta de mejora de estos métodos clásicos no demuestra que ninguna red pueda mejorar: DSen2 se propone para aplicarse sin reentrenar y hay una CNN publicada para fuego activo. Eso tampoco demuestra que localicen la llama en esta escena; faltan una referencia fina y una medida de coste.

**Por escenario:**

- **1 (dos PNG de 8 bits)**: no hay B08 ni B11, así que nada de esto aplica. Si la True Color viene a 10 m, sirve de fondo para presentar. Ampliar la SWIR en pantalla no es "10 m".
- **2 (PNG + datos públicos)**: si se identifica la pasada, se pueden bajar las bandas nativas como en §2, pero solo para presentar.
- **3 y 4 (bandas)**: analizar a 20 m. En la intensidad, usar el predictor del fondo con las bandas de 10 m (§4.2).

## 6. Límites

- **Datos.**
  - Una sola pasada (24 jul, S2C) y un solo incendio.
  - Wald supone que lo que pasa de 40 a 20 m se repite de 20 a 10 m; aquí se usó una caja de 2×2, sin igualar la PSF/MTF del sensor.
  - La referencia de EMS sale de la misma imagen (R09), y sus frentes y llamas son pocos y ya están dentro de la máscara de 20 m.
- **Métodos.**
  - Solo pansharpening clásico. No se probaron DSen2, la CNN de fuego activo, la difusión ni la multiimagen que se planteaban.
  - La PSF del ensayo de B8A − B08 es la de un ejemplo, no la medida de S2C. La regresión del predictor no usa las fases de muestreo ni el corregistro reales.
- **Física.** La textura del paso 1 y el error de los predictores se miden en terreno, no bajo la llama. τ↑ en el VNIR y la emisividad de la llama son supuestos.
- **Medidas.**
  - Los tiempos son de un portátil con otras sesiones en marcha, medidos una vez (mediana de 3).
  - No se ha podido releer el texto completo de las cuatro referencias clásicas (abajo). Las cifras de ESA se contrastaron con la fuente y con los XML del producto en R15.

## Reproducir

Desde la raíz del repo, con `data/external/` (ver `docs/preparacion.md` §4) y el L1C de R03 (`research/prototipos/r3-intensidad/descargar_l1c.py`):

```bash
# 1. Respuesta espectral y E0 de las bandas de 10 m (XML del L1C, ~5 s)
uv run research/prototipos/r8-superresolucion/srf.py
# 2. Bandas nativas de la ventana del fuego (~5 min, 150 MB en data/external/sentinel2-10m/)
uv run research/prototipos/r8-superresolucion/descargar_10m.py
# 3. Paso 1: Planck en B08 frente al sol (~15 s)
uv run research/prototipos/r8-superresolucion/planck_b08.py
# 4. Pruebas de regresión y de datos locales (menos de 2 min)
uv run --with numpy --with scipy --with scikit-image --with rasterio --with pillow --with shapely --with pyproj \
    --with matplotlib --with pytest pytest research/prototipos/r8-superresolucion
# 5. Pansharpening: Wald, 10 m frente a EMS y tiempos (~4 min)
uv run research/prototipos/r8-superresolucion/pansharpening.py
# 6. Contraste de la respuesta del modelo (~5 min) y coste del fondo (~1 min)
uv run research/prototipos/r8-superresolucion/comprobar_consulta.py
uv run research/prototipos/r8-superresolucion/tiempo_fondo.py
# 7. Auditoría independiente de Wald y cobertura de R03
uv run research/prototipos/r8-superresolucion/auditar_revision.py
uv run research/prototipos/r8-superresolucion/auditar_revision.py --seleccion
# 8. Figuras (~30 s)
uv run research/prototipos/r8-superresolucion/figuras.py
```


## Fuentes

- ESA, [Sentinel-2 Mission (SentiWiki)](https://sentiwiki.copernicus.eu/web/s2-mission), contrastada el 12 oct 2026:
  - tabla 2, desfases temporales entre bandas;
  - tablas 3–4, Lref y SNR de S2A/B y S2C;
  - requisito de corregistro entre bandas.
- ESA, [S2 Processing](https://sentiwiki.copernicus.eu/web/s2-processing): E0 de S2C. La SRF y E0 coinciden exactamente con el [XML del producto L1C](https://sentinel-s2-l1c.s3.amazonaws.com/products/2026/7/24/S2C_MSIL1C_20260724T110621_N0512_R137_T30TUK_20260724T130915/metadata.xml); U = 0,9684726059 y el cénit 24,67146° se contrastaron también con el [XML de la tesela](https://sentinel-s2-l1c.s3.amazonaws.com/tiles/30/T/UK/2026/7/24/0/metadata.xml).
- Copernicus EMS, [activación EMSR900 en su API](https://rapidmapping.emergency.copernicus.eu/backend/dashboard-api/public-activations/?code=EMSR900), `AOI03_DEL_M0`, y las métricas de R09 ([`metodologia-operativa.md`](metodologia-operativa.md)). La API confirma Sentinel-2 del 24 jul; sus capas públicas de frentes y llamas coinciden con las locales (4 y 11 entidades).
- R03, [`intensidad-fuego.md`](intensidad-fuego.md): Planck promediada con la SRF, fondo contextual, Dozier y saturación.
- Protocolo de Wald: Wald, Ranchin y Mangolini (1997), *Photogrammetric Engineering & Remote Sensing* 63(6). Brovey: Gillespie, Kahle y Walker (1987), *Remote Sensing of Environment* 22. Filtro paso alto: Chavez, Sides y Anderson (1991), *PE&RS* 57(3). sCC: Zhou, Civco y Silander (1998), *International Journal of Remote Sensing* 19(4). Los PDF de Wald y Chavez devolvieron 403/404; las editoriales de Gillespie y Zhou, 403. No se ha comprobado aquí la correspondencia exacta entre sus fórmulas y estas variantes simplificadas.
- Opciones planteadas y no probadas: DSen2 ([arXiv 1803.04271](https://arxiv.org/abs/1803.04271)), CNN de fuego activo ([arXiv 1906.10413](https://arxiv.org/abs/1906.10413)), DiffFuSR ([arXiv 2506.11764](https://arxiv.org/abs/2506.11764)) y multiimagen ([arXiv 2505.24799](https://arxiv.org/abs/2505.24799)). Sus resúmenes se comprobaron en R15: DSen2 declara uso sin reentrenar, la CNN ensaya fuego en el Vesubio, DiffFuSR usa difusión y fusión, y SEN4X combina varias fechas. Ninguno valida por sí mismo esta escena.
