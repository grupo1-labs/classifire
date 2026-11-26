# Despliegue: demo en local y URL pública estática con resultados precalculados

**Status:** accepted (2026-10-12)

Queremos que el jurado pueda abrir la herramienta en su propio dispositivo (un QR en la primera y en la última diapositiva) sin arriesgar la demo. Por eso hay dos modos:

- **Demo del ponente: en local y sin conexión.** La wifi del salón de actos no puede ser un punto de fallo.
- **URL pública: la web estática en Vercel con resultados precalculados.** Ahí no se calcula nada en el servidor, así que el uso que haga el jurado no puede saturarlo. Lo único que puede ir lento es el mapa en un dispositivo flojo, y eso se mitiga con 2D por defecto y 3D bajo demanda.

Para que esto salga casi gratis, la web carga un análisis igual tanto si viene de la API como de un archivo estático: **la respuesta de la API y el resultado precalculado tienen el mismo formato.**

**Considered Options**

- **El backend Python en funciones serverless de Vercel**: tiene un límite de tamaño de la petición (~4,5 MB, menos que un GeoTIFF multibanda) y de tamaño del paquete (rasterio/GDAL, OpenCV y scikit-image van justos), y arranques en frío de varios segundos que se comen el presupuesto de 10 s.
- **Solo demo local**: lo más seguro, pero el jurado no puede tocar nada.

**Consequences**

- El análisis en directo de imágenes nuevas en la URL pública es opcional y no entra en la primera versión. Si se hace, va en un host de contenedores con la misma imagen del backend, con límite de tamaño, caché y vuelta al modo precalculado si falla.
- Exportar los resultados precalculados a la web es un paso a mano, no del build: `make precompute` los escribe en `frontend/public/results/`, que va en git, y el push a `main` los publica. Son también el plan B de la demo, y la presentación compila dentro el del 24 jul.

**Nota (2026-10-14):** decía «un paso del build», pero el build nunca los regeneró, y durante un tiempo la URL pública, el plan B y la presentación enseñaron los de la primera versión. Se regeneran cuando cambia lo que enseñan, como al llegar el par oficial (15 oct). `make preflight` avisa si alguno se hizo con otro código.
