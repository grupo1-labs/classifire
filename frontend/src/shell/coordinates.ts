/** Las coordenadas que lee el puesto de mando: MGRS (STANAG 2211), UTM, latitud y longitud, y el grupo
 *  fecha-hora de un instante. Se calculan en el navegador, con lo que ya trae el análisis. WGS 84; sin las excepciones
 *  de Noruega y Svalbard, que no tocan la península. */
import { formatNumber } from '@/measures/format'

/** Un punto en UTM, en metros. */
export interface Utm {
  zone: number
  /** La banda de latitud, de 8°: «T» en el norte de la península, «S» en el sur. */
  band: string
  easting: number
  northing: number
}

const A = 6378137
const F = 1 / 298.257223563
const K0 = 0.9996
const E2 = F * (2 - F)
const EP2 = E2 / (1 - E2)
const BANDS = 'CDEFGHJKLMNPQRSTUVWX'

/** El punto en su zona UTM (la proyección de Krüger, a seis términos: al milímetro en una zona). */
export function toUtm(lon: number, lat: number): Utm {
  const zone = Math.floor((lon + 180) / 6) + 1
  const phi = (lat * Math.PI) / 180
  const lambda = (lon * Math.PI) / 180
  const lambda0 = (((zone - 1) * 6 - 180 + 3) * Math.PI) / 180
  const n = A / Math.sqrt(1 - E2 * Math.sin(phi) ** 2)
  const t = Math.tan(phi) ** 2
  const c = EP2 * Math.cos(phi) ** 2
  const a = Math.cos(phi) * (lambda - lambda0)
  const m =
    A *
    ((1 - E2 / 4 - (3 * E2 ** 2) / 64 - (5 * E2 ** 3) / 256) * phi -
      ((3 * E2) / 8 + (3 * E2 ** 2) / 32 + (45 * E2 ** 3) / 1024) * Math.sin(2 * phi) +
      ((15 * E2 ** 2) / 256 + (45 * E2 ** 3) / 1024) * Math.sin(4 * phi) -
      ((35 * E2 ** 3) / 3072) * Math.sin(6 * phi))
  const easting =
    K0 * n * (a + ((1 - t + c) * a ** 3) / 6 + ((5 - 18 * t + t ** 2 + 72 * c - 58 * EP2) * a ** 5) / 120) + 500000
  let northing =
    K0 *
    (m +
      n *
        Math.tan(phi) *
        (a ** 2 / 2 +
          ((5 - t + 9 * c + 4 * c ** 2) * a ** 4) / 24 +
          ((61 - 58 * t + t ** 2 + 600 * c - 330 * EP2) * a ** 6) / 720))
  if (lat < 0) northing += 10_000_000
  const band = BANDS[Math.min(BANDS.length - 1, Math.max(0, Math.floor((lat + 80) / 8)))]!
  return { zone, band, easting, northing }
}

/** «30T 355.763 4.464.209». */
export function utmText(lon: number, lat: number): string {
  const { zone, band, easting, northing } = toUtm(lon, lat)
  return `${zone}${band} ${formatNumber(Math.round(easting))} ${formatNumber(Math.round(northing))}`
}

/** MGRS a 10 m, la precisión de los datos: «30T UK 5576 6420». La letra de la columna del cuadrado de 100 km sale de
 *  la zona (seis juegos de letras) y la de la fila, de la northing (veinte letras, desplazadas cinco en las zonas
 *  pares). Las cifras se truncan, no se redondean, como manda MGRS: 64.209,8 m da 6420. */
export function mgrsText(lon: number, lat: number): string {
  const { zone, band, easting, northing } = toUtm(lon, lat)
  const set = ((zone - 1) % 6) + 1
  const column = ['ABCDEFGH', 'JKLMNPQR', 'STUVWXYZ'][(set - 1) % 3]![Math.floor(easting / 100000) - 1]
  const row = 'ABCDEFGHJKLMNPQRSTUV'[(Math.floor(northing / 100000) + (set % 2 === 0 ? 5 : 0)) % 20]
  const digits = (meters: number) => String(Math.floor((meters % 100000) / 10)).padStart(4, '0')
  return `${zone}${band} ${column}${row} ${digits(easting)} ${digits(northing)}`
}

const degrees = new Intl.NumberFormat('es-ES', { minimumFractionDigits: 4, maximumFractionDigits: 4 })

/** «40,3160° N  4,6976° O», con dos espacios entre las dos. */
export function latLonText(lon: number, lat: number): string {
  const ns = `${degrees.format(Math.abs(lat))}° ${lat >= 0 ? 'N' : 'S'}`
  return `${ns}  ${degrees.format(Math.abs(lon))}° ${lon >= 0 ? 'E' : 'O'}`
}

const COMPASS_16 = ['N', 'NNE', 'NE', 'ENE', 'E', 'ESE', 'SE', 'SSE', 'S', 'SSO', 'SO', 'OSO', 'O', 'ONO', 'NO', 'NNO']

/** El rumbo en uno de los dieciséis puntos: «SSE» para 160°. */
export function compass16(degrees: number): string {
  return COMPASS_16[Math.round((((degrees % 360) + 360) % 360) / 22.5) % 16]!
}

const MONTHS = ['ENE', 'FEB', 'MAR', 'ABR', 'MAY', 'JUN', 'JUL', 'AGO', 'SEP', 'OCT', 'NOV', 'DIC']
const two = (n: number) => String(n).padStart(2, '0')

/** El grupo fecha-hora de un instante, en UTC (Z), como en los mensajes: «261115Z JUL 26». */
export function dtg(when: Date): string {
  const day = `${two(when.getUTCDate())}${two(when.getUTCHours())}${two(when.getUTCMinutes())}Z`
  return `${day} ${MONTHS[when.getUTCMonth()]} ${two(when.getUTCFullYear() % 100)}`
}
