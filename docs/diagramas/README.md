# Diagramas

Cada diagrama tiene dos versiones:

- **HTML editable** (la fuente): se abre en el navegador.
- **PNG a 2×**: solo el diagrama. Sirve para GitHub y para el PDF de la presentación.

El estilo es el perfil `indra` (paleta de indragroup.com). Si cambias un HTML, vuelve a exportar su PNG:

```bash
python3 scripts/exportar_diagramas.py docs/diagramas/<diagrama>.html
```

Hace falta Chromium o Chrome.

## El reto (se usan en el README)

| # | Diagrama | Archivos | Se genera con |
|---|---|---|---|
| 1 | El reto en una imagen | [HTML](1-reto.html) · [PNG](1-reto.png) | `scripts/construir_diagrama_reto.py` (lleva miniaturas reales) |
| 2 | Los cuatro escenarios | [HTML](2-escenarios.html) · [PNG](2-escenarios.png) | a mano |
| 3 | ¿En qué escenario estamos? (triaje) | [HTML](3-triaje.html) · [PNG](3-triaje.png) | a mano |
| 4 | Qué entregamos en cada escenario | [HTML](4-que-entregamos.html) · [PNG](4-que-entregamos.png) | a mano |
| 5 | La base común y las piezas que cambian | [HTML](5-base-y-piezas.html) · [PNG](5-base-y-piezas.png) | a mano |
| anexo | Catálogo de variantes de formato (A1–A8) | [HTML](anexo-formatos.html) · [PNG](anexo-formatos.png) | `scripts/construir_catalogo_formatos.py` (lleva miniaturas reales) |

## Para el jurado

Los ven los mentores mientras eligen finalistas (15 oct) y el jurado en la final (16 oct). Una idea por diagrama, en 16:9 y con el título dentro, así que el PNG se enseña tal cual. Las miniaturas salen del par oficial de Ávila-Madrid y de su análisis, y cada script dice cómo se rehace. Los 7, 8 y 9 se rehicieron el 26 nov con el código de este repositorio; las cifras frente a EMS del 9 son las medidas el 15 oct.

| # | Diagrama | Archivos | Se genera con |
|---|---|---|---|
| 6 | La arquitectura real: el camino de un par, de los JPEG a la web | [HTML](6-arquitectura.html) · [PNG](6-arquitectura.png) | `scripts/construir_diagrama_arquitectura.py` |
| 7 | Cómo detectamos y por qué: del JPEG a cada capa | [HTML](7-como-detectamos.html) · [PNG](7-como-detectamos.png) | `scripts/construir_diagrama_deteccion.py` |
| 8 | De la imagen al comunicado, frente a Copernicus EMS | [HTML](8-de-la-imagen-al-comunicado.html) · [PNG](8-de-la-imagen-al-comunicado.png) | `scripts/construir_diagrama_comunicado.py` |
| 9 | La validación frente a Copernicus EMS | [HTML](9-validacion.html) · [PNG](9-validacion.png) | `scripts/construir_diagrama_validacion.py` |

Si el análisis no trae una pieza (el perímetro del incendio o las carreteras afectadas), el 7 y el 8 la marcan «EN CURSO», con la ficha de `scripts/construir_diagrama_leyenda.py`. Con el análisis completo no sale.
