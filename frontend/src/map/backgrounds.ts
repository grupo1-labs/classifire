/** Los nombres de los fondos, aparte de `basemap.ts`, que carga MapLibre: la leyenda y «Fondo» también van en
 *  el visor, que no espera a descargarlo. */
import type { Background } from './basemap'

/** Cómo se llama cada fondo en el selector (`name` y `note`) y en la leyenda (`long` y `note`), como en la maqueta. */
export const BACKGROUNDS: Record<Background, { name: string; long: string; note: string }> = {
  orthophoto: { name: 'Ortofoto', long: 'Ortofoto PNOA (IGN)', note: 'para orientarse; otro sensor y otra fecha' },
  smoke_free: { name: 'Sin humo', long: 'Sentinel-2 sin humo', note: 'reconstruida desde el SWIR: no es una foto' },
  true_color: { name: 'True Color', long: 'Imagen del reto · True Color', note: 'tal cual, con el humo' },
  swir: { name: 'SWIR', long: 'Imagen del reto · SWIR', note: 'atraviesa el humo' },
}
