# R06 · El humo como indicador del viento

Fecha: 11 oct 2026. Destino: F1, escenario 1. Prototipo: [`r6-humo/`](../prototipos/r6-humo/).
Investigación R06.

Las claves entre acentos graves se refieren a `resultados.json`. **[comprobado]** significa ejecutado sobre los datos locales. **[derivado]** es una cuenta o una consecuencia física. **[literatura]** remite a una fuente leída. **[hipótesis]** identifica una propuesta o una explicación pendiente de validar. Las referencias meteorológicas sirven para comparar; no son una medida del viento dentro de cada pluma.

## 1. En corto

- **[comprobado]** **Dirección: sí, aproximada y como indicio del viento en altura (850–700 hPa), con error medio de 19° y máximo de 24° frente al sondeo en estas cuatro plumas; intensidad: no se obtiene de una sola imagen ni de forma fiable con estas dos pasadas.** El error observado no es un intervalo de confianza. Claves: `direccion.totales.sondeo`, `movimiento.validacion_bocanada.aceptado`; límites de identificación en §4 **[derivado]**.
- **[comprobado]** Se obtiene una dirección en las **12 variantes de cada día**. Con los PNG completos, el consenso hacia donde va el humo es **57,8° el 24** y **161,1° el 26**, corregido a norte verdadero. El viento inferido vendría de **237,8°** y **341,1°**. Claves: `resumen.24jul`, `resumen.26jul`.
- **[comprobado]** El vector frente–centro de masas tiene **19,0° de error medio** frente al sondeo. La PCA tiene **35,0°**, el tensor **29,7°** y el tramo cercano **15,1°**. El cercano mejora el 26, pero empeora el 24 y resulta más sensible al recorte en su pluma este. Se mantiene como alternativa experimental. Claves: `direccion.totales.estimadores_sondeo`, `resumen.*.variacion_estimadores_por_sistema`.
- **[comprobado]** La comparación pareada con IFS 0,25°, GFS e ICON da **36,6° de error a 10 m** y **6,8° para la media vectorial de los niveles disponibles entre 850 y 700 hPa**. La capa mejora en **10 de 12 comparaciones**, procedentes de solo cuatro plumas y dos días. Clave: `direccion.totales.pareado`.
- **[comprobado]** La mayor diferencia de consenso respecto al PNG base es **1,2° el 24** y **16,1° el 26**. En la pluma occidental recortada del 26 llega a **21,1°**. No hay invariancia estricta al recorte ni al cambio de la máscara del frente. Claves: `resumen`, `controles.formatos.26jul.recorte-reescalado.por_sistema`.
- **[comprobado]** Los **cuatro controles negativos** devuelven «sin pluma». Rotar o reflejar las imágenes reales produce errores de equivariancia inferiores a **0,1°**. Claves: `controles.negativos`, `controles.equivariancia`.
- **[comprobado]** La máscara final conserva **98,5 % y 97,4 %** del humo de la referencia temporal provisional. El 23 devuelve «sin pluma» con **77.117 píxeles clasificados como nube**; aun así, **55.678 candidatos a humo, el 70,3 %, están a ≤1 km de una nube**. **[derivado]** Los **3 píxeles** de los núcleos de nube que pasan a humo salen casi por construcción: la referencia de nube es casi circular con la regla PNG y no valida la separación. Claves: `nubes.24.humo_retenido_F1`, `nubes.26.humo_retenido_F1`, `nubes.23`.
- **[comprobado]** El núcleo tarda aproximadamente **0,6 s**, incluida la máscara de salida a la resolución original. Leer los PNG y analizar cuesta aproximadamente **1,1–1,2 s**. La entrada completa es de **3864 × 2564 px a 20 m**; se calcula internamente en una malla de unos **60 m**. Claves: `tiempos`, `escenas.*.paso`, `procedencia.geometrias`. Falta medirlo en el portátil de la demo.
- **[comprobado]** Las dos pasadas no dan una velocidad aceptable con este método. Un candidato de **66 px E y 124 px S** solo domina en **1 de 9 ventanas**; la correlación de su contenido es **−0,051**. **[hipótesis]** F1 debe mostrar dirección aproximada y zona potencialmente oculta, y dejar la velocidad sin estimar. Clave: `movimiento.validacion_bocanada`.

## 2. Método recomendado para F1

### Entrada, máscara y asociación al frente

**[hipótesis]** Recomiendo este procedimiento como base de F1. Los umbrales se han explorado con estas escenas. Hace falta confirmarlos con otras escenas antes de tratarlos como generales.

| Paso | Regla del prototipo | Evidencia o condición |
|---|---|---|
| Triaje | Dos RGB alineados, misma cobertura y composición SWIR declarada. Reducir el lado mayor a ≤1300 px. | **[comprobado]** `parametros`, `tiempos`. El caso de tamaños distintos tiene la misma cobertura; redimensionarlo no demuestra corregistro arbitrario. |
| Render | Ejecutar `detectar_render` de R01 e invertir el render reconocido. | **[comprobado]** `controles.formatos`. Para B12–B11–B8A se usa B8A del canal azul y se pasa al modo relativo. La composición la proporciona el triaje; aquí no se demuestra su reconocimiento automático. |
| Residuo azul inspirado en HOT | Ajustar B02 = a + m·B04 con el p20 en 24 tramos; humo candidato si B02 − (a + m·B04) > 0,05. | **[comprobado]** `parametros.hot_umbral`, `nubes.23.tramos_vacios_recta_r05`. Reutiliza el ajuste corregido de R05: omite tramos vacíos y valores no finitos. Con rojo constante usa el p20 del azul y pendiente cero; sin muestra no define residuo. |
| Nubes | Excluir las firmas de agua y de hielo compatible de §5. | **[comprobado]** `nubes`. No se lee SCL. |
| Frente emisor | B12 ≥0,35, B12 >2·B8A y B12 >1,7·B04. Admitir además rojo SWIR ≥250 DN si supera 1,7 veces B8A y B04 <0,23. | **[hipótesis]** Ancla conservadora, derivada de las reglas de R01/R05. La saturación sola también aparece en suelos claros. No sustituye al detector definitivo de frente activo. |
| Objetos | Apertura de una iteración, cierre de tres sin reintroducir nubes ni datos no finitos, componentes de ≥1000 píxeles de trabajo; al menos tres píxeles de frente a ≤24 px del humo. | **[comprobado]** `parametros`. Los fragmentos pequeños se conservan en la máscara si superan el mínimo; solo entran en el consenso los que pesan ≥5 % de la mayor pluma. |
| Salida | Máscara ampliada por vecino próximo a las dimensiones de entrada; por pluma, centro del frente asociado, centro de humo, tres ángulos y sensibilidad. | **[comprobado]** `tiempos.*.forma_mascara_salida`, `escenas.*.plumas`. No se gana detalle al ampliar. |

**[derivado]** A la resolución de trabajo de estas escenas, el mínimo de objeto equivale aproximadamente a 3,6 km². Es una limitación fuerte: «sin pluma» significa **sin pluma resoluble por este procedimiento**, no ausencia física de humo. Los píxeles son la unidad del escenario 1; no se convierte a superficie sin escala. La máscara tampoco mide opacidad óptica: delimita suelo potencialmente oculto en True Color.

**[derivado]** Este «residuo azul inspirado en HOT» es la distancia vertical B02 − (a + m·B04). El [HOT original, §2.2](https://www.isprs.org/proceedings/XXXIV/Part4/pdfpapers/252.pdf) mide la distancia ortogonal, dividida además por √(1+m²). El umbral 0,05 corresponde al residuo local, no al artículo. Dividir todos los pesos por esa constante conserva el centro y los ángulos si se conserva la máscara; usar el mismo umbral numérico tras dividir sí cambia la máscara. Los identificadores `hot` y `HOT` del prototipo se mantienen por compatibilidad.

**[comprobado]** El modo relativo ajusta la misma recta sobre DN/255, sin recuperar reflectancia, y usa un exceso de azul de 0,125. Funciona en los casos lineales, en el recorte y en SWIR sin B04. Si se fuerza sobre el True Color optimizado de Copernicus, el consenso del 26 puede pasar de unos 162° a unos 213°. Clave: `controles.formatos.*.relativo_forzado`.

**[hipótesis]** Por tanto, `desconocido` debe activar un resultado **provisional con revisión del render**. No se ha resuelto cualquier curva de color desconocida. Los casos optimizados del catálogo funcionan porque R01 reconoce su render y se invierte antes del residuo azul.

### Dirección e incertidumbre

**[derivado]** Con columnas hacia la derecha y filas hacia abajo, el ángulo es `atan2(Δcolumna, −Δfila)`. El vector recomendado va del centro de los píxeles del frente asociado al centro del humo ponderado por el residuo azul. La PCA utiliza la covarianza del humo ponderada por el residuo azul; se le da el sentido que apunta desde el frente. El tensor integra los productos de gradientes del residuo azul suavizado, dentro de la máscara erosionada; su autovector menor es tangente a las estrías. Una estría no tiene sentido propio: también se orienta con el frente.

**[comprobado]** El frente sintético largo y perpendicular tiene dirección verdadera 32°: el vector da **32,005°** y la PCA **122,001°**. No conviene promediar ciegamente los tres estimadores. Clave: `cuentas.frente_largo`.

**[hipótesis]** La incertidumbre propuesta es el mayor desacuerdo circular de PCA y tensor respecto al vector frente–centro, con un suelo de **30°** y techo de **90°**. El suelo se eligió tras ver el error regional y los cambios de formato. **No es un intervalo de confianza calibrado.** Los valores por pluma están en `escenas.*.plumas[].incertidumbre_grados`; el desacuerdo sin ese suelo se conserva aparte. Para calibrar cobertura hacen falta más días, máscaras independientes y viento próximo al incendio.

**[derivado]** El consenso es una media circular ponderada por la suma del residuo azul de cada objeto. Esa suma es un peso geométrico y radiométrico; no es masa física de humo. La resultante circular describe acuerdo entre plumas, no exactitud frente al viento. Si se anula, el consenso es nulo: plumas opuestas con igual peso no definen una dirección media.

**[derivado]** Sin orientación y píxeles cuadrados sobre el terreno, el ángulo solo está referido a la imagen. No basta con sumar una rotación si hay estiramiento anisótropo. Para las escenas UTM se aplica la convergencia en cada foco únicamente al comparar con meteorología; el detector nunca recibe coordenadas ni viento. Clave de la cuenta: `direccion.por_pluma.*.convergencia_grados`.

### Interfaz propuesta, pendiente de F0/F1

**[hipótesis]** Mantener `smoke` y `hidden_by_smoke` del glosario. Proponer, sin modificar la API común:

```python
detect_smoke(scene: Scene) -> SmokeResult
# Propuestas nuevas:
SmokeResult(smoke, hidden_by_smoke, plumes, status, direction_reference)
SmokePlume(source_mask, smoke_mask, smoke_direction_deg, wind_from_deg,
           angular_uncertainty_deg, estimator_directions_deg)
```

**[hipótesis]** `direction_reference` sería `image` o `true_north`. Sin pluma, `plumes=[]` y las direcciones son nulas. Con render desconocido, la salida lleva una advertencia de provisionalidad. `wind_from_deg` es la dirección opuesta a la del humo, **una inferencia del transporte en altura**; no debe alimentar automáticamente un predictor de propagación que necesite viento de superficie. No proponer aún un campo de velocidad estimada desde la imagen.

## 3. Comprobación de la dirección

### Por pluma

**[comprobado]** Rumbos verdaderos del PNG completo. La incertidumbre es la sensibilidad de §2. Claves: `direccion.por_pluma`, `escenas.*.plumas`.

| Fecha y sistema | Humo hacia | Viento desde | Incertidumbre propuesta | Error frente a capa del sondeo |
|---|---:|---:|---:|---:|
| 24 · oeste | 55,3° | 235,3° | ±30,0° | 15,9° |
| 24 · este | 61,8° | 241,8° | ±30,0° | 22,4° |
| 26 · oeste | 163,2° | 343,2° | ±69,7° | 13,7° |
| 26 · este | 153,1° | 333,1° | ±71,8° | 23,9° |

**[comprobado]** Error frente al mismo sondeo, después de corregir la convergencia. La capa del sondeo es la media de los vectores observados a 850 y 700 hPa, con igual peso para los dos extremos; no integra los niveles intermedios del perfil. Clave: `direccion.por_pluma.*.sondeo.errores_estimadores`.

| Sistema | Frente → centro | PCA ponderada | Tensor de estructura |
|---|---:|---:|---:|
| 24 · oeste | 15,9° | 19,5° | 7,4° |
| 24 · este | 22,4° | 18,1° | 7,5° |
| 26 · oeste | 13,7° | 75,2° | 55,9° |
| 26 · este | 23,9° | 27,0° | 48,0° |
| Media, cuatro plumas | **19,0°** | **35,0°** | **29,7°** |

**[comprobado]** El tensor ayuda el 24 y falla el 26. La PCA del oeste del 26 apunta casi a lo largo del frente. El centro emisor también importa: no se ha demostrado que cada píxel de frente emita la misma cantidad de humo. La diferencia con la descripción visual «S–SSO» del oeste del 26 es precisamente una advertencia sobre ese anclaje; el recorte desplaza su resultado a 185,4°. No se adopta la orientación visual como verdad numérica. Claves: `escenas.26jul.plumas`, `controles.formatos.26jul.recorte-reescalado`.

### Alternativa medida: tramo cercano

**[comprobado]** Se reutiliza `rumbo_cerca_lejos_grados[0]`: vector desde el frente al centro ponderado del humo entre los percentiles 10 y 45 de distancia al frente. No se cambia la máscara ni se elige el tramo por su acuerdo con el sondeo. Si un intervalo de distancia queda vacío, ese rumbo y la curvatura se devuelven nulos. Claves: `escenas.*.plumas[].rumbo_cerca_lejos_grados`, `direccion.por_pluma.*.tramo_cercano`.

| Sistema | Tramo cercano, imagen | Tramo cercano, norte verdadero | Error del vector completo | Error del tramo cercano |
|---|---:|---:|---:|---:|
| 24 · oeste | 56,7° | 55,7° | 15,9° | 16,3° |
| 24 · este | 64,3° | 63,5° | 22,4° | 24,0° |
| 26 · oeste | 178,5° | 177,4° | 13,7° | 0,5° |
| 26 · este | 158,3° | 157,4° | 23,9° | 19,6° |
| Media, cuatro plumas | — | — | **19,0°** | **15,1°** |

**[comprobado]** Los errores usan la misma capa del sondeo y la misma convergencia que el vector completo. El tramo cercano mejora las dos plumas del 26 y empeora las dos del 24. Claves: `direccion.por_pluma.*.sondeo.errores_estimadores.tramo_cercano_grados`, `direccion.totales.estimadores_sondeo`.

**[hipótesis]** Se mantiene el vector completo como base de F1 y el cercano como alternativa experimental. Su mejora media no es uniforme y tampoco lo es su estabilidad frente al formato, comprobada abajo. **[derivado]** Al recortar cambian los percentiles de distancia, por lo que este «tramo cercano» tampoco está desligado del borde de la imagen. Para probar esa hipótesis convendría fijar una distancia al frente y validarla en otras escenas.

![Máscara y estimadores del 24](../prototipos/r6-humo/figuras/24jul.jpg)
![Máscara y estimadores del 26](../prototipos/r6-humo/figuras/26jul.jpg)

### Meteorología a la hora del paso y alrededor

**[comprobado]** Se consulta cada foco calculado, no un único punto para todo el incendio. Se interpolan componentes del viento a la hora del paso entre las horas enteras, y se conservan las horas 09–14 UTC. Superficie: IFS 9 km, IFS 0,25°, GFS, ICON, ERA5 y AROME. Altura: IFS 0,25°, GFS e ICON. IFS 0,25° devuelve nulos a 800 hPa en estas peticiones; ese nivel no entra en su media. Los niveles disponibles tienen el mismo peso: no se pondera por espesor en presión ni en altura. URLs, coordenadas de petición y de respuesta, unidades y horas: [`datos/referencias.json`](../prototipos/r6-humo/datos/referencias.json). Errores horarios: `direccion.por_pluma.*.modelos.*.*.error_09_14_min_max`.

**[comprobado]** Ejemplo completo con IFS 0,25°, a la hora del paso. Cada celda indica **km/h / dirección desde**; no son rachas. Clave: `direccion.por_pluma.*.modelos.ecmwf_ifs025`.

| Sistema | 10 m | 850 hPa | 700 hPa | Media vectorial de la capa |
|---|---:|---:|---:|---:|
| 24 · oeste | 16,2 / 196,4° | 20,3 / 235,6° | 48,9 / 225,9° | 34,5 / 228,8° |
| 24 · este | 21,8 / 227,7° | 40,4 / 242,3° | 67,5 / 223,0° | 53,2 / 230,2° |
| 26 · oeste | 6,4 / 184,1° | 3,1 / 357,3° | 29,7 / 348,7° | 16,4 / 349,5° |
| 26 · este | 9,9 / 323,3° | 17,2 / 332,0° | 33,4 / 349,7° | 25,0 / 343,7° |

**[comprobado]** Dispersión circular entre modelos a la hora del paso. En superficie entran las seis fuentes; en la capa, las tres con niveles. Clave: `direccion.por_pluma.*.dispersion_modelos`.

| Sistema | Desviación circular a 10 m | En la capa | Rango del error a 10 m de IFS 0,25°, 09–14 UTC |
|---|---:|---:|---:|
| 24 · oeste | 11,5° | 4,0° | 27,3–51,3° |
| 24 · este | 5,9° | 2,3° | 4,8–17,8° |
| 26 · oeste | 95,4° | 4,6° | 157,2–163,2° |
| 26 · este | 14,5° | 2,5° | 0,1–21,1° |

**[comprobado]** Comparando las mismas parejas de modelo y pluma, la media de capa mejora de 36,6° a 6,8°. Excluir los casos con velocidad superficial menor de 5 km/h deja **34,2° frente a 7,3°**, en once parejas. Usar solo 700 hPa da **10,3° de error medio**. Claves: `direccion.totales.pareado`, `pareado_sin_calma`, `700hPa`.

**[hipótesis]** Los resultados apoyan usar el humo como indicador del transporte en altura. No prueban una ley general: los modelos están correlacionados, las cuatro plumas pertenecen a dos días, y el mal acuerdo superficial occidental del 26 pesa mucho en la media.

**[literatura]** Los niveles de presión se dan sobre el nivel del mar, no sobre el suelo ([Open-Meteo](https://open-meteo.com/en/docs/historical-forecast-api)). **[comprobado]** En estos focos, 850 hPa queda aproximadamente entre **0,19 y 0,98 km sobre la elevación que devuelve la API**, y 700 hPa entre **1,83 y 2,59 km**. La media 850–700 es un comparador reproducible; no una media ponderada por la cantidad de humo en la capa real. Claves: `direccion.por_pluma.*.modelos.*.*.altura_sobre_suelo_api_m`.

**[comprobado]** IGRA confirma el lanzamiento de Barajas a las 11:15 UTC. A 850/700 hPa registra **8,5/20,7 m/s de 223°/218° el 24**, y **2,9/9,6 m/s de 360°/356° el 26**. La estación está a **66–94 km** de los focos calculados. Las columnas `ETIME` sitúan 850/700 hPa a las **11:17:14/11:22:30 UTC el 24** y **11:18:22/11:24:26 UTC el 26**. Es una observación regional y ascendente, no simultánea en todos los niveles ni situada dentro del incendio. Los registros originales recortados se guardan junto a sus columnas interpretadas. Claves: `direccion.por_pluma.*.sondeo`, `distancia_sondeo_km`; archivo de referencias, `radiosondeo`.

### Rachas del 24 y la cifra de El País

**[comprobado]** Rachas a 10 m del archivo de R04, entre 11 y 18 UTC (13–20 h peninsulares en julio, UTC+2), en el punto devuelto más próximo a cada foco. Cada celda indica **racha en km/h / dirección horaria desde, en grados**. La dirección es `wind_direction_10m`: no se conoce la dirección de cada racha. Coordenadas, distancia al foco y huellas de los archivos fuente: `rachas_24jul.*.focos`. Las series usan `wind_gusts_10m`.

| UTC | IFS 9 km · oeste | IFS 9 km · este | ERA5 · oeste | ERA5 · este | AROME · oeste | AROME · este |
|---|---:|---:|---:|---:|---:|---:|
| 11 | 52,6 / 216° | 45,0 / 225° | 47,5 / 222° | 47,2 / 231° | 53,6 / 233° | 41,8 / 226° |
| 12 | 57,2 / 216° | 50,0 / 228° | 51,5 / 225° | 51,1 / 233° | 57,6 / 238° | 42,1 / 237° |
| 13 | 58,0 / 219° | 53,3 / 229° | 54,0 / 227° | 53,6 / 234° | 58,7 / 237° | 43,6 / 239° |
| 14 | 60,5 / 225° | 55,1 / 231° | 54,4 / 227° | 54,4 / 234° | 63,4 / 233° | 47,5 / 238° |
| 15 | 63,7 / 227° | 58,0 / 229° | 52,9 / 229° | 54,0 / 237° | 61,2 / 233° | 47,2 / 237° |
| 16 | 58,7 / 231° | 61,6 / 226° | 49,7 / 234° | 52,6 / 240° | 56,9 / 234° | 46,4 / 236° |
| 17 | 58,7 / 233° | 61,6 / 228° | 45,4 / 239° | 49,7 / 243° | 52,6 / 230° | 46,1 / 235° |
| 18 | 56,5 / 234° | 59,8 / 236° | 41,4 / 242° | 45,7 / 243° | 52,6 / 229° | 45,4 / 233° |

**[comprobado]** Ninguna de estas seis series alcanza 65 km/h. Las más próximas son **IFS 9 km, oeste, 63,7 km/h a las 15 UTC**, con dirección horaria de 227°, y **AROME, oeste, 63,4 km/h a las 14 UTC**, con 233°. IFS llega a 61,6 km/h en el este a las 16–17 UTC; ERA5 alcanza como máximo 54,4 km/h en ambos focos a las 14 UTC. Claves: `rachas_24jul.*.focos.*.maximo_kmh`, `horas_maximo`, `horas_al_menos_65`.

**[literatura]** [El País](https://elpais.com/espana/2026-07-27/mapas-datos-e-imagenes-satelitales-muestran-como-el-viento-transformo-el-incendio-de-avila-y-madrid.html) dice «rachas de más de 65 km/h» y sitúa los gráficos meteorológicos en Navaluenga, con datos de Open-Meteo/ECMWF y horas peninsulares. **[derivado]** Los máximos de los focos de R06 quedan por debajo de ese umbral. Son otros puntos; no reproducen la serie de Navaluenga ni verifican su máximo. Esta comparación no verifica una racha observada. Las rachas de la tarde tampoco son el movimiento medio de la pluma durante el paso: no se usan para calibrar su dirección ni convertir longitud en velocidad. La noticia se ha reabierto en R15; no se ha recuperado su serie numérica completa.

![Viento por niveles y dirección inferida](../prototipos/r6-humo/figuras/perfiles.jpg)

### Formatos y controles

**[comprobado]** Ángulos respecto a la parte superior de la imagen, antes de corregir convergencia. El catálogo incluye once entradas de imágenes y una de bandas. La última columna muestra cuánto cambia cada pluma del 26 frente al PNG completo. Clave: `controles.formatos`.

| Variante | Consenso 24 | Consenso 26 | Diferencia oeste / este del 26 |
|---|---:|---:|---:|
| bandas | 58,7° | 157,7° | 5,6° / 0,2° |
| cb-por-defecto | 58,7° | 156,7° | 6,8° / 0,2° |
| cb-por-defecto-jpg | 58,6° | 160,6° | 1,8° / 0,5° |
| geotiff-8bit | 58,7° | 162,1° | 0,0° / 0,0° |
| jpg | 59,9° | 170,4° | 9,9° / 1,0° |
| png-lineal | 58,7° | 162,2° | 0,0° / 0,0° |
| recorte-reescalado | 59,9° | 178,3° | 21,1° / 2,7° |
| swir-b12-b11-b8a | 58,7° | 162,2° | 0,0° / 0,0° |
| swir-b12-b8-b4 | 58,7° | 161,9° | 0,3° / 0,0° |
| tamanos-distintos | 58,8° | 162,4° | 0,3° / 0,1° |
| true-color-cb-optimizado | 58,7° | 162,2° | 0,0° / 0,1° |
| true-color-hoc | 58,7° | 162,2° | 0,0° / 0,0° |

**[comprobado]** Variar el umbral del residuo azul entre 0,04 y 0,06 y la distancia de asociación entre 12 y 36 píxeles cambia el consenso del 24 entre **58,7–60,8°**, y el del 26 entre **158,3–163,5°**. El recorte afecta más que esos cambios de parámetros. Clave: `controles.sensibilidad`.

**[comprobado]** Variación del **tramo cercano** entre las mismas doce variantes: diferencia angular absoluta respecto al tramo cercano del PNG completo, por sistema. Clave: `controles.formatos.*.*.por_sistema.*.diferencia_cercano_grados`.

| Variante | 24 · oeste | 24 · este | 26 · oeste | 26 · este |
|---|---:|---:|---:|---:|
| bandas | 0,0° | 0,2° | 0,2° | 0,1° |
| cb-por-defecto | 0,0° | 0,1° | 0,5° | 0,5° |
| cb-por-defecto-jpg | 0,2° | 0,0° | 0,5° | 0,7° |
| geotiff-8bit | 0,0° | 0,0° | 0,0° | 0,0° |
| jpg | 2,9° | 0,3° | 2,6° | 0,4° |
| png-lineal | 0,0° | 0,0° | 0,0° | 0,0° |
| recorte-reescalado | 1,7° | 7,6° | 10,9° | 0,8° |
| swir-b12-b11-b8a | 0,0° | 0,0° | 0,0° | 0,0° |
| swir-b12-b8-b4 | 0,1° | 0,0° | 0,0° | 0,0° |
| tamanos-distintos | 0,2° | 0,0° | 0,1° | 0,0° |
| true-color-cb-optimizado | 0,1° | 0,0° | 0,0° | 0,0° |
| true-color-hoc | 0,1° | 0,0° | 0,0° | 0,0° |

**[comprobado]** El recorte del oeste del 26 cambia **21,1° el vector completo y 10,9° el cercano**. En el este del 24 ocurre lo contrario: **0,3° frente a 7,6°**. Los máximos entre formatos del cercano son 2,9°/7,6° el 24 y 10,9°/0,8° el 26, oeste/este. No hay una mejora uniforme en error y estabilidad. Clave: `resumen.*.variacion_estimadores_por_sistema`.

**[comprobado]** El 16 jul, 29 jul, 8 ago y Tres Cantos del 13 ago dan «sin pluma» y dirección nula. Las ocho orientaciones sintéticas tienen error máximo **0,006°**; la rotación y el reflejo reales, como máximo **0,091°**. Claves: `controles.negativos`, `cuentas.sinteticas`, `controles.equivariancia`. Las tolerancias de prueba son más amplias para admitir discretización: el test real frente al sondeo admite 30°, por separación regional, incertidumbre del frente y mezcla vertical. Esa tolerancia tampoco constituye calibración estadística.

## 4. Intensidad

### Dos pasadas del 26: qué se midió y qué se rechaza

**[comprobado]** Se lee una ventana común del complejo este a 20 m, con **614,123 s** entre pasadas. Se comparan tres ventanas amplias, el suelo B12 como control, residuo azul y B02 con paso alto, la envolvente suavizada, la diferencia respecto al 16 y una regresión local para descontar textura del suelo. La correlación de fase conserva varios picos. La correlación ordinaria de amplitud de la envolvente se mide aparte: blanquear el espectro vuelve a dar peso a pequeñas señales del suelo. Clave: `movimiento`.

**[derivado]** Si `d` es el desplazamiento observado en metros, con este y sur positivos:

```text
d = (0,287 h, 0,068 h) + Δt · (u_E, u_S)
u = [d − (0,287 h, 0,068 h)] / Δt
h_estacionaria = d · (0,287, 0,068) / (0,287² + 0,068²)
```

**[derivado]** Son dos ecuaciones y tres incógnitas: altura y dos componentes de velocidad. Para despejarlas hace falta una hipótesis adicional comprobable. La envolvente puede permanecer estacionaria con emisión y viento constantes; eso no implica que las bocanadas estén quietas. Los coeficientes geométricos proceden de R02 y se tratan como entrada, sin volver a descargar metadatos. La prueba manual combina una altura conocida y una velocidad conocida; clave: `cuentas.paralaje_manual`.

**[derivado]** Si el desplazamiento corregido es cero, la velocidad es cero y su rumbo es nulo: la calma no define una dirección.

**[comprobado]** Ajustar solo paralaje a los picos de correlación de amplitud de la envolvente produce:

| Ventana | Desplazamiento E / S | Altura si la envolvente es estacionaria | Residuo perpendicular |
|---|---:|---:|---:|
| Cerca | 2 / −29 px | −321 m, físicamente inválida | 574 m |
| Media | 15 / 1 px | 1005 m | 50 m |
| Lejos | 54 / 9 px | 3704 m | 74 m |

Clave: `movimiento.ventanas.*.campos.envolvente_amplitud[0]`. **[hipótesis]** La variación podría mezclar cambios de forma, alturas distintas y paralaje. Estos tres resultados no identifican una altura única.

**[comprobado]** El pico dominante de fase sigue en cero para residuo azul y B02 de las ventanas amplias. El mejor candidato no nulo tras descontar el suelo es **(66,124) px**. Solo es primero en una de nueve subventanas y aparece entre los tres primeros en dos. Al alinear el contenido denso con ese desplazamiento, Pearson es **−0,051**, frente a **0,295 sin moverlo**. Se rechaza como medida de advección. Clave: `movimiento.validacion_bocanada`.

**[derivado]** Si, pese a ese rechazo, se impusiera que el pico sigue una bocanada, resultaría **14,8 km/h hacia 160,0° para h=1600 m**; al variar h entre 500 y 3000 m, **15,9–13,6 km/h**. Es una solución condicionada de la ecuación, no velocidad medida. Clave: `movimiento.validacion_bocanada.candidato.velocidad_por_altura`.

**[comprobado]** Como comparación independiente, el sondeo del 26 marca 2,9 m/s a 850 hPa y 9,6 m/s a 700 hPa. Los modelos en el foco este dan aproximadamente 14,5–21,1 km/h a 850 hPa y 25,3–33,4 km/h a 700 hPa. Coincidir con parte de ese rango no valida un pico rechazado por las imágenes. Clave: `direccion.por_pluma.26jul_este`.

![Dos pasadas y picos de correlación](../prototipos/r6-humo/figuras/movimiento.jpg)

### Una sola imagen

**[comprobado]** Descriptores geométricos del PNG completo. La apertura es el intervalo p10–p90 de los ángulos de píxeles del humo vistos desde el centro del frente. Clave: `escenas.*.plumas`.

| Sistema | Elongación | Apertura | Coherencia del tensor |
|---|---:|---:|---:|
| 24 · oeste | 3,14 | 29,7° | 0,31 |
| 24 · este | 2,64 | 32,3° | 0,20 |
| 26 · oeste | 1,60 | 134,3° | 0,19 |
| 26 · este | 2,22 | 47,0° | 0,11 |

**[hipótesis]** La imagen del 24 es compatible con transporte más organizado y fuerte que la del 26. Una clase «fuerte» para el 24 y «moderado o más convectivo» para el 26 sería una hipótesis ajustada con esos dos ejemplos. No hay un control de calma, y una pluma ancha también puede salir de un frente largo o de convección intensa. Recomiendo mostrar estos descriptores, sin asignar todavía una clase de velocidad en F1.

**[literatura]** El número de convección de Byram compara flotabilidad y viento: `Nc = 2 g I / [ρ cp T (U−ROS)³]`. Requiere intensidad **por unidad de frente**, viento y avance; no basta con FRP total. Sullivan (2007) también encontró límites empíricos a las interpretaciones simples de estos números ([texto abierto, ecuación 2](https://openresearch-repository.anu.edu.au/server/api/core/bitstreams/4bed2949-296a-4a7e-a183-982dc3c27e67/content)).

**[derivado]** Un ejemplo con I=10 MW/m, ρ=1,2 kg/m³, cp=1005 J/(kg·K), T=300 K y avance nulo da Nc=**4,34, 0,54 y 0,068** para vientos de **5, 10 y 20 m/s**. Muestra la dependencia cúbica; no estima el viento del incendio. Clave: `cuentas.byram_ejemplo`. La potencia radiativa de R03 no se convierte aquí a intensidad lineal ni a potencia convectiva.

## 5. Humo frente a nube

### Reglas PNG y referencia provisional

**[hipótesis]** La conexión al frente y la persistencia del suelo en SWIR son las pistas más útiles para el reto. La blancura, la forma y la textura ayudan a revisar; aisladas no demuestran la clase. El prototipo usa umbrales de blancura visible y SWIR, el residuo azul inspirado en HOT y la conexión espacial. El tensor mide textura para la dirección, **no constituye un clasificador validado de nubes**.

**[comprobado]** Reglas operativas sobre reflectancia recuperada; el modo relativo transforma los umbrales de brillo a DN normalizado. Clave: `parametros.nube_*`.

| Clase | Regla PNG |
|---|---|
| Agua compatible | Mínimo de B02, B03 y B04 >0,23; B12 >0,26; B8A >0,30. |
| Hielo compatible | Mínimo visible >0,32; B8A >0,34; B12 <0,7·B8A; fuera de agua. El SWIR corto es oscuro **respecto al NIR**, no necesariamente oscuro en valor absoluto. |
| Humo candidato | Residuo azul >0,05, fuera de ambas firmas. El SWIR aún deja ver textura y contrastes del suelo. |

**[comprobado]** La referencia usa las bandas en bruto, incluyendo **B11, ausente del PNG SWIR por defecto**, y el cambio frente al 16. No consulta el residuo azul, la detección PNG ni SCL. Los bordes de cada clase se erosionan un píxel y el resto queda sin etiqueta. Esto no hace independientes sus reglas de nube: comparten umbrales con la clasificación PNG. Clave: `parametros.referencia_*`.

| Referencia provisional | Condiciones |
|---|---|
| Suelo estable | \|ΔB02\| <0,015 y \|ΔB11\| <0,04. |
| Humo compatible | ΔB02 >0,06; ΔB02−ΔB04 >0,02; \|ΔB11\| y \|ΔB12\| <0,06; mínimo visible <0,4; fuera de agua/hielo. |
| Agua compatible | ΔB02 >0,12; mínimo visible >0,35; B11 >0,45 y B12 >0,25. |
| Hielo compatible | ΔB02 >0,20; mínimo visible >0,45; B11 y B12 <0,6·B8A; fuera de agua. |

**[derivado]** La referencia de **nube es casi circular**. Para agua, mínimo visible >0,35 está dentro de >0,23 y B12 >0,25 casi coincide con >0,26. Para hielo, >0,45 y B12 <0,6·B8A vuelven a seleccionar una versión más estricta de >0,32 y B12 <0,7·B8A. B11 y la previa añaden información, pero los núcleos seleccionados casi obligan a coincidir con la regla PNG. Los tres píxeles de nube que pasan a humo **salen casi por construcción; no miden una tasa realista de confusión humo/nube**. Claves para comparar reglas: `parametros.nube_*`, `parametros.referencia_*`; conteo: `nubes.23.matriz` **[comprobado]**.

**[derivado]** La referencia de **humo** es más independiente porque exige ΔB02 frente al 16 y estabilidad del SWIR. Aun así, comparte bandas, selecciona núcleos y no es verdad de campo. La evidencia útil se apoya en esa comparación temporal, la revisión visual y el control completo del 23 sin pluma pese a sus nubes. **[hipótesis]** Puede confundir humo fino con cirro y excluir humo opaco. En el 23, «humo compatible» tampoco demuestra que el velo sea humo y no otra capa fina. Los umbrales de hielo se eligieron tras revisar las bandas del 23. La sensibilidad al modificar los umbrales un 20 % está en `nubes.*.sensibilidad_referencia`.

### Matriz por píxel

**[comprobado]** Filas: referencia; columnas: clasificación espectral PNG antes de exigir conexión al frente. Son píxeles de la malla de trabajo. Clave: `nubes.*.matriz`.

| Fecha · referencia | Suelo / no detectado | Humo | Nube |
|---|---:|---:|---:|
| 23 · suelo | 965 | 18 | 2 |
| 23 · humo compatible | 1650 | 7709 | 329 |
| 23 · agua compatible | 0 | 3 | 13381 |
| 23 · hielo compatible | 0 | 0 | 14143 |
| 24 · suelo | 286416 | 432 | 9 |
| 24 · humo compatible | 309 | 66874 | 8 |
| 26 · suelo | 403779 | 495 | 24 |
| 26 · humo compatible | 873 | 140707 | 325 |

**[comprobado]** La máscara espectral conserva 79,6 % del velo compatible del 23. La salida F1 no le asigna dirección ni zona oculta conectada, al faltar un frente asociado. En el 24 y el 26 la máscara conectada conserva 98,5 % y 97,4 % de la referencia de humo. Sus matrices completas también están en `nubes.*.matriz_F1`. No hay núcleos de referencia de nube etiquetados en esos dos días; eso no prueba ausencia de cualquier nube fina.

**[comprobado]** Al evaluar todos los candidatos, el riesgo de bordes de nube es grande: el 23 hay **79.160 candidatos espectrales a humo**, de los que **55.678 —70,3 %— quedan a ≤1000 m de la máscara de nube**; **23.482** quedan más lejos. Se mide distancia euclídea en la malla de trabajo de 60 m, antes de exigir conexión al foco y excluyendo los píxeles ya clasificados como nube. Clave: `nubes.23.riesgo_borde_nube`.

**[derivado]** La proximidad es un indicador de contaminación por bordes, no una etiqueta que demuestre que todos esos candidatos son falsos: también puede haber humo junto a una nube. **[comprobado]** Con la asociación al frente, el 23 devuelve **«sin pluma», cero píxeles de humo conectado y 77.117 píxeles de nube**. Claves: `nubes.23.estado_F1`, `pixeles_humo_conectado`, `pixeles_nube_png`. **[hipótesis]** Este control limita el riesgo de una dirección inventada en esa escena, pero no demuestra que el clasificador espectral separe bien todos los bordes.

**[comprobado]** Se revisaron visualmente los recortes de suelo, velo, cúmulos brillantes y nube cian del 23, y humo del 24/26. La última columna muestra la referencia: gris sin etiqueta, marrón suelo, azul humo compatible, blanco agua y cian hielo compatible. Los recortes y la clasificación se regeneran con el estudio.

![Recortes y referencia provisional](../prototipos/r6-humo/figuras/nubes.jpg)

**[hipótesis]** Casos que requieren revisión:

| Caso | Límite y acción recomendada |
|---|---|
| Cirro fino | Puede aumentar azul y dejar ver SWIR igual que el humo. Pedir conexión al frente y conservar la duda. |
| Pirocúmulo | La condensación puede dar firma de nube dentro de una columna de incendio. No interpretar «nube» como ausencia de relación con el fuego. |
| Humo sobre nube | Las firmas se mezclan; no prometer una máscara de opacidad. |
| Suelo claro | Puede saturar el SWIR y simular un foco. Exigir contraste espectral y coherencia espacial. |
| B12–B11–B8A | No tiene B04 en SWIR: no se busca su velo azul ni se usa esa banda para reconocer el render. B8A está en el azul; se mantiene la pista NIR/SWIR. |
| Barra, logo y escala | Excluirlos en el triaje. R05 aporta `con_barra`, pero R06 no ensaya aquí las exportaciones reales decoradas ni integra su máscara. El catálogo de doce casos no cubre esta condición. |

## 6. Qué permite cada escenario

**[hipótesis]** Separar las capacidades de esta forma:

| Escenario | Resultado defendible | Qué añade |
|---|---|---|
| 1 · dos imágenes | Humo conectado, zona potencialmente oculta, ángulo en la imagen, sensibilidad y «sin pluma». | Ninguna velocidad física, altura ni norte verdadero sin información adicional. Render desconocido: provisional. |
| 2 · imágenes + públicos | Lo anterior, situado en el mapa, con comparación meteorológica. | Orientación y métrica comprobables, previa temporal, observaciones y modelos por niveles. |
| 3 · bandas o GeoTIFF, sin públicos | Geometría conocida; con bandas, pruebas espectrales sin inversión de render. | B11 mejora la separación. Solo un GeoTIFF RGB no añade bandas ni resuelve saturación. Sin previa no existe la referencia temporal de §5. |
| 4 · bandas + públicos | Comparación temporal y por niveles, sombras y ensayos entre pasadas. | Permite intentar altura y velocidad; este ensayo no las identifica conjuntamente con fiabilidad. |

## 7. Límites y siguientes pasos

- **[comprobado]** El frente no se reduce sin consecuencias a un punto. En el 26, compresión, saturación y recorte cambian el centro emisor y el resultado. Los umbrales mínimos además descartan plumas pequeñas. Claves: `controles.formatos`, `parametros`.
- **[derivado]** Las plumas cortadas por el borde tienen un centro de masas condicionado por el encuadre. El rumbo mezcla emisión desde distintos tramos, distintas edades del humo y posiblemente distintas alturas. El método no separa esas contribuciones.
- **[comprobado]** No se han demostrado velocidades desde una imagen ni un desplazamiento de bocanada aceptable entre pasadas. La clase de viento queda como hipótesis. Clave: `movimiento.validacion_bocanada.aceptado`.
- **[comprobado]** Como contraste de altura, se reutilizaron `zona_sombra` y `distancia_hacia` de R05 con oscurecimiento frente a la previa. En el este, las separaciones medianas son **600 m el 24 y 660 m el 26**; multiplicadas por la tangente de la elevación solar dan **1,31 y 1,41 km**. Los intervalos p10–p90 son amplios. Clave: `sombras`. **[derivado]** Son cotas geométricas aproximadas de borde, condicionadas por selección de sombra, relieve, espesor y vista oblicua. No son una altura de inyección validada.
- **[comprobado]** No se reproduce literalmente la mediana de 760 m de R05: aquí se trabaja a una resolución menor y con otra selección espacial y espectral de sombra. No se ha ejecutado una réplica idéntica de aquel cálculo; **no se declara falso el resultado de R05**. El valor del 26 tampoco valida las alturas de la correlación de la envolvente. Clave: `sombras`.
- **[comprobado]** Los cambios de dirección entre sectores cercanos y lejanos son aproximadamente **3,2°/1,0° el 24** y **10,1°/6,0° el 26**, oeste/este. Clave: `escenas.*.plumas[].curvatura_grados`. **[hipótesis]** No basta para atribuir la curvatura al giro del viento con altura: también cambian el frente emisor y la hora de emisión.
- **[derivado]** Para paralaje entre bandas, `d ≈ V_sat·Δt·h/H_sat`. Con los parámetros orbitales publicados y h=1600 m, retardos **supuestos** de 0,5–1 s dan **0,38–0,76 px a 20 m**. Clave: `cuentas.paralaje_bandas_hipotetico`. No se verificó el retardo B02–B04 de estos gránulos. Además habría advección y diferencias espectrales del objeto. **[hipótesis]** No implementarlo en F1; antes hacen falta metadatos por banda, resolución nativa y una estimación conjunta de movimiento y altura.
- **[hipótesis]** Siguiente prioridad: anotar plumas y frentes emisores de manera independiente, incluyendo humo pequeño y nubes difíciles; probar otros días; medir tiempo en el portátil objetivo. Después, estudiar la bocanada candidata con seguimiento local y validación visual de correspondencias. No seleccionar un pico por encajar con el viento esperado.

## 8. Referencias y alcance de lectura

1. **[literatura]** [Schuit et al. (2023), *Automated detection and monitoring of methane super-emitters using satellite data*, §2.3](https://acp.copernicus.org/articles/23/9071/2023/acp-23-9071-2023.html). Leídos método de PCA ponderada y contraste con ERA5. Ancla el procedimiento geométrico en plumas de metano; no valida su traslado a humo de frentes extensos.
2. **[literatura]** [Zhao et al., *Learning Class-Specific Spectral Patterns…*, introducción y §2.1](https://arxiv.org/html/2310.01711v1). Leídos el problema espectral humo/nube y los límites de generalizar umbrales. No se entrenó su modelo.
3. **[literatura]** [Val Martin et al. (2010), *Smoke injection heights from fires in North America*](https://acp.copernicus.org/articles/10/1491/2010/acp-10-1491-2010.html). Leído el resumen publicado: MISR muestra gran variación de alturas y dependencia atmosférica y del fuego. No se traslada una altura de su climatología a este incendio.
4. **[literatura]** [*Aircraft Detection above Clouds by Sentinel-2 MSI Parallax* (2021), §2.3–2.4](https://www.mdpi.com/2072-4292/13/15/3016). Leídas las ecuaciones que mezclan velocidad, altura y retardo de adquisición, y los parámetros orbitales. Es la base del cálculo de viabilidad entre bandas, no un ensayo local con humo.
5. **[literatura]** [Sullivan (2007), *Convective Froude number and Byram’s energy criterion…*](https://openresearch-repository.anu.edu.au/server/api/core/bitstreams/4bed2949-296a-4a7e-a183-982dc3c27e67/content). PDF abierto; leídos resumen, introducción y ecuación 2. Se usan unidades SI coherentes en el ejemplo.
6. **[literatura]** [Open-Meteo, Historical Forecast API](https://open-meteo.com/en/docs/historical-forecast-api). Leídas cobertura, unión de primeras horas de pronóstico y variables de presión. Estos productos de pronóstico histórico se distinguen de ERA5. Los datos descargados conservan proveedor, modelo, coordenadas, unidades y URL.
7. **[literatura]** [NOAA NCEI, formato IGRA 2](https://www.ncei.noaa.gov/data/integrated-global-radiosonde-archive/doc/igra2-data-format.txt). Leídas cabeceras, presión, altura, dirección, velocidad y tiempo de lanzamiento. Se descargó y recortó el archivo anual de SPM00008221 con `descargar.py`.
8. **[literatura · sin verificar el texto del artículo]** [Frantz et al. (2018), *Improvement of the Fmask algorithm for Sentinel-2 images…*](https://doi.org/10.1016/j.rse.2018.04.046). Solo se pudo leer la [ficha bibliográfica del autor](https://geoinformatics.gitlab-pages.uni-trier.de/publications/Frantz.html). No sustenta aquí ninguna cifra ni resultado local.
9. **[comprobado]** Código reutilizado y contrastado: [R01, renders](../prototipos/r1-render/render.py), [R05, residuo azul y sombras](../prototipos/r5-falsos-positivos/humo.py), [R02, geometría de dos pasadas](velocidad-propagacion.md). Las huellas del código importado quedan en `procedencia`. Se reutiliza directamente el ajuste corregido de R05 y se conserva su residuo vertical; no se modifica su archivo.

## 9. Cómo reproducirlo

**[comprobado]** Desde la raíz del repositorio, con los datos locales del catálogo y de R04 disponibles:

```bash
uv run research/prototipos/r6-humo/estudio.py
uv run --with pytest --with-requirements research/prototipos/r6-humo/estudio.py pytest research/prototipos/r6-humo
```

**[comprobado]** El primer comando usa las referencias guardadas y los archivos meteorológicos locales de R04, ejecuta todos los experimentos y reescribe `resultados.json` y las cinco figuras. El segundo ejecuta pytest sin modificar los resultados. Los datos del estudio no requieren consultas de red; `uv` puede descargar las dependencias si faltan. Los tiempos del estudio completo incluyen lectura de variantes, generación de figuras y experimentos repetidos; el tiempo del detector que importa a F1 está separado en `tiempos`. El uso máximo de memoria está en `ejecucion.memoria_maxima_mib`.

**[comprobado]** Para volver a consultar las referencias públicas, antes de los dos comandos anteriores:

```bash
uv run research/prototipos/r6-humo/descargar.py
```

**[comprobado]** Ese script vuelve a localizar los focos, consulta IFS 0,25°, GFS e ICON, recorta las referencias locales de IFS 9 km, ERA5 y AROME, y descarga solo el sondeo anual para conservar los registros útiles. No descarga escenas. El archivo conservado ocupa aproximadamente **73 KB**; ninguna figura supera **300 KB**. Claves: `resumen.datos_bytes`, `resumen.figuras_bytes`. Una nueva consulta puede incorporar revisiones de los proveedores; para repetir exactamente esta comparación, conservar el JSON suministrado.
