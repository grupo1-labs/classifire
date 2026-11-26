# Parte de situación — análisis r10-sintetico-completo

**Situación:** Detectado: fuego activo: 10,6 ha (horquilla 8,4–12,9 ha); área quemada: 32,5 ha (horquilla 21,5–48,8 ha); humo: 50,0 ha (horquilla 45,5–54,5 ha). El humo va hacia 120° ±35°. Imagen de 200×150 px a 10 m/px.

## Cifras clave
- Fuego activo: 10,6 ha (horquilla 8,4–12,9 ha) · 0,11 km²; perímetro 2.240 m (2,2 km) (suma de los bordes de 3 trozos).
- Área quemada: 32,5 ha (horquilla 21,5–48,8 ha) · 0,33 km²; perímetro 3.500 m (3,5 km) (suma de los bordes de 3 trozos).
- Humo: 50,0 ha (horquilla 45,5–54,5 ha) · 0,50 km²; perímetro 4.500 m (4,5 km).

## Fuego activo
Detectado con el detector seed-growth (método «Semilla B12 ≥ 0,35 con cociente B12/B8A ≥ 4; crecimiento por vecindad (R01).»).
- Área: 10,6 ha (horquilla 8,4–12,9 ha) · 0,11 km².
- Perímetro: 2.240 m (2,2 km) (suma de los bordes de 3 trozos).
- Por nivel: alto 4,0 ha (horquilla 3,2–4,8 ha); medio 4,0 ha (horquilla 3,2–4,8 ha); bajo ≥ 2,6 ha (es un mínimo).
- Trozos: 3; el mayor, 4,0 ha.

## Área quemada
Detectado con el detector nbr-reference (método «Línea base: NBR = (B8A − B12) / (B8A + B12) < −0,1 sobre los píxeles válidos (R09).»).
- Área: 32,5 ha (horquilla 21,5–48,8 ha) · 0,33 km².
- Perímetro: 3.500 m (3,5 km) (suma de los bordes de 3 trozos).
- Por nivel: probable 24,5 ha (horquilla 22,3–26,9 ha); posible 8,0 ha (horquilla 6,8–9,2 ha).
- Trozos: 3; el mayor, 24,0 ha.
- Avisos: «Línea base con umbral optimista: −0,1 se eligió sobre la misma verdad de EMS con la que se compara (R09).»; «Delimitación fragmentada: el área cambia más de un 30 % al mover el borde 1 px (horquilla de R11).».

## Humo y dirección
Humo detectado: área 50,0 ha (horquilla 45,5–54,5 ha) · 0,50 km².
Dirección: hacia 120° (incertidumbre ±35°, que no es un intervalo de confianza); 0° = norte verdadero. Plumas: 1) hacia 115° ±35°, frente activo (50, 40), humo (70, 20); 2) hacia 128° ±40°, frente activo (70, 40), humo (95, 15).

## Lo que no vemos y calidad de la entrada
- Fecha y hora de la imagen: desconocidas (el contrato no las trae).

## Fuera del alcance de este análisis
- Medios de extinción y recursos desplegados: no se pueden contar desde dos imágenes.
- Evacuaciones, personas afectadas y víctimas.
- Meteorología en superficie (viento, temperatura, humedad): el satélite solo ve la dirección del humo en altura.
- Causa del incendio.
- Situación operativa e índice de gravedad potencial (INFOMA): los fija la dirección del plan.

Son los campos de los formatos de parte reales (ICS-209, parte de incendio de la EGIF, INFOMA, Copernicus EMS y METHANE; ver fuentes.md §2) que dos imágenes no permiten rellenar; piden datos de otra procedencia, no un análisis de satélite.

## Avisos operativos
- La delimitación del área quemada está fragmentada (el área cambia más de un 30 % al mover el borde 1 px): no usar el área como medida de catastro.
- El humo tapa más del 5 % de la imagen: el área quemada puede estar incompleta.

## Procedencia
- Esquema 1.1.0 · análisis r10-sintetico-completo.
- Fuego activo: detector seed-growth, método «Semilla B12 ≥ 0,35 con cociente B12/B8A ≥ 4; crecimiento por vecindad (R01).».
- Área quemada: detector nbr-reference, método «Línea base: NBR = (B8A − B12) / (B8A + B12) < −0,1 sobre los píxeles válidos (R09).».
- Humo: detector blue-residual, método «Residuo azul: el humo no tiene el residuo azul de la vegetación sana (R06).».
- Tiempo total del análisis: 0,16 s.
