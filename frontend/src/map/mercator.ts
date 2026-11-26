/** Un punto en lon/lat. */
export type LonLat = [number, number]
/** Una caja en lon/lat: oeste, sur, este y norte. */
export type LonLatBox = [west: number, south: number, east: number, north: number]
/** Una tesela XYZ de Web Mercator, la cuadrícula de MapLibre, de los PMTiles y de los WMTS: [z, x, y]. */
export type Tile = [z: number, x: number, y: number]

/** La caja (oeste-sur, este-norte) de la huella: las cuatro esquinas de la imagen en lon/lat. */
export function footprintBounds(corners: LonLat[]): [LonLat, LonLat] {
  const lons = corners.map(([lon]) => lon)
  const lats = corners.map(([, lat]) => lat)
  return [
    [Math.min(...lons), Math.min(...lats)],
    [Math.max(...lons), Math.max(...lats)],
  ]
}

/** La caja de un anillo en lon/lat: la del de fuera de un polígono es la del polígono. Vacío, al revés (de +∞ a −∞). */
export function ringBox(ring: LonLat[]): LonLatBox {
  let [west, south, east, north] = [Infinity, Infinity, -Infinity, -Infinity]
  for (const [lon, lat] of ring) {
    west = Math.min(west, lon)
    south = Math.min(south, lat)
    east = Math.max(east, lon)
    north = Math.max(north, lat)
  }
  return [west, south, east, north]
}

/** El centro de la caja de la huella. */
export function footprintCenter(corners: LonLat[]): LonLat {
  const [[west, south], [east, north]] = footprintBounds(corners)
  return [(west + east) / 2, (south + north) / 2]
}

/** Un punto en Web Mercator, la cuadrícula del mundo de MapLibre: de 0 a 1 de oeste a este y de norte a sur. */
export type MercatorXY = [x: number, y: number]

/** De lon/lat a Web Mercator. */
export function toMercator([lon, lat]: LonLat): MercatorXY {
  return [(lon + 180) / 360, (1 - Math.asinh(Math.tan((lat * Math.PI) / 180)) / Math.PI) / 2]
}

/** De Web Mercator a lon/lat. */
export function fromMercator([x, y]: MercatorXY): LonLat {
  return [x * 360 - 180, (Math.atan(Math.sinh(Math.PI * (1 - 2 * y))) * 180) / Math.PI]
}

/** La tesela que contiene el punto, a zoom `z`. */
export function tileAt([lon, lat]: LonLat, z: number): Tile {
  const n = 2 ** z
  const phi = (lat * Math.PI) / 180
  return [z, Math.floor(((lon + 180) / 360) * n), Math.floor(((1 - Math.asinh(Math.tan(phi)) / Math.PI) / 2) * n)]
}

/** El lon/lat de un punto de la cuadrícula de teselas a zoom `z`: (x, y) en teselas, con decimales. */
function tilePoint(z: number, x: number, y: number): LonLat {
  const n = 2 ** z
  return [(x / n) * 360 - 180, (Math.atan(Math.sinh(Math.PI * (1 - (2 * y) / n))) * 180) / Math.PI]
}

/** La caja en lon/lat de una tesela. */
export function tileBox([z, x, y]: Tile): LonLatBox {
  const [west, north] = tilePoint(z, x, y)
  const [east, south] = tilePoint(z, x + 1, y + 1)
  return [west, south, east, north]
}

/** El centro de una tesela en Web Mercator: en latitud no es el punto medio de su caja. */
export function tileCenter([z, x, y]: Tile): LonLat {
  return tilePoint(z, x + 0.5, y + 0.5)
}

/** De píxeles de la imagen a lon/lat, interpolando entre las cuatro esquinas de la huella (sup. izq., sup. der.,
 *  inf. der. e inf. izq.).
 *
 *  shortcut: no es la proyección de la imagen. Con la UTM del 24 jul se aparta hasta 100 m (5 píxeles de 20 m, ~1 px
 *  de pantalla al abrir el mapa). Solo coloca la caja de cada trozo de las zonas del incendio, que solo
 *  encuadra la cámara; los polígonos de las capas van con el lon/lat exacto del contrato. Si hiciera falta más, el
 *  contrato daría el lon/lat de los trozos. */
export function pixelToLonLat(corners: LonLat[], grid: { width: number; height: number }) {
  const [topLeft, topRight, bottomRight, bottomLeft] = corners as [LonLat, LonLat, LonLat, LonLat]
  return ([x, y]: [number, number]): LonLat => {
    const u = x / grid.width
    const v = y / grid.height
    const at = (i: 0 | 1) =>
      (1 - u) * (1 - v) * topLeft[i] + u * (1 - v) * topRight[i] + u * v * bottomRight[i] + (1 - u) * v * bottomLeft[i]
    return [at(0), at(1)]
  }
}
