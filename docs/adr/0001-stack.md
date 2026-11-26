# Stack: núcleo Python, FastAPI, React + MapLibre/deck.gl

**Status:** accepted (2026-10-10)

El procesado va en Python con uv (numpy, rasterio, scikit-image/OpenCV), porque es el estándar para imágenes de satélite y los scripts de datos ya lo usan. Una API fina con FastAPI lo expone a una web React + Vite + TypeScript con Tailwind y shadcn/ui, que aprovecha el catálogo de componentes del equipo. El mapa usa MapLibre GL, con relieve 3D, más deck.gl para las capas pesadas en GPU (vegetación en 3D, animación temporal), porque la herramienta es para entornos críticos y tiene que ir fluida. La IA generativa, si entra, usa un endpoint compatible con OpenAI para no atarse a un proveedor.

**Considered Options**

- **Streamlit**: todo en Python y más rápido de montar, pero con aspecto genérico y poco control del mapa.
- **Procesar en el navegador con TypeScript**: muy portátil, pero difícil con GeoTIFF, georreferenciación y modelos.
- **Next.js**: no aporta nada a una demo local.

**Nota (2026-10-12):** además de la demo local hay una URL pública estática ([ADR 0005](0005-despliegue-local-y-estatico.md)). El stack no cambia: Vite exporta la web como archivos estáticos, así que Next.js sigue sin hacer falta.

**Nota (2026-10-13):** la presentación de la final (16 oct) es una web 3D aparte, en `pitch/`, con three.js y React Three Fiber, sobre el mismo toolchain (Vite, TypeScript y React 19). No comparte bundle ni despliegue con la herramienta. Porta en tiempo real la animación 3D-02 en lugar de enseñar el vídeo.
