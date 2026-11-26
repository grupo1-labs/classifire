# Sondas del triaje del 15 oct

Los scripts con los que se midieron los tres pares oficiales el 15 oct, tras el triaje. Son sondas, no código de la aplicación. Leían y escribían en `/tmp/triaje-15-oct/`: para volver a usarlos, cambia esas rutas. Se ejecutan con las dependencias del backend: `cd backend && uv run python ../research/prototipos/triaje-15-oct/<carpeta>/<script>.py`.


| Carpeta | Qué mide | Para qué sirvió |
|---|---|---|
| `calidad-madrid-avila/` | Las capas de Ávila-Madrid sobre la imagen, frente a EMS del 26 jul; la ciudad como área quemada; el perímetro limpio (`perimetro.py`); la omisión bajo el humo (`bajo_humo.py`) | El perímetro del incendio, el ancla del incendio principal y la omisión bajo el humo |
| `calidad-niebla-huelva/` | Niebla frente a la Wildfires; la omisión en el borde y la histéresis (`04_nbr_probe.py`) | El perímetro del incendio y la omisión bajo el humo |
| `calidad-la-mierla-guadalajara/` | La Mierla frente a la Wildfires; el perímetro y la envolvente; la histéresis; la escala (`escala.py`) | El perímetro, la omisión y la escala supuesta de 20 m/px |
| `verificar-*/` | Los escépticos que intentaron refutar los hallazgos de severidad alta; se sostuvieron todos. `verificar-madrid-avila/ba3.py` rehace el perímetro limpio | El perímetro y el ancla |
| `ems-madrid/` | Ávila-Madrid situada por registro frente a EMS (AOI02_DEL_M2 + AOI03_DEL_M2) dentro de su dominio: IoU 0,71, precisión 0,90 y recall 0,77 (`metricas.py`) | Las cifras frente a EMS del README |
| `perfil-tiempo/` | El perfil del resultado básico de Ávila-Madrid y las opciones medidas; `franjas.py` mide por franjas de filas con las mismas cifras | La medida por franjas (ADR 0007) |
| `generalizacion/` | Niebla y La Mierla situadas en el mapa contra escenas de Earth Search a 60 m (`registrar.py`, `stac_buscar.py`); EMS y EFFIS de las dos zonas | Ampliar la biblioteca de referencia; R35 |
| `costuras/` | Las costuras de la True Color de Ávila-Madrid: bordes de tesela MGRS de la misma pasada S2A, que no tocan el incendio ni el registro | ninguno |
