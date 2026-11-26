# R24: validación cruzada de las reglas de la noche

El entregable es [validacion-reglas.md](../../teledeteccion/validacion-reglas.md). Aquí están el código y los resultados.

| Archivo | Qué hace |
| --- | --- |
| `r16_reglas.py`, `r17_reglas.py`, `r18_regla.py`, `r19_regla.py`, `r20_regla.py` (+ `r20_rasgos.py`), `r22_reglas.py`, `r23_reglas.py` | Las reglas de la noche, copiadas sin cambios de los prototipos de cada sesión. Solo cambia el import de `r20_regla.py` (`rasgos` → `r20_rasgos`). |
| `r16_incendios.py`, `r22_sitios.py`, `r22_verdad.py` | Las baterías y la verdad de R16 y de R22, copiadas sin cambios. |
| `banco.py` | La cadena de F1 con los ganchos de R17, un adaptador por regla y las variantes: cada regla sola, la secuencia acumulada, el paquete sin cada una y las combinaciones extra. |
| `medir.py` | Las baterías `r16`, `trampas`, `sierra` y `exportaciones`: una línea JSON por caso en `data/external/r24-validacion/`. |
| `correr.sh` | Las tres baterías grandes en dos procesos. |
| `tablas.py` | `tablas.md`, `tablas-sin-tenerife.md` y `resumen.json`. |
| `diagnostico.py`, `diagnostico.json` | Qué es el quemado de EMS que pierde una regla: su dNBR, su WorldCover y sus bandas. |
| `tiempo.py` | Lo que tarda cada regla sobre la escena entera del 24 jul. |
| `test_banco.py` | La cadena copiada da lo mismo que F1, y los adaptadores no añaden ni quitan de más. |
