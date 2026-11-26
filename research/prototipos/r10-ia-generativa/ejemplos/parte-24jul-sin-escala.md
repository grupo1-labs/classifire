# Parte de situación — análisis 49c0e81b371a814b

**Situación:** Detectado: área quemada: 387.376 px² (horquilla 239.657–599.705 px²). Sin calcular: fuego activo, humo. Imagen de 3.864×2.564 px sin escala.

## Cifras clave
- Área quemada: 387.376 px² (horquilla 239.657–599.705 px²); perímetro 165.226 px (suma de los bordes de 10.374 trozos).

## Fuego activo
No calculado: «Pendiente de F1.». No verlo no significa que no exista: no se puede ni afirmar ni descartar fuego activo.

## Área quemada
Detectado con el detector nbr-reference (método «Línea base: NBR = (B8A − B12) / (B8A + B12) < −0,1 sobre los píxeles válidos (R09).»).
- Área: 387.376 px² (horquilla 239.657–599.705 px²).
- Perímetro: 165.226 px (suma de los bordes de 10.374 trozos).
- Por nivel: probable 173.023 px²; posible 214.353 px².
- Trozos: 10.374; el mayor, 173.494 px².
- Avisos: «Línea base con umbral optimista: −0,1 se eligió sobre la misma verdad de EMS con la que se compara (R09) y no se ha validado en otra escena.»; «Delimitación fragmentada: el área cambia más de un 30 % al mover el borde 1 px (horquilla de R11).».

## Humo y dirección
No calculado: «Pendiente de F1.».

## Lo que no vemos y calidad de la entrada
- Fecha y hora de la imagen: desconocidas (el contrato no las trae).
- Fuego activo: no calculado («Pendiente de F1.»).
- Humo: no calculado («Pendiente de F1.»).
- El render: aproximado (True Color: lineal ×2,5 (≈ supuesto) · SWIR: lineal ×2,5 (≈ supuesto)).
- La escala: falta. Se suponen 60 m/px solo para los filtros; las medidas van en píxeles.
- La georreferencia: falta. Sin coordenadas: el resultado no se sitúa en el mapa.

## Fuera del alcance de este análisis
- Medios de extinción y recursos desplegados: no se pueden contar desde dos imágenes.
- Evacuaciones, personas afectadas y víctimas.
- Meteorología en superficie (viento, temperatura, humedad): el satélite solo ve la dirección del humo en altura.
- Causa del incendio.
- Situación operativa e índice de gravedad potencial (INFOMA): los fija la dirección del plan.

Son los campos de los formatos de parte reales (ICS-209, parte de incendio de la EGIF, INFOMA, Copernicus EMS y METHANE; ver fuentes.md §2) que dos imágenes no permiten rellenar; piden datos de otra procedencia, no un análisis de satélite.

## Avisos operativos
- La delimitación del área quemada está fragmentada (el área cambia más de un 30 % al mover el borde 1 px): no usar el área como medida de catastro.
- Sin escala: todas las cifras van en píxeles.
- Sin coordenadas: el resultado no se sitúa en el mapa.
- No hay datos de fuego activo: no descartar fuego activo en la zona.

## Procedencia
- Esquema 1.1.0 · análisis 49c0e81b371a814b.
- Fuego activo: detector seed-growth.
- Área quemada: detector nbr-reference, método «Línea base: NBR = (B8A − B12) / (B8A + B12) < −0,1 sobre los píxeles válidos (R09).».
- Humo: detector blue-residual.
- Tiempo total del análisis: 2,36 s.
