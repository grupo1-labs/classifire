import type { AddLayerObject, Map as MapLibreMap } from 'maplibre-gl'
import { FetchSource, PMTiles } from 'pmtiles'

// El suelo del mapa: las capas de debajo de todo, en su orden, y los PMTiles de la API que las pintan.

/** El sombreado del relieve, su fuente y su capa (`terrain.ts`). */
export const RELIEF_SHADE = 'relief-shade'
/** La ortofoto, su fuente y su capa (`basemap.ts`). */
export const BASEMAP_LAYER = 'basemap'
/** Las capas del suelo, de abajo arriba: el fondo neutro del estilo, el sombreado del relieve, que así solo se ve
 *  fuera de la ortofoto, y la ortofoto. Llegan cuando llegan sus datos, en cualquier orden. */
const GROUND_LAYERS = ['background', RELIEF_SHADE, BASEMAP_LAYER]

/** Pone una capa del suelo en su sitio: encima de las del suelo que van debajo de ella y debajo de todo lo demás. */
export function addGroundLayer(map: MapLibreMap, layer: AddLayerObject): void {
  const rank = GROUND_LAYERS.indexOf(layer.id)
  const above = map.getLayersOrder().find((id) => {
    const other = GROUND_LAYERS.indexOf(id)
    return other === -1 || other > rank
  })
  map.addLayer(layer, above)
}

/** Un PMTiles que sirve la API, leído sin la caché del navegador. Con el relieve, su sombreado y la ortofoto pidiendo
 *  a la vez trozos (Range) del mismo archivo, Chrome a veces daba bytes cruzados de su caché, siempre en la misma
 *  tesela con la misma cámara: MapLibre avisaba de que no podía decodificarla y la dejaba sin pintar. Es lo que hace
 *  pmtiles 4.5 en Chrome para Windows, con este campo interno: al cambiar de versión, mirar que sigue. */
export function uncachedArchive(url: string): PMTiles {
  const source = new FetchSource(url)
  source.chromeWindowsNoCache = true
  return new PMTiles(source)
}
