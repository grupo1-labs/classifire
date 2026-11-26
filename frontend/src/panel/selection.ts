/** Lo elegido en la lista, en la búsqueda o en el mapa, el contrato con el mapa: vive en App y llega
 *  a `MapView` como `selection` y `onSelect`. `index` es su posición en `analysis.nearby.settlements` (un núcleo), en
 *  `fireZones(analysis)` (una zona) o en la lista de carreteras. Un objeto nuevo con lo mismo pide volver a ir
 *  («Centrar»). */
export interface Selection {
  kind: 'settlement' | 'zone' | 'road'
  index: number
}

export const sameSelection = (a: Selection | null, b: Selection | null) =>
  a === b || (a !== null && b !== null && a.kind === b.kind && a.index === b.index)
