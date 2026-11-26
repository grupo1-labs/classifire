# R28: el fuego activo fuera de Sierra Oeste

El entregable está en [fuego-fuera-de-sierra-oeste.md](../../teledeteccion/fuego-fuera-de-sierra-oeste.md). Todo se ejecuta desde `backend/` con `uv run python`.

- **El arreglo, para F1:** `fuego.py`, con sus pruebas en `test_fuego.py`.
  - `semilla_255`: en lineal, el 255 siembra con ρ8A ≤ 0,20.
  - `con_humo`: los trozos que solo existen por esa semilla necesitan humo de F1 cerca.
- **La referencia:**
  - `firma.py`: la firma de cada llama de EMS en las bandas medidas y en los dos renders (`firma.csv`);
  - `separa.py`: el tope de B8A en las bandas (`resultados/separa.json`);
  - `contraste.py`: el contraste con el anillo de alrededor; no separa.
- **Las baterías:**
  - `medir_fuego.py`: el detector de F1 con variantes en R16, Sierra Oeste y las trampas de R22;
  - `radio.py`: el barrido del radio del humo;
  - `medir_cadena.py`: el área quemada con la cadena entera;
  - `medir_fuera.py`: Sierra Oeste fuera de muestra y Tres Cantos;
  - `lineal60.py`: genera y mide `png-lineal` a 60 m.

  Sus JSON grandes quedan en `data/external/r28-fuego/`. Los pequeños están en `resultados/`.
- **Para mirar:**
  - `trozos.py`: los trozos de fuego lejos de EMS de una variante, con su firma medida;
  - `tablas.py`: las tablas de `resultados/tablas.md`.
- `incendios.py` es copia del de R16, que define los incendios y dónde están sus datos.
