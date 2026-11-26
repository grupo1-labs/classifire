# Presentación

La presentación de la final (16 oct) es una web 3D, aparte de la herramienta (`frontend/`), hecha con three.js y React Three Fiber. Sigue este guion:

- primero el problema y después la solución, con nuestro análisis real;
- de la escena se pasa a la app sin corte.

Funciona sin conexión.

```text
make pitch-final                    # la final en un comando: la app y la presentación compilada, a pantalla completa
make pitch                          # http://localhost:5174 (la primera vez: make setup)
npm run build && npm run preview    # la versión compilada, sin abrir Chrome
npm run pdf                         # el PDF en .snaps/ (10–15 min): una página por diapositiva, por si falla la escena 3D
npm run pdf -- --gpu                # lo mismo con la gráfica, en ~2 min (en el portátil de la final, con DRI_PRIME=1)
```

**El PDF de la raíz del repo**: `presentacion.pdf` es el de `npm run pdf`, que en la demo lleva las capturas de la interfaz de `docs/capturas/demo-*.png`. Al cambiar una diapositiva o el guion se vuelven a sacar: `DRI_PRIME=1 npm run pdf -- --gpu && cp .snaps/presentacion.pdf ../presentacion.pdf`.

**Desde internet**, si no hay portátil: https://classifire.eu/pitch. La web pública lleva dentro la presentación compilada (`scripts/pitch_en_la_web.sh`, desde el `buildCommand` de `frontend/vercel.json`): su `index.html` va en `/pitch/` y sus archivos, en la raíz. Vercel hace lo que en local hace `vite.config.ts`: `/app/` es la web y `/__app-health` dice que está arrancada. La transición abre la web pública con Ávila-Madrid. Necesita red y una gráfica decente; sin ellas, el PDF.

**`make pitch-final`** (`scripts/presentar.sh`) lanza todo lo de la final:
- la app, si no responde ya en http://127.0.0.1:8000: compila la web y arranca `wildfire serve`, como `make demo`;
- la presentación compilada, en un Chrome aparte con la gráfica dedicada (`scripts/chrome-final.sh`);
- la ventana, a pantalla completa como con F11 en cuanto la presentación ha cargado (`scripts/pantalla-completa.mjs`, por el puerto de DevTools de ese Chrome, 9339, que solo escucha en local). En GNOME, ni `--start-fullscreen` ni la tecla F agrandan la ventana. Si no lo consigue, lo dice, y F11 la pone a mano.

Al cerrar ese Chrome se paran la presentación y la app que haya arrancado; una app que ya estuviera arrancada sigue.

Con `make pitch`, la transición a la app (diapositiva 6) necesita la app arrancada en otra terminal, con `make demo` (o `make serve` si ya está compilada), en http://127.0.0.1:8000. Otra dirección se da con `APP_URL=…` al arrancar la presentación. Sin la app, la presentación lo avisa y sigue sin la transición.

| Tecla | Qué hace |
|---|---|
| → ↓ AvPág, espacio, Intro | Siguiente (los mandos de presentación mandan AvPág/RePág). Con la app delante, solo AvPág |
| ← ↑ RePág, retroceso | Anterior. Con la app delante, solo RePág |
| Inicio, Fin | Primera, última. Inicio, en la portada, la vuelve a empezar |
| F | Pantalla completa de la página (en GNOME no agranda la ventana: `make pitch-final` ya la abre a pantalla completa) |
| S | Los FPS en una esquina, para medir en el portátil de la final |
| C | Modo libre: la cámara se mueve con el ratón |
| P | Copia el encuadre que se ve, listo para pegarlo en `src/slides.tsx` |

Las letras valen en mayúscula. Con una tecla pulsada no se repite (un toque de más del mando no salta diapositivas), y F5, que mandan algunos mandos, no recarga ni sale de pantalla completa.

La URL dice en qué diapositiva estás (`#problema`). Dos parámetros congelan la escena:

- `?f=60` congela el tramo de la diapositiva en el fotograma 60;
- `?t=30` congela el reloj de ambiente en el segundo 30.

## Cómo está hecha

- **Cada diapositiva es una parada** (`src/slides.tsx`). Reproduce un tramo de fotogramas a 24 fps, que es un movimiento de cámara como la bajada al humo, y se queda ahí mientras se habla. Además:
  - lleva la cámara a su encuadre (`framing`, fijo o en función del fotograma y del reloj) en `blend` segundos. Hace un "vuela a" como el de Google Earth: rodea la Tierra, la altura cambia en progresión geométrica y el giro se reparte por todo el viaje (`CameraRig` y `scene/flight.ts`). Lo de arriba del encuadre lo decide `upFor`, salvo que el encuadre traiga su `up`, como el del cierre;
  - pone encima su capa HTML (`overlay`, con Tailwind). El texto escala con el ancho de la pantalla, como en unas diapositivas;
  - puede oscurecer la escena bajo esa capa (`dim`, de 0 a 1), para las diapositivas de texto;
  - enciende lo suyo en la escena (`scene`): valores de 0 a 1 con claves sobre su tramo, como `analysis`. Lo que no nombra vale 0. Al cambiar de diapositiva, cada valor se funde en los segundos de `blend`, como la cámara, salvo los que la diapositiva corta (`cut`), que saltan ya al suyo. La escena los lee en cada fotograma con `useSceneValue` (`src/deck/sceneValue.ts`). `pass` va en segundos de la pasada de Sentinel-2, con claves lineales (`[fotograma, valor, 'linear']`): un segundo de órbita por segundo de diapositiva (ver «Sentinel-2 y la clave»). En el cierre va con una clave `out`, que sale rápida y frena hasta pararse en la siguiente (ver «¿Por qué fiarse? y cierre»).
- **La escena está siempre montada** (`src/scene/World.tsx`). Las diapositivas solo cambian la cámara y los relojes.
- **Hay dos relojes.** Nada se anima con el reloj de three.js: así `?f=` y `?t=` lo congelan todo y las capturas salen siempre iguales.
  - `playhead()` es el fotograma del tramo: para los movimientos de cámara y las claves con `animate()`.
  - `time()` son los segundos desde que arrancó la presentación, sin cortes: para lo que se mueve mientras se habla, como el humo.
  - Los dos, y los fundidos de los valores de escena, cuentan con `frameNow()` (`deck/timeline.ts`): el instante del fotograma que se pinta, el mismo para todo lo que se lee en él. Con `performance.now()`, la cámara y el satélite se leían con unos ms de diferencia y, en el cierre, el satélite temblaba: va a 75 unidades/s con la cámara a unos 20 m, así que cada ms lo movía unos 5 px.
- **Para encuadrar a mano**: C, mueve la cámara, P, y pega el resultado en la diapositiva.

## La escena

- **Los ejes y la escala son los de `construir.py` de la 3D-02**:
  - +X este, +Y norte y +Z arriba (`Object3D.DEFAULT_UP` en `main.tsx`), con el origen en el centro de la escena del incendio;
  - la Tierra y la escena van a 1:100, y el satélite, a escala real.

  Están en `src/scene/coords.ts`.
- **El terreno es la escena del 26 jul**, a 20 m/px: la descarga de Sentinel-2 de la misma pasada que el par oficial de Ávila-Madrid (S2A, 11:20 UTC), que la app abre en la transición. Su imagen oficial abarca más (hasta Madrid), y la escena es un trozo de ella. Es un render lineal y se usa sin decodificar como sRGB.
- **El suelo va siempre sin humo, con la sombra del humo 3D.** La imagen trae el humo real dibujado y, en 3D, se quedaría pegado al terreno como manchas grises. `sin_humo.py` lo sustituye por el suelo que hay debajo, reconstruido desde el SWIR (que atraviesa el humo), y quita también sus sombras. Como el suelo es siempre el mismo, la sombra no cambia entre diapositivas, salvo en lo que ya ha visto la línea de barrido (la clave), que sale en SWIR y sin sombra. Desde la clave no hay humo ni sombra en ninguna parte. La imagen real (`map` de `groundMaterial`) solo vuelve en la transición a la app.
- **El relieve es real**: el Copernicus DEM a 200 m, exagerado ×2,5 para que se lea a 90 km con el Sol de mediodía. Lo llevan la escena y su entorno, y en los bordes se funde con el globo, que es liso.
- **El mapa Sentinel-2 lleva un toque de saturación** (`GROUND_SATURATION`, 1,12); con más se ve irreal. Lo que lo blanqueaba en el incendio era la bruma, que ahora es ligera (2–8 % al mirar al suelo, `Haze`). En la transición a la app hay que devolver la saturación a 1, para que el color coincida con el de la app.
- **Alrededor de la escena hay Sentinel-2 de la misma pasada** (`Surroundings`): 310 × 250 km a 80 m/px, con el mismo render. Lo que queda fuera de la franja de la pasada se rellena con la del 26 jul. Así, de la escena no se salta a los 1,85 km/px de la NASA. Al oeste de la escena, donde el problema se sale de ella, va un trozo a 20 m (`WestPatch`, `parche.py`).
- **El humo es un penacho que sale de los frentes activos** (`Smoke`):
  - **de dónde sale**: del fuego activo del SWIR, el que tiene humo al lado en la imagen (`activeFire`; las cicatrices viejas también salen rojas en el SWIR, pero no echan humo). A lo largo de todo el frente sale una cortina continua, aunque el frente esté a trozos (`plumeSources`);
  - **por dónde va** (`plumeField`): un barrido a favor del viento lleva el humo viento abajo, se abre como un cono de 20° y apunta en cada punto a qué distancia está de su fuego y cuánto arde ese fuego. Se suaviza de lado: si no, los trozos del frente harían un peine de láminas al subir;
  - **su forma** (`plumeAt`, en plume.ts, el mismo GLSL para el humo y para su sombra): una campana en altura alrededor de una línea que sube con la distancia, de la cortina sobre el frente (600 m) a 2,4–5,2 km, más alto cuanto más arde el fuego. Engorda y se diluye al alejarse. Va exagerada ×2,5 como el relieve (`SMOKE_EXAGGERATION`). La densidad sigue al humo de la imagen: cerca del fuego, un poco; en la cola lejana, del todo;
  - **el detalle** (smokeMaterial.ts): ruido celular 3D (`worleyTexture`) que rompe los bordes en bultos de convección de unos 4 km cerca del fuego, y bultos también por dentro. Lejos se queda en un velo con estrías. Pegada al suelo sobre el frente, la cortina no se rompe: es el muro de humo que sale de la línea de llamas. Todo avanza con el viento, sube y hierve, acelerado como un timelapse y a la misma velocidad en todas partes (`SMOKE_MOTION`): si cambiara de un sitio a otro, el ruido se estiraría en rayas con el tiempo;
  - **la luz**: cada muestra mira cuánto humo tiene hacia el Sol, con el detalle en los tres primeros pasos, así que cada bulto tiene su cara iluminada y su sombra. El humo absorbe (hollín): lo que no ve el Sol queda gris pardo y oscuro. Es crema donde sale, pardo después y algo azulado donde es fino;
  - **licencia visual**: en la franja que sale del fuego occidental hacia el NE (`WEST_VEIL`), el humo es cuatro veces más denso (`WEST_VEIL_LICENCE`), para que en el problema tape el frente y su cicatriz. En la imagen real el frente asoma;
  - **la sombra en el suelo**: el shader del suelo mira, desde cada punto, cuánto humo hay hacia el Sol con la misma forma (`plumeDepthToSun`).
- **Las llamas** (flames.ts): trazos finos que brillan sobre los frentes activos. Son el eje de lo que arde en la máscara de fuego del SWIR (un esqueleto de un píxel), sin los trazos muy cortos, como emisión muy intensa con bloom: el tono AgX deja pastel cualquier naranja, así que una zona entera saldría como una mancha salmón. Se ven en las vistas oblicuas y se apagan al mirar en vertical (`flameVisibility`): desde el satélite, en True Color, de día no se ven, y para eso está la SWIR.
- **La portada** (`coverFraming`) va y viene ±3° alrededor de la Tierra en 3 min, y las nubes, ±2° en 4 min (`cloudDrift`): por mucho que se espere, la Península sigue a la derecha del título. Una prueba (`framings.test.ts`) lo comprueba durante los 10 min del tramo.
- **En la portada, Sentinel-2 da vueltas a la Tierra** (`CoverOrbit`, con la lógica en `coverOrbit.ts`): presenta el satélite que hizo las imágenes. Lleva la línea de su órbita y, detrás, una estela que se apaga.
  - **La órbita** es la de `orbit.ts` girada 20° al este alrededor del eje de los polos (`COVER_ORBIT_SHIFT`). Así cruza el globo por delante, a la derecha de la Península, sobre Italia. Con 0, que es la pasada del 26 jul, la cámara de la portada la ve de canto: sale una línea casi recta sobre la Península, y el satélite roza el subtítulo. Girada al oeste (−25°, la vuelta siguiente), parece más una órbita, porque rodea el globo por abajo, pero el satélite pasa entre el título y el subtítulo.
  - **Licencias visuales**: el satélite va ×1400 (`COVER_SATELLITE_SCALE`), y mide unos 100 px con el ala a 1920 de ancho. Da una vuelta en 44,8 s (`COVER_LAP`); la de verdad dura 100 min. Y no va a velocidad constante: por detrás de la Tierra va 70 veces más deprisa que cruzando el globo (`SEEN`, `FAST`), así que a 16:9 tarda unos 3 s en volver a asomar por arriba desde que sale por abajo. Cambia de velocidad fuera de la vista. A 4:3 también se le ve por encima y por debajo del globo, y allí pasa como una ráfaga. A 16:9, al meterse detrás de la Tierra, medio satélite asoma por el borde de abajo durante un fotograma.
  - **Va con el fotograma de la portada**, así que las capturas salen siempre iguales. Al empezar está detrás de la Tierra; asoma por el norte del globo en el primer segundo, pasa por la latitud del incendio a los 17,1 s (`COVER_CROSSING`) y sale por abajo a los 42,3 s. Vuelve a asomar a los 45,3 s.
  - **La vuelta dura 44,8 s** para que del cruce al final del tramo (10 min) haya vueltas justas: la portada que se queda quieta en su último fotograma, `npm run snap -- portada` y el PDF lo enseñan cruzando el globo. El PDF captura la portada en ese fotograma, y no a los 30 s como las otras diapositivas largas: a los 30 s va por detrás de la Tierra.
  - **Antes de empezar la charla, Inicio en la portada**: el satélite vuelve a su punto de partida, detrás de la Tierra, y asoma por el norte en el primer segundo. Si estaba cruzando, desaparece de golpe.
  - **La línea** es un anillo fino (unos 2 px a 1920), del color del haz y muy transparente, con un filo oscuro debajo, como el perímetro de EMS, para que se lea sobre el desierto y las nubes. La Tierra la tapa por detrás. Detrás del satélite va la estela, más visible, que brilla con el bloom y se apaga en un cuarto de vuelta: dice hacia dónde va, y sigue a la vista un rato después de que salga.
  - **Solo en la portada**: lo enciende el valor de escena `orbit`. Al salir, el satélite se queda quieto y, con la línea, se va en el primer segundo de la bajada al incendio (`coverVisibility`): la cámara baja hacia él más deprisa de lo que se encoge, y si se fuera durante todo el vuelo se le vería crecer al triple. Al volver a la portada, aparecen en el último segundo. Es una copia del GLB con sus propios materiales y su luz, así que el satélite de verdad (`Sentinel2`) no cambia.
  - Unas pruebas comprueban que no tapa el título ni el QR en toda la portada, a 16:9 y a 4:3, con sus cajas medidas en Chrome, y que a 16:9 está fuera de la pantalla unos 3 s por vuelta (`coverOrbit.test.ts`), y que al salir no crece en pantalla (`slides.test.ts`).
  - **Por qué esta órbita**: es polar y baja de norte a sur por la cara de día, como la de verdad. Desde la portada, una órbita polar se ve casi de canto: a 16:9, donde el globo ocupa todo el alto, sus giros quedan fuera de la pantalla y se ve como una línea que cruza el globo de arriba abajo; a 4:3 se ve la elipse entera. Las que se ven más abiertas, girándola alrededor de los polos, pasan por el título, el subtítulo o el QR.
  - **Para capturarla**: `npm run snap -- portada@0 portada@120 portada@410 portada@1000 portada`. Al salir de la portada y al volver, solo en una ventana de verdad (con `@fotograma` no hay fundido).
- **La Tierra** es la Blue Marble de la NASA (julio), con la Península a más resolución, nubes a 8K que se desplazan (con la Península despejada, como el 26 jul) y el brillo de la atmósfera. La bruma depende de la altura de la cámara (`Haze`), y se pone antes de que Preload compile los materiales.
- **El cielo** está como estaba en la pasada (26 jul, 11:20 UTC):
  - las ~118 000 estrellas del catálogo Hipparcos son puntos, nítidos a cualquier resolución y con su color (`Stars`);
  - el mapa de la NASA, desenfocado, solo pone el brillo difuso de la Vía Láctea (`SkyMap`);
  - solo se ven desde el espacio.
- **El incendio es una vista 3D** con los dos fuegos del 26 jul y la base de sus columnas de humo, que van hacia el SSE. La cámara está a 92 km y 40° sobre el horizonte, al sur y mirando al norte, como la vista vertical del problema, que llega sin girar; los penachos vienen hacia ella. Rodea despacio el punto entre los dos fuegos. **El problema es la vista vertical del satélite** sobre el fuego occidental y su humo, a unos 56 km de su suelo. En toda la órbita, ninguna esquina del encuadre se sale del mosaico Sentinel-2, y una prueba (`framings.test.ts`) lo comprueba.
- **Hecho**: las 8 diapositivas de la propuesta A: portada, incendio, problema, Sentinel-2, la clave, la transición a la app, «¿Por qué fiarse?» y cierre. De la 4 en adelante, más abajo.
- **Si la escena 3D falla** (sin WebGL, una textura que no carga), un ErrorBoundary deja el texto de cada diapositiva y el teclado, y una línea abajo lo dice.

**De dónde sale cada dato**:

| Archivo | Qué es | Cómo se rehace |
|---|---|---|
| `public/textures/tierra.jpg`, `iberia.jpg` | Blue Marble Next Generation (julio de 2004) | procesada con `scripts/sin_humo.py` |
| `public/textures/nubes-8k.jpg` | Blue Marble Clouds a 8192 px, recortadas a lo que se ve desde la portada | `pitch/scripts/nubes.py` |
| `public/textures/entorno-26jul.jpg`, `entorno-26jul-swir.jpg`, `entorno-26jul-datos.png`, `entorno-26jul-pasada.png` | El entorno Sentinel-2 en True Color y en SWIR, dónde hay dato y qué es de la pasada de la escena (S2A, 26 jul; el resto, de S2B del mismo día) | `uv run pitch/scripts/entorno.py pitch/public/textures` |
| `public/textures/escena-20m.jpg` | El True Color de la escena a 20 m/px. Solo se ve en la transición a la app | JPG (calidad 90) de `data/external/sentinel2/sierra-oeste-2026/2026-07-26_S2A/true_color.png` |
| `public/textures/escena-swir-20m.jpg` | El SWIR de la escena a 20 m/px: lo que ya ha visto la línea de barrido | JPG (calidad 90) de `data/external/sentinel2/sierra-oeste-2026/2026-07-26_S2A/swir.png` |
| `public/textures/escena-swir-2048.jpg` | El mismo SWIR a 2048 px, de donde el humo saca los frentes activos (`smokeField.ts`) | Como las imágenes de la galería (`backend/src/wildfire/cli.py`): lado mayor de 2048 px, LANCZOS y JPEG de calidad 85 |
| `public/textures/escena-sin-humo.jpg`, `entorno-26jul-sin-humo.jpg` | La escena (a 20 m) y el entorno sin humo ni sus sombras: el suelo de la presentación | `uv run pitch/scripts/sin_humo.py <true color> <swir> <salida>` (los comandos, en el script) |
| `public/textures/oeste-sin-humo.jpg` | 21 × 51 km a 20 m al oeste de la escena, sin humo | `uv run pitch/scripts/parche.py 315900 4444920 337100 4496200 pitch/public/textures/oeste-sin-humo.jpg` |
| `public/textures/humo-26jul-alfa.jpg` | La opacidad del humo de la imagen en toda la caja del humo, a 40 m: dónde es denso y hasta dónde llega la cola | `uv run pitch/scripts/humo.py` (lee la escena de `data/external/sentinel2/` y el SWIR del entorno de `public/textures/`) |
| `public/textures/cielo-4k.jpg` | Deep Star Maps 2020 de la NASA | `pitch/scripts/cielo.py` (Blender) |
| `public/stars.bin` | Catálogo Hipparcos (ESA, 1997), 6 bytes por estrella | `pitch/scripts/estrellas.py` |
| `public/textures/relieve.bin` | Copernicus DEM GLO-30: alturas en metros a 200 m (uint16) en la cuadrícula del entorno | `uv run pitch/scripts/relieve.py pitch/public/textures/relieve.bin` |
| `public/models/sentinel2.glb` | Sentinel-2C a escala real: geometría, materiales y texturas (modelo propio, hecho con el plano de Airbus y las fotos y renders de ESA) | `blender -b --factory-startup --python pitch/scripts/sentinel2.py -- pitch/public/models/sentinel2.glb` |

Créditos: NASA Earth Observatory (Blue Marble Next Generation); NASA/Goddard Space Flight Center Scientific Visualization Studio (Deep Star Maps 2020, con Gaia DR2 de ESA/Gaia/DPAC e Hipparcos-Tycho de ESA); catálogo Hipparcos (ESA, 1997, vía CDS); Copernicus Sentinel-2 (24 y 26 jul 2026); Copernicus DEM (© DLR e.V. 2010-2014 y © Airbus Defence and Space GmbH 2014-2018, provisto bajo COPERNICUS por la Unión Europea y la ESA).

## Sentinel-2 y la clave

Las diapositivas 4 y 5 del guion.

- **Sentinel-2** (`sentinel`): la Península desde arriba, con el norte arriba, como un mapa, y Sentinel-2 encima (el rótulo dice 2A, el satélite de las imágenes del reto; el modelo es el de 2C, que es igual). La cámara va con él (`sentinelFraming`), 19 m por delante y 40 m por encima, y mira abajo. Debajo, a 786 km, su línea de barrido baja por el mapa hacia el sur y, entre los dos, se ve la franja que mira el MSI. Es la pasada del 26 jul, desde 400 km al norte de la escena (sobre el Cantábrico) hasta 130 km (Segovia): 40 s a velocidad real. A la izquierda van las dos imágenes del reto, en plano.
- **La clave** (`clave`): el encuadre del problema, para ver el antes y el después en el mismo sitio. La línea no llega antes que la cámara: cuando esta se para, a los 4 s, la línea está justo fuera del encuadre, al norte, y entra en menos de 1 s. Lo cruza en 7–9 s, a velocidad real, y lo que deja atrás pasa al SWIR, sin humo ni su sombra. A los 14 s ya ha salido por el sur, también a 4:3. Lo comprueba una prueba (`slides.test.ts`).
- **El satélite** es una réplica de Sentinel-2 a escala 1:1, con el aspecto de la maqueta de ESA y de su render oficial. Lo construye `scripts/sentinel2.py` en Blender, sin conexión, y lo guarda en `public/models/sentinel2.glb` (0,6 MB, unos 7.900 triángulos), con su geometría, sus materiales y sus texturas. `Sentinel2.tsx` lo carga.
  - **La disposición es la del satélite real**, la del plano de Airbus (eoPortal, «Sentinel-2 spacecraft architecture»):
    - el MSI va delante y mira al nadir por una rendija; el aro del lanzador va detrás;
    - el ala sale por la izquierda del vuelo, que es el lado del Sol en su órbita de las 10:30;
    - los radiadores de espejos (OSR) miran al espacio profundo, a la derecha;
    - arriba van el terminal láser (LCT), las antenas GPS y la de banda S, y los tres rastreadores de estrellas, en el borde del MSI.
  - **Las medidas**: las publicadas (3,4 × 1,8 × 2,35 m y un ala de 2,2 × 4,1 m, del folleto de ESA) y, donde no hay cifra, proporciones medidas en fotos de ESA y Airbus. La cabecera del script dice cuáles.
  - **El ala gira sobre su eje (el SADM) para mirar al Sol**, como en órbita: `wingAngle` (`wing.ts`) pasa el Sol a los ejes del satélite y `Sentinel2` gira con ese ángulo el nodo `ala` del GLB en cada fotograma. En el cierre apenas gira, unos 3°: su pasada solo avanza 53 s.
  - **La franja del MSI sale del nodo `msi_ojo` del GLB**, el centro de la rendija.
  - **Los materiales vienen de Blender**: la lámina de oro arrugada (un mapa de normales de facetas y pliegues, satinada para que de lejos no sea un espejo), los OSR, las celdas azules con su rejilla y la línea central de cada panel. `satelliteLooks.ts` les pone la luz que rodea al satélite, hecha a mano, con la Tierra iluminada abajo y el espacio negro arriba, que gira con él.
  - **Se carga con el `GLTFLoader` de three, sin Draco**: `useGLTF` de drei pediría su decodificador a internet.
  - **Para cambiarlo**: `blender -b --factory-startup --python pitch/scripts/sentinel2.py -- pitch/public/models/sentinel2.glb --previas .snaps/sentinel2`. Con `--previas`, el script pinta en Cycles el satélite como la maqueta, como el render de ESA y como lo ven las diapositivas de Sentinel-2 y del cierre.
- **La pasada** la mueven cuatro valores de escena:
  - `pass`: el segundo de la órbita (0 = sobre la escena), con claves lineales; pone el satélite y su línea;
  - `swath`: la franja y la línea vistas desde el espacio;
  - `swir`: cuánto se ve lo que el satélite ya ha visto;
  - `smokeCleared`: el humo 3D y su sombra se han ido. En la clave llega a 1 al final, cuando la línea ya los ha quitado, y **todas las diapositivas de después lo llevan a 1** (`smokeCleared: [[0, 1]]`): si no, el humo vuelve en el fundido. Lo exige una prueba (`slides.test.ts`). Va aparte de `swir` para elegir por separado el suelo de cada diapositiva: «¿Por qué fiarse?» y el cierre van en True Color y sin humo.

  El suelo y el humo comparten los uniforms del barrido (`sweep.ts`), que mueve `Sweep` una vez por fotograma. Para que una diapositiva salga toda ya vista, como la transición: `scene: { pass: [[0, PASSED]], swir: [[0, 1]], smokeCleared: [[0, 1]] }`.
- **Lo ya visto** es lo que la línea ha dejado atrás dentro de la franja de 290 km. La línea es un plano vertical, el de la franja que mira el MSI, así que corta el humo de arriba abajo. Detrás:
  - el suelo pasa al SWIR, el mismo de la app (la escena a 20 m y el entorno a 80 m), sin la sombra del humo ni las llamas;
  - el humo desaparece y, cuando la línea ha pasado toda su caja, deja de pintarse; desde ahí no vuelve (`smokeCleared`);
  - el trozo de 20 m del oeste no tiene SWIR: se desvanece y deja ver el del entorno, que queda bajo el texto.
- **Fiel a la física**: Sentinel-2 va a 786 km, en su traza descendente (rumbo 193°). El MSI es de barrido lineal (*push-broom*): ve una línea de 290 km perpendicular a la traza, bajo el satélite, que avanza a 6,7 km/s sobre el suelo. En el mapa va inclinada porque la traza no va justo de norte a sur.
- **Licencias visuales**:
  - el MSI es pasivo, no emite nada: la franja y la línea brillan para decir qué mira, con el color del haz de la 3D-02;
  - en el globo, la línea mide 2 km de ancho y va 8 km por encima del suelo, sobre el relieve exagerado; en el terreno de cerca la pinta el suelo;
  - el humo no desaparece de verdad: el SWIR lo atraviesa, así que lo ya visto se enseña como lo ve el satélite;
  - el SWIR lleva más saturación que el True Color (`SWIR_SATURATION`, 1,6), porque el tono de la escena (AgX) lo deja pastel;
  - la órbita es un círculo que no tiene en cuenta que la Tierra gira debajo, y la traza pasa justo sobre el centro de la escena;
  - en el fundido de una diapositiva a otra (4 s), `pass` va del segundo de la anterior al de la siguiente, como los demás valores de escena: la pasada se acelera (de Sentinel-2 a la clave, unas 7 veces) o, al retroceder, vuelve atrás (al volver a Sentinel-2, solo la línea del suelo: ver «El corte de la pasada»). Dentro de los tramos de Sentinel-2 y de la clave va a velocidad real; el del cierre sale cinco veces más rápido y frena hasta pararse.
- **El corte de la pasada.** Sentinel-2 y el cierre, cuya cámara sigue al satélite, no funden `pass`: lo cortan (`cut: ['pass']`). El satélite y su franja aparecen ya donde empieza su tramo y solo van hacia delante, y la cámara vuela hacia donde está el satélite de verdad. Sin el corte, del problema (`pass` 0, sobre la escena) a Sentinel-2 (−60 s), el satélite y su franja irían hacia atrás, al norte, mientras aparecen. El salto no se ve: al empezar el fundido, la franja aún no se ve y el satélite está a 786 km, fuera de cuadro. La clave no lo corta: allí el fundido acelera la pasada hacia delante a propósito. Lo ya visto del suelo no se corta nunca (`Sweep` lee `pass` con `cut: false`): si saltara, al volver de la clave a Sentinel-2 el suelo pasaría de SWIR a True Color en un fotograma; así, la línea rebobina. Al avanzar no se nota, porque en el problema, Sentinel-2, «¿Por qué fiarse?» y el cierre `swir` vale 0.
- **Las dos imágenes del reto** son las del par oficial principal, Ávila-Madrid (`src/challenge.ts`, de la galería de la app), con su pie. La escena 3D también es del 26 jul.
- **Para capturarlas**: `npm run snap -- sentinel@0 clave@0 clave@204 clave@348`. En la clave, el fotograma 204 deja la línea en el centro del encuadre, el 336 acaba el cruce y el 348 es el final, tras medio segundo de carrera fuera del encuadre (`CROSSING_RUSH`).

## Nuestras capas en la transición

Antes eran una diapositiva propia, el análisis, con su leyenda. Ahora no hay parada: la transición va justo tras la clave y las capas entran durante su vuelo.

- **El encuadre del análisis** (`ANALYSIS`): la escena entera en vertical, con el norte arriba, como el visor de la app. El ancho que se ve no cambia con la proporción de la pantalla, así que a 4:3 cabe igual. Es donde se queda la transición sin la app arrancada (y en las capturas). El suelo sigue en SWIR y sin humo (`pass` en `PASSED`).
- **El perímetro del incendio se dibuja solo**, mientras la cámara baja a la app: una línea que avanza por el borde, con la punta más clara, en 2,2 s. Empieza en el punto más al sur y va en sentido horario; las islas sin quemar y los trozos aparte se trazan cuando la punta pasa cerca. Después, en algo menos de 1 s, se encienden el área quemada, el fuego activo, el humo y su dirección, y a los 3,7 s está todo: lo último que se ve antes de que se funda la app es lo que pinta ella. Lo mueve el mismo valor de escena `analysis`, que la transición sube durante su `blend`; `partProgress` (en `scene/analysisLayers.ts`) dice cuándo entra cada parte. El trazo no repinta nada: `scene/trace.ts` pinta una vez, en una segunda textura, cuándo pasa la punta por cada píxel, y el shader de la línea enseña lo que va por detrás. El frente activo no sale: nuestro análisis no lo trae.
- **Entra lo que traiga el análisis.** Todo sale de `public/analisis-26jul.json`, el análisis del par oficial en la cuadrícula de la escena (`scene/analysisFile.ts`): las capas que aplican, sus medidas, el perímetro del incendio y `smoke_direction`. Si el análisis no trae una capa, no entra y las demás entran antes; si la trae, aparece sola, sin tocar la presentación. 
- **Como en la app** desde el Visor nuevo, con sus capas tal como salen al abrirla (`drawLayer`, en `scene/analysisLayers.ts`, las constantes, en `scene/mapStyle.ts`). El color dice qué es (los de `frontend/src/viewer/styles.ts`), y los rellenos llevan la opacidad con que abre la app (`FILL_OPACITY`, 0,8), que no apaga las líneas:
  - **el área quemada**, de abajo arriba: las zonas que se salvaron (dentro del perímetro del incendio y sin quemar) en verde; el relleno, un tono por nivel y sin trama, en el que lo probable tapa lo posible; los trozos sueltos (el nivel bajo), con una línea punteada; y la línea del perímetro del incendio, de 2,5 px y con un halo negro (`burnedAreaLines`, en `scene/perimeter.ts`);
  - **la zona potencialmente oculta**, solo su trama, suave y sin línea (`HATCH.smoke`), como el humo del mapa;
  - **el fuego activo**, de un solo trazo: sus niveles juntos, con un halo, el relleno y la línea.
  - **La dirección del humo** es una flecha blanca con borde oscuro por pluma, desde el centro de su frente. Mide 8 km, unos 130 px de pantalla, para que se lea en este encuadre.
  - Unas pruebas comprueban que los colores, las opacidades, las tramas, las líneas y la flecha no se separan de los de la app: comparan con sus módulos (`mapStyle.test.ts`, `analysisLayers.test.ts` y `perimeter.test.ts`, que arma las capas del área quemada del Visor con `burnedAreaLayers` de `frontend/src/viewer/border.ts` y compara sus anillos, grosores y colores).
- **Se pintan encima de la escena ya terminada** (`MapLayers`, con el `Hud` de drei, después del bloom y del tono AgX), con la opacidad del visor (150/255): se mezclan con lo de debajo como en el visor, en sRGB, y salen con sus colores. Ahí va también la comparación con EMS (`Comparison`), que ya no enciende ninguna diapositiva.
- **Cada paso es un lienzo** de media escena (1932 × 1282) sobre el relieve, que va por encima de todo, como la comparación. Los grosores, las tramas y la flecha van en píxeles de pantalla del encuadre del análisis: 3 píxeles de la escena por píxel a 1920 de ancho y, a otro ancho, en proporción (`drawScale`). En la transición, el visor de la app enseña la imagen a una escala parecida: un 4 % más pequeña a 1920 de ancho y un 15 % a 1366.
- **Las capas son las del par oficial**, el mismo análisis que abre la app: `scripts/analisis.py` lleva el precalculado de Ávila-Madrid (sus contornos en lon/lat y su dirección del humo) a la cuadrícula de la escena, en `public/analisis-26jul.json` (4,7 MB), con sus cifras de toda la imagen. Trae el fuego activo, el área quemada, la zona potencialmente oculta y la dirección del humo. Al volver a precalcular el par oficial (`make precompute`), se vuelve a pasar el script.
- **Para capturarla**: `npm run snap -- transicion` (sin la app, se queda en el análisis, con las cuatro capas).

## La transición a la app y la vuelta

La diapositiva 6 del guion y la vuelta, que es la entrada en «¿Por qué fiarse?». De la escena se pasa a la app real sin corte, y de vuelta.

- **La app va detrás desde el principio** (`src/app/AppFrame.tsx`): un iframe invisible con la app de `make demo`, en Grafito, y el par oficial principal abierto por enlace (`/app/?resultado=avila-madrid-2026-07-26`, `OFFICIAL_PAIR_SLUG` en `app/appLink.ts`). `appLink.test.ts` comprueba que está en la galería como oficial, que tiene mapa y que la cámara de la vista 3D mira dentro de su imagen: si la galería lo quita, la prueba falla (el 15 oct, la transición 3D se quedó sin app porque la galería quitó el 24 jul en el mapa). La app va fija en Grafito, sin selector de paleta ni tema recordado: sobre la escena sale siempre el de mando. La presentación conserva su paleta. Tiene el mismo origen que la presentación: Vite (`vite.config.ts`, en `make pitch` y en `npm run preview`) pasa a la app `/app/`, `/assets/`, `/api/` y `/results/`. Por eso las piezas compiladas de la presentación van en `/deck/`. `/__app-health` dice si la app está arrancada sin dejar errores en la consola. Cada segundo se mide dónde pinta la app (`appLink`): en 3D, su mapa (el lienzo de MapLibre); en 2D, su visor (`.viewer`, en `frontend/src/viewer/Viewer.tsx`).
- **Transición en 2D** (`transicion`, con `?transicion=2d`; la de la final es la 3D, abajo): desde el análisis, en 4 s, la cámara va en vertical justo encima del visor (`appFraming`), y el valor de escena `app` deja la escena como la enseña la app. El par oficial tiene georreferencia y la app lo abre en su pestaña Mapa: sin visor delante, la app se funde sin más sobre el análisis. Con el visor delante:
  - el relieve y la curvatura se aplanan (un morph target de cada trozo de suelo y de nuestras capas, `withFlatShape` y `flatten`);
  - el suelo vuelve a la imagen real, con su humo dibujado, sin sombra ni llamas, con la saturación a 1 y la cortina del visor: True Color a la izquierda del centro y SWIR a la derecha;
  - sin luz, sin bruma y sin el tono AgX (World.tsx): en pantalla salen los mismos colores que en el visor;
  - nuestras capas no cambian, porque ya van como en el visor, salvo la flecha de la dirección del humo: la del análisis deja paso a la del visor, de 64 px de pantalla y donde la pinta la app (`viewerPlumeArrows`).

  Cuando la cámara ha llegado, la app se funde encima en 1 s y queda delante. Desde ahí **la escena 3D no se pinta** (`PauseBehind`, en App.tsx: un último fotograma y `frameloop="demand"`), para no quitarle CPU ni GPU al análisis. La geometría cuadra al píxel: una prueba (`appView.test.ts`) lo comprueba con el `fitView` del visor y las cajas del visor medidas en la app con el estilo de mando.
- **Dentro de la app** el ratón y el teclado son suyos, salvo AvPág y RePág (y F5, que no hace nada): el mando sigue pasando diapositivas.
- **Vuelta**: AvPág desde la app lleva a «¿Por qué fiarse?» (`fiarse`): la app se funde en 1 s, la escena vuelve a pintarse, recupera el relieve y la cámara vuela a la Península. Antes era una parada propia (`vuelta`).
  - **Sale desde la cámara que tenga la app**, en la vista 3D: durante la demo el ponente la mueve (la M-957, la línea de tiempo), y no hace falta volver a ⌂. Con la app delante, la tecla que pasa de diapositiva (AvPág o RePág, dentro de la app o en la presentación) lee antes la cámara de su mapa (`readMapCamera`, en `app/appCamera.ts`) y pone la de la escena en esa pose, sin pintar (`FollowApp`, con `mapFraming`): el vuelo de `CameraRig` sale de ahí, bajo la app que se funde. La app no publica su cámara, así que se lee del componente que guarda el mapa (ver «Trampas»). Si no se encuentra, la vuelta sale de la cámara de la transición, como antes.
  - Con RePág desde «¿Por qué fiarse?» se vuelve a la transición y a la app, que recupera la cámara de la transición.
- **Sin la app arrancada** (o sin el análisis abierto), la transición se queda en el análisis y una línea abajo dice que la demo va en su pestaña (Ctrl+Tab). Se mira cada 3 s: si se arranca después, la transición vuelve a funcionar. Con `?f=` (capturas y PDF) la app no se carga, y la transición sale como el análisis.
- **Para capturarla**: `npm run snap -- transicion fiarse` (sin la app delante). Con la app, solo en una ventana de verdad.
- **Para medir el encaje y el color con la app delante**: `make demo` en otra terminal y `node scripts/encaje.mjs [--gpu] [--size 1920x1080] [--size 1366x768 …]` (la 3D; la 2D, con `--2d`, solo si la app tiene el visor delante). En Chrome sin cabeza y por software, captura la app y la escena que queda debajo, y `scripts/encaje.py` (por `uv run`) da el desfase de cada mitad del visor en píxeles y la diferencia de color (ΔE76) en lo quemado y en el suelo. Las capturas y su informe quedan en `.snaps/encaje/`.
- **Acabar en la vista 3D de la app**: la transición acaba en la pestaña Mapa de la app, inclinada sobre el relieve, en vez de en su visor. Es la de la final y la de por defecto: `make pitch` y `make pitch-final` la abren sin parámetros.
  - **Cómo se quita**: `http://localhost:5174/?transicion=2d`, la del 05. Se lee al cargar: para cambiar, se recarga.
  - **Quién decide qué**: `appLink.ts` lee la URL. En la escena, solo `scene/appFit.ts` mira si es 2D o 3D: dice, una vez, cómo encaja con la app (la forma del suelo, el color, lo que se va). En la app de detrás, `AppFrame.tsx` elige qué análisis abre y qué mide, y `app/appCamera.ts` lleva su cámara.
  - **La app abre el par oficial** (`OFFICIAL_PAIR_SLUG`), que tiene georreferencia y, con el fondo de mapa, relieve. Al cargar, la presentación le manda la cámara por su gancho (`wildfire:camera`), que abre su pestaña Mapa: así su relieve y sus teselas ya están listos al llegar a la transición. Se mide su mapa por el lienzo de MapLibre, y se le vuelve a mandar la cámara si su alto pide otro zoom y al entrar en la transición, por si en un ensayo se movió.
  - **La cámara** (`TERRAIN_CAMERA`, en `scene/mapFrame.ts`): el centro entre los dos fuegos y algo al sur, 55° de inclinación (por debajo de los 60° en que MapLibre pone la niebla y se ve el cielo), −10° de rumbo y 47 km del centro a la cámara. El zoom sale de esa distancia y del alto del mapa (`mapCamera`), así que en cualquier pantalla se ve lo mismo de arriba abajo.
  - **La escena acaba con la pose de MapLibre** (`mapFraming`, en `scene/appView.ts`): la misma distancia, inclinación, rumbo y campo de visión (36,87°), y el centro de la perspectiva en el del mapa, que no es el de la ventana (`Framing.center`, que aplica `CameraRig` con la vista desplazada de three.js). Lo comprueba `appView.test.ts` contra las matrices de MapLibre 6.14 (`_calcMatrices`): cada punto del suelo cae a menos de 0,05 px de donde lo pinta. Solo cuadra con una cámara centrada a la latitud de `TERRAIN_CAMERA`, la de la escala del relieve.
  - **El suelo pasa al de su mapa** (`withMapShape` y `toMapShape`, un segundo morph target que solo existe con la opción): MapLibre pinta en Web Mercator con el norte verdadero arriba, y la escena va en la cuadrícula UTM 30N de la imagen, casi 1° girada; a 40 km del centro son cientos de metros. Cada vértice va a su sitio de Web Mercator (`lonLatOf`, la UTM con la serie de Krüger, y `mapPoint`), con el relieve ×2,5 y sin la curvatura de la Tierra. El entorno no se pinta bajo la escena (su malla es más gruesa y asomaría) y el trozo del oeste se va, porque no tiene imagen real. Cuesta unos 190 ms al cargar (318 000 vértices), solo con la opción.
  - **El suelo, como el mapa**: sin cortina y sin humo, porque el mapa de la app pone de fondo la ortofoto PNOA (`defaultBackground`, en `frontend/src/map/basemap.ts`). Con el color de `MAP_LOOK`, una curva por canal: se ajustó con la descarga de Copernicus Browser del 24 jul, y el 16 oct se bajó su ganancia para que el color medio del suelo sea el de la ortofoto (`encaje.py` dice la curva que queda). Nuestras capas siguen pegadas al relieve hasta que la app se funde, sin la flecha del humo, que llega con la del mapa.
  - **Se funde** cuando ha llegado la cámara y la app contesta que ya ha pintado la suya (`wildfire:camera-ready`). Si no contesta, se funde igual 4 s después de llegar la cámara. La respuesta llega con el mapa quieto (`idle`); si la app se acaba de cargar, aún le pueden faltar teselas del relieve, y su suelo sube a su sitio después del fundido. Por eso la cámara se le manda al cargar la presentación.
  - **Para medirla**: `make demo` en otra terminal y `node scripts/encaje.mjs [--gpu] [--size 1366x768 …]` (`--3d` se acepta y no cambia nada). Captura la app sin los rótulos de los núcleos ni los mandos, cuando su mapa deja de cambiar (como estará en la final, con la cámara mandada al cargar), y `scripts/encaje.py` da el desfase en 12 zonas del mapa, de lo lejano a lo cercano, y el color del suelo sin capas. Con `--gpu`, Chrome usa la gráfica: en 3D, por SwiftShader, va muy lento. Solo con `--3d`: en 2D, la captura de la escena sale negra (la gráfica suelta el lienzo parado mientras la app lo tapa). El 15 oct, con la RTX 3090: a 1920 × 1080, 0 px en y y 0–1 px en x en las 12 zonas (mediana 0,35 px; como mucho 1,05), y ΔE76 del suelo 3,9; a 1366 × 768, igual (0,68 px como mucho) y 3,6.
  - **Lo que encaja y lo que no** (16 oct, con la escena del 26 jul y Ávila-Madrid en la app, RTX 3090): el suelo, a 0 px en x y en y en todas las zonas, a 1920 × 1080 y a 1366 × 768 (mediana de 0,03–0,19 px; como mucho 0,21). Las capas son las mismas y con el mismo estilo. Lo que cambia al fundirse es el suelo, que pasa de Sentinel-2 a la ortofoto: el color medio es el mismo, y el ΔE76 queda en 5,1 de mediana (p90 de 14–19). Las líneas y la trama van pintadas sobre el suelo: en la vista oblicua engordan de cerca, y en la app miden lo mismo en pantalla.
- **Con la gráfica**, en el portátil de la final (`make preflight` mide los FPS; lo demás, a ojo, con `make demo` y `make pitch`):
  - los FPS del análisis y de la transición, que ahora pintan nuestras capas en una segunda pasada, encima de la escena;
  - que el vuelo y el fundido van suaves, y que el tono de la escena se apaga sin saltos mientras la cámara llega;
  - que al fundirse la app no cambia nada: ni el suelo, ni el área quemada, ni las flechas. Por SwiftShader los colores ya coinciden; con la gráfica pueden variar un poco.

## ¿Por qué fiarse? y cierre

Las diapositivas 7 y 8 del guion. Hasta entonces, en su lugar iban cómo funciona (`arquitectura`) y resultados (`resultados`), con la comparación con EMS sobre el terreno.

- **¿Por qué fiarse?** (`fiarse`): la Península entera (`PENINSULA`), en vertical y con el norte arriba, y, en la mitad izquierda, la capa de `src/Trust.tsx` sobre un degradado oscuro, sin `dim`: dos bloques con poco texto y las imágenes delante. El vuelo desde la app dura 3 s (`blend`).
  - **La Península con los tres incendios** (`scene/ThreeFires.tsx`, con la lógica en `scene/threeFires.ts`): el bloque «Generaliza» se ve en el mapa. Cuando llega la cámara, se encienden una tras otra, a 0,4 s, las marcas de Ávila-Madrid, Niebla y La Mierla. Cada una es un punto que brilla en su sitio del globo, del color del haz y con el bloom, y una tarjeta en la columna de la derecha, de norte a sur, unida a él por una línea: la miniatura de su resultado (la True Color con el área quemada y el fuego activo encima), la fecha, el área quemada redondeada y su horquilla. Debajo, «Mismo código, mismos umbrales». Las enciende el valor de escena `fires` (0 a 1), solo en esta diapositiva; al ir al cierre se funden con su `blend`.
  - **Las tarjetas son HTML**, con las clases de la maqueta (`.hud`, `.caps`, `.num`), en una capa propia sobre el lienzo, siempre montada: las miniaturas cargan al empezar, y cada fotograma solo cambia su opacidad y la línea. Su caja va en rem (`CARD` y `cardBox`), así que escala con la pantalla como el texto.
  - **El encuadre** mira a la costa de Portugal desde 2900 km: la Península queda entre la capa de texto y las tarjetas. El ancho que se ve no cambia con la proporción de la pantalla, así que a 4:3 cabe igual. Unas pruebas (`framings.test.ts`) comprueban, a 16:9 y a 4:3, que la costa y las tres marcas quedan entre la mitad izquierda y la columna de tarjetas, y ninguna bajo una tarjeta.
  - **Las cifras de las tarjetas** van redondeadas a mano en `FIRES` (`threeFires.ts`). Una prueba (`threeFires.test.ts`) las compara con `public/fires/fires.json`, que sale de los precalculados: si se separan más de un 2 %, falla, y se cambian a mano.
  - **Descarta los falsos positivos**: tres miniaturas reales del par oficial de Ávila-Madrid: un embalse dentro del área quemada, negro en el SWIR; el centro de Madrid, rojizo en el SWIR como lo quemado; y el mismo recorte de humo en True Color y en SWIR. Las recorta `scripts/fiarse.py` del par de `data/reto/` a `public/fiarse/`.
  - **Se mide**: la IoU frente a Copernicus EMS (0,71), menos de 10 s y sin red, siempre con la frase «es coherencia con EMS, no una validación independiente». La cifra no sale de la línea base de la aceptación (`scene/f1Baseline.ts`, que no existe aún).
  - Abajo, la escena común.
  - Solo enseña lo observado: ni la propagación, ni la cicatriz antigua, ni las nubes.
- **Para capturarla**: `npm run snap -- fiarse` (y `--size 1024x768`, a 4:3), con las tres marcas encendidas. El vuelo desde la app y el encendido, solo en una ventana de verdad.
- **Rendimiento**: tres puntos (seis esferas pequeñas que no se dibujan con `fires` a 0) y tres imágenes HTML de 360 × 240. No se ha medido con S en el portátil de la final.
- **Cierre** (`cierre`): desde la Península, subimos a la órbita y la cámara va con Sentinel-2 (`closingFraming`), a unos 20 m, por delante y por encima, y mira atrás, a la Península que deja. La Península queda en el centro de lo que se ve a la derecha del texto y el satélite, arriba a la derecha, contra el horizonte y el espacio, sin taparla. Mira hacia atrás porque el ala sale por la izquierda del vuelo: así va hacia la derecha de la pantalla, lejos del texto, como en el render de ESA. Lo de arriba del encuadre es la vertical del lugar, así que el horizonte no se tuerce. La focal es la de Sentinel-2 (24 mm), para que quepan la Península, el satélite y el horizonte.
- **La pasada del cierre** (`CLOSING_PASS` y `CLOSING_KEYS`, en `scene/framings.ts`) empieza sobre Marruecos, unos 750 km al sur de la escena, con la Península delante de la cámara. Sale a cinco veces la velocidad real (`CLOSING_SPEEDUP`), así que casi la mitad de la pasada se va en el vuelo de la cámara y, cuando llega (a los 6 s), aún va a 3,6 veces. Frena hasta pararse a los 21 s, a unos 1100 km, con la Península ya en el centro. Desde ahí no se mueve: el cierre se queda durante las preguntas y la Península no se va. Las mismas claves mueven el satélite (`pass`) y la cámara, que lo sigue exactamente. Una prueba (`wing.test.ts`) comprueba, a 16:9 y a 4:3, que desde que llega la cámara la escena queda en el centro y el satélite no tapa la Península, y que al pararse se ve entera, a la derecha del texto.
- **La órbita** (`scene/orbit.ts`) es un círculo de unos 100 min. En el segundo 0 el satélite pasa sobre la escena, rumbo 193°, y gira para mirar siempre al nadir. Al minuto va sobre Andalucía y luego sobre África. `Sentinel2` lo pone en el segundo que dice el valor de escena `pass`. En las diapositivas que no lo nombran se queda sobre la escena, a 786 km y fuera de cuadro.
- **Para capturar el cierre**: `npm run snap -- cierre@144 cierre@300 cierre`. En el fotograma 144 (6 s) llega la cámara, y en el 300 (12,5 s) la pasada aún frena; sin fotograma, la captura es la del final del tramo, con la pasada ya parada, como se queda durante las preguntas.

| Archivo | Qué es | Cómo se rehace |
|---|---|---|
| `public/fiarse/*.jpg` | Las miniaturas de «¿Por qué fiarse?»: recortes del par oficial de Ávila-Madrid | `uv run pitch/scripts/fiarse.py` |
| `public/fires/fires.json`, `public/fires/<slug>.jpg` | Las marcas de los tres pares oficiales: dónde están (el centro del perímetro del incendio, de su georreferencia), la fecha y el área quemada con su horquilla, y la miniatura de su resultado | `uv run pitch/scripts/tres_incendios.py` (lee los precalculados de `frontend/public/results/`; sin red). Al volver a precalcular, se pasa otra vez |
| `public/ems-26jul.json` | El perímetro de Copernicus EMS del 26 jul y la zona que cartografió (lo pinta `Comparison`, que no enciende ninguna diapositiva) | `uv run pitch/scripts/ems.py data/external/ems-emsr900 pitch/public/ems-26jul.json` |
| `public/analisis-26jul.json` | Las capas del par oficial (Ávila-Madrid) en la cuadrícula de la escena, con sus cifras | `uv run pitch/scripts/analisis.py` (lee `frontend/public/results/avila-madrid-2026-07-26/analysis.json`) |

Créditos: Copernicus Emergency Management Service (© Unión Europea, EMSR900).

## Ver lo que pintas

```text
npm run snap -- portada incendio problema@60 problema~40 [--size 1920x1080]
```

- Cada argumento es una diapositiva. Puede llevar un fotograma (`@60`) y unos segundos del reloj de ambiente (`~40`). Sin fotograma se captura el último del tramo, que es como se ve mientras se habla.
- Guarda los PNG en `.snaps/` y dice la ruta de cada uno.
- Levanta su propio Vite y un Chrome sin ventana. Si no encuentra Chrome ni Chromium, se le da la ruta con `CHROME=/ruta`.
- WebGL va por software (SwiftShader): tarda unos segundos por captura y los colores cambian un poco respecto a la gráfica, pero sale igual en cualquier máquina. Los FPS de verdad se miran con la tecla S.
- Falla si la consola da errores o si la página pide algo fuera de local.

Para ver qué deja pillado un cambio de diapositiva: `node scripts/tirones.mjs`. Recorre todas las diapositivas con AvPág y dice, en cada cambio, los programas que se compilan y las texturas que se suben; lo esperado es que todo pase al cargar. Va por SwiftShader, así que los milisegundos no son los de la gráfica.

## Trampas

- **Shaders propios.** El Canvas usa profundidad logarítmica, porque en la misma escena hay cosas a 1 cm y a 60 000 unidades. Un `ShaderMaterial` tiene que llevar los `#include <logdepthbuf_*>`. Las plantillas son `src/scene/glowMaterial.ts` y `src/scene/smokeMaterial.ts`.
- **Texturas lineales.** R3F marca como sRGB toda textura que se pasa a `map` en JSX. Para una imagen lineal, como las de la app, el material se crea en código (ver `Terrain.tsx`).
- **Sin conexión.** Algunos atajos de drei descargan cosas de internet: `<Environment preset>`, la fuente por defecto de `<Text>` y el decodificador Draco de `useGLTF` (el satélite se carga con el `GLTFLoader` de three, sin Draco). Todo lo que se cargue tiene que salir de `public/`, de `node_modules` o del repo (alias `@results`, `@docs` y `@baselines`), y `npm run snap` avisa si no es así.
- **Colores.** Los arrays (`[0.86, 0.58, 0.16]`) van en lineal, como en Blender, y los `#hex`, en sRGB.
- **Bruma.** Solo la usan los materiales estándar; los shaders propios no.
- **El tono de la escena.** `ToneMapping` de postprocessing viene con `BlendFunction.SRC`, que no mira la opacidad: para apagarlo poco a poco, como en la transición, va con `NORMAL` (World.tsx).
- **Lo que va encima de la escena** (`MapLayers`, con el `Hud` de drei, después de EffectComposer): Preload no lo ve, así que se compila aparte al cargar. Se compila antes de que EffectComposer quite el tono del renderer: por eso sus materiales van sin tono (`toneMapped: false`), o al pintarlos haría falta otro programa y el cambio de diapositiva se quedaría pillado.
- **Morph targets.** R3F no los prepara en una `<mesh>` de JSX, y Preload pinta antes del primer `useFrame`: una malla de `flatteningPlane` se crea en código (`new Mesh`) y va como `<primitive>` (ver `Terrain.tsx`).
- **La cámara de la app, para la vuelta** (`readMapCamera`, en `app/appCamera.ts`). La app no publica su cámara: su gancho solo la recibe (`frontend/src/map/cameraMessage.ts`). Se lee del componente que guarda el mapa: React deja su fibra en el contenedor de MapLibre (`.maplibregl-map`, `__reactFiber$…`) y, subiendo por ella, el primer `useRef` con la cámara de MapLibre (`getCenter`, `getZoom`, `getPitch`, `getBearing`) es el mapa (`map` de `frontend/src/map/MapView.tsx`). Si React o MapView cambian y no se encuentra, la vuelta sale de la cámara de la transición, sin error. Lo limpio sería que la app contestara con su cámara por el gancho. Se comprobó el 16 oct con la app compilada (`make demo`): leía la cámara movida.
- **La app detrás.** Si cambia el contenedor del visor de la app (`.viewer`, solo en la 2D) o cómo encaja la imagen (`fitView`), la transición deja de cuadrar: `appView.test.ts` compara con `fitView`, pero el contenedor solo se ve en Chrome.
- **La vista 3D de la app** (la transición por defecto). La escena copia la cámara de MapLibre 6.14: su campo de visión (36,87°), sus teselas de 512 px y su Web Mercator, la exageración del relieve de la app (×2,5) y su centro a 0 m (`centerClampedToGround: false`). Si cambia algo de eso, o el lienzo `.maplibregl-canvas`, o los mensajes del gancho de la cámara (`frontend/src/map/cameraMessage.ts`, que `app/appCamera.ts` repite), deja de cuadrar: `appView.test.ts` compara con las matrices de MapLibre, pero el lienzo y los mensajes solo se ven en Chrome (`node scripts/encaje.mjs --3d`).
