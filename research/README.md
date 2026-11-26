# Investigación

Cada investigación (R01–R36) responde a una pregunta concreta antes de tocar el producto. La nota está en [`teledeteccion/`](teledeteccion/) y el código con el que se midió, en [`prototipos/`](prototipos/). El código de producción cita la investigación de la que sale (por ejemplo, `burned_area.py` cita R05, R18, R22 y R26).

## Cómo leer las notas

- **Son un cuaderno de laboratorio con fecha.** Lo que una nota dice de la aplicación («hoy», «en `main`», «aún no») es de ese día. El estado actual está en el código y en las pruebas.
- **El criterio se fija antes de mirar los datos.** Las notas lo dicen con la hora («fijado a las 11:45, antes de ver datos nuevos»), y las sondas congeladas (`CONGELADO.md`, `CONGELADAS.md`) no se tocan después.
- **Una investigación se verifica aparte.** Varias tienen una verificación con código propio que intenta refutar las cifras (`verificacion/`, `verificar-*/`), y las revisiones R13, R15, R26 y R29 repasan otras.
- **«F1»** es la cadena de detección del escenario 1 tal como estaba en `main` ese día (`backend/src/wildfire/core/detectors/`). Las fases del desarrollo iban de F0 a F5.
- **«El jueves»** es el 15 oct de 2026, cuando llegaron los pares oficiales (el triaje). **«La congelación»** es el corte de las 20:00 de ese día ([GLOSSARY.md](../GLOSSARY.md)).
- Los resultados generados no se versionan: se rehacen con cada prototipo ([`prototipos/LEEME-RESULTADOS.md`](prototipos/LEEME-RESULTADOS.md)).

## Índice

| R | Pregunta | Nota | Prototipo |
|---|---|---|---|
| R01 | ¿Cómo se vuelve del render de Copernicus Browser a la reflectancia? | [render-a-reflectancia.md](teledeteccion/render-a-reflectancia.md) | [r1-render](prototipos/r1-render/) |
| R02 | ¿Se mide la velocidad del fuego con dos pasadas separadas 10 minutos? | [velocidad-propagacion.md](teledeteccion/velocidad-propagacion.md) | [r2-velocidad](prototipos/r2-velocidad/) |
| R03 | ¿Qué temperatura e intensidad del fuego se sacan del SWIR? | [intensidad-fuego.md](teledeteccion/intensidad-fuego.md) | [r3-intensidad](prototipos/r3-intensidad/) |
| R04 | ¿Cómo se modelan la propagación potencial, el combustible y el riesgo de expansión? | [propagacion-y-riesgo.md](teledeteccion/propagacion-y-riesgo.md) | [r4-propagacion](prototipos/r4-propagacion/) |
| R05 | ¿Qué falsos positivos físicos aparecen y cómo se quitan? | [falsos-positivos.md](teledeteccion/falsos-positivos.md) | [r5-falsos-positivos](prototipos/r5-falsos-positivos/) |
| R06 | ¿Sirve el humo para estimar el viento? | [humo-y-viento.md](teledeteccion/humo-y-viento.md) | [r6-humo](prototipos/r6-humo/) |
| R07 | ¿Cómo se sitúa en el mapa una imagen sin coordenadas? | [georreferenciacion.md](teledeteccion/georreferenciacion.md) | [r7-registro](prototipos/r7-registro/) |
| R08 | ¿Se puede llevar el SWIR de 20 a 10 m? | [superresolucion.md](teledeteccion/superresolucion.md) | [r8-superresolucion](prototipos/r8-superresolucion/) |
| R09 | ¿Cómo se valida frente a Copernicus EMS y EFFIS, y con qué métricas? | [metodologia-operativa.md](teledeteccion/metodologia-operativa.md) | [r9-metricas](prototipos/r9-metricas/) |
| R10 | ¿Cómo se hacen útiles y fiables el parte de situación y el asistente con IA generativa? | [ia-generativa.md](teledeteccion/ia-generativa.md) | [r10-ia-generativa](prototipos/r10-ia-generativa/) |
| R11 | ¿Cómo se enseña la incertidumbre en un entorno crítico? | [visualizar-incertidumbre.md](teledeteccion/visualizar-incertidumbre.md) | [r11-incertidumbre](prototipos/r11-incertidumbre/) |
| R12 | ¿Qué traen de verdad las exportaciones de Copernicus Browser? | [data/cb-exportaciones](../data/cb-exportaciones/2026-07-24/LEEME.md) | [r12-exportaciones](prototipos/r12-exportaciones/) |
| R13 | Revisión de R07 con las exportaciones reales | dentro de [georreferenciacion.md](teledeteccion/georreferenciacion.md) | — |
| R15 | Revisión adversarial de R03, R04 y R12 | dentro de sus notas; sus hallazgos, `R15-…-H…`, en las pruebas | — |
| R16 | ¿El análisis generaliza a incendios de otros sitios? | [generalizacion.md](teledeteccion/generalizacion.md) | [r16-generalizacion](prototipos/r16-generalizacion/) |
| R17 | ¿Por qué salen las orillas del agua como área quemada? | [orillas-de-agua.md](teledeteccion/orillas-de-agua.md) | [r17-orillas](prototipos/r17-orillas/) |
| R18 | ¿Qué se hace con los trozos sueltos «posibles»? | [trozos-sueltos.md](teledeteccion/trozos-sueltos.md) | [r18-trozos-sueltos](prototipos/r18-trozos-sueltos/) |
| R19 | ¿Se distingue una cicatriz vieja del quemado fresco con un solo par? | [cicatriz-vieja.md](teledeteccion/cicatriz-vieja.md) | [r19-cicatriz-vieja](prototipos/r19-cicatriz-vieja/) |
| R20 | ¿Se puede decidir el pasto seco trozo a trozo? | [pasto-seco.md](teledeteccion/pasto-seco.md) | [r20-pasto-seco](prototipos/r20-pasto-seco/) |
| R21 | ¿Qué se quita con datos externos guardados sin conexión? | [datos-externos-ajenos.md](teledeteccion/datos-externos-ajenos.md) | [r21-datos-externos](prototipos/r21-datos-externos/) |
| R22 | ¿Qué marca la cadena en escenas sin incendio? | [trampas-sin-incendio.md](teledeteccion/trampas-sin-incendio.md) | [r22-trampas](prototipos/r22-trampas/) |
| R23 | ¿Qué se nos escapa frente a EMS? | [omision-frente-a-ems.md](teledeteccion/omision-frente-a-ems.md) | [r23-omision](prototipos/r23-omision/) |
| R24 | ¿Aguantan las reglas de R16–R23 una validación cruzada? | [validacion-reglas.md](teledeteccion/validacion-reglas.md) | [r24-validacion](prototipos/r24-validacion/) |
| R25 | ¿Cómo funciona en los incendios de Madrid, fuera de muestra? | [incendios-de-madrid.md](teledeteccion/incendios-de-madrid.md) | [r25-madrid](prototipos/r25-madrid/) |
| R26 | Revisión adversarial de R16–R23 y R25 | [revision-de-la-noche.md](teledeteccion/revision-de-la-noche.md) | [r26-revision](prototipos/r26-revision/) |
| R27 | ¿Cómo van esas reglas en los incendios de Madrid? | [reglas-en-madrid.md](teledeteccion/reglas-en-madrid.md) | [r27-reglas-madrid](prototipos/r27-reglas-madrid/) |
| R28 | ¿Se ve el fuego activo fuera de Sierra Oeste? | [fuego-fuera-de-sierra-oeste.md](teledeteccion/fuego-fuera-de-sierra-oeste.md) | [r28-fuego](prototipos/r28-fuego/) |
| R29 | Revisión a fondo de las orillas (R17) y los trozos sueltos (R18) | [revision-orillas-y-sueltos.md](teledeteccion/revision-orillas-y-sueltos.md) | [r29-revision-reglas](prototipos/r29-revision-reglas/) |
| R30 | ¿Una guarda local de nubes evita quitar orillas bajo las nubes? | [guarda-local-de-nubes.md](teledeteccion/guarda-local-de-nubes.md) | [r30-guarda-nubes](prototipos/r30-guarda-nubes/) |
| R31 | ¿Un detector de nubes estricto sirve para esa guarda? | [detector-de-nubes-estricto.md](teledeteccion/detector-de-nubes-estricto.md) | [r31-nubes-estrictas](prototipos/r31-nubes-estrictas/) |
| R32 | ¿Se quitan el agua y el vaso de los embalses con datos externos? | [agua-con-datos-externos.md](teledeteccion/agua-con-datos-externos.md) | [r32-agua-externa](prototipos/r32-agua-externa/) |
| R33 | ¿Y con modelos de visión? | [agua-con-modelos-de-vision.md](teledeteccion/agua-con-modelos-de-vision.md) | [r33-vision-agua](prototipos/r33-vision-agua/) |
| R34 | ¿Cabe `orilla_estricta` en el presupuesto de tiempo con el mismo resultado? | [orilla-estricta-rapida.md](teledeteccion/orilla-estricta-rapida.md) | [r34-orilla-rapida](prototipos/r34-orilla-rapida/) |
| R35 | ¿Se sitúan en el mapa imágenes de zonas que no conocemos? | [situar-zonas-nuevas.md](teledeteccion/situar-zonas-nuevas.md) | [r35-zonas-nuevas](prototipos/r35-zonas-nuevas/) |
| R36 | ¿Se recuperan las islas que no ardieron dentro del incendio? | [islas-sin-quemar.md](teledeteccion/islas-sin-quemar.md) | [r36-islas](prototipos/r36-islas/) |

No hay R14 en el repositorio.

## Notas de contexto

Las primeras búsquedas (10 oct), antes de las investigaciones numeradas:

- [sentinel-2.md](teledeteccion/sentinel-2.md): lo necesario de Sentinel-2 para el reto.
- [deteccion-incendios.md](teledeteccion/deteccion-incendios.md): qué se puede medir de un incendio y con qué técnicas.
- [eventos-madrid.md](teledeteccion/eventos-madrid.md): los incendios candidatos al reto en la Comunidad de Madrid.
- [papers.md](teledeteccion/papers.md): los artículos útiles, con lo que se leyó de cada uno.

## Sondas del día del reto

En [`prototipos/`](prototipos/), sin número de investigación:

- [`triaje-15-oct/`](prototipos/triaje-15-oct/): las medidas de los tres pares oficiales al llegar, de donde salen las cifras frente a EMS del README.
- [`paso-sin-carbon/`](prototipos/paso-sin-carbon/): lo que quita el paso de R22 en los pares oficiales, antes de integrarlo.
- [`defensa-cifras/`](prototipos/defensa-cifras/): los tres pares oficiales frente a EMS con la app de `main`.
- [`ensayo-20h/`](prototipos/ensayo-20h/): el ensayo de las 20:00 con la batería de R35, por la CLI y por la web.
