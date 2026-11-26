/** El parte de situación en formato de mensaje (SITREP): lo que da el análisis, con el grupo fecha-hora de la
 *  imagen y de la emisión, el lugar con su MGRS, la situación con sus horquillas, cuánto se fía, los núcleos, las
 *  carreteras afectadas y las fuentes. Informa; no recomienda medios. Se hace en el navegador y se copia tal
 *  cual. */
import type { Analysis, Measure } from '@/api/types'
import type { AffectedRoad } from '@/capas'
import { compass } from '@/map/nearby'
import { detectsFire, fireZones } from '@/map/zones'
import { formatNumber } from '@/measures/format'
import { okLayer } from '@/data/layers'
import { compass16, dtg, mgrsText } from '@/shell/coordinates'
import { imageTime } from '@/shell/imageTime'

import { about, kmValue } from './communique'
import { distanceText } from './settlements'

/** Lo que el parte no saca del análisis: el nombre del incendio, la provincia si se sabe, qué núcleos quedan bajo el
 *  humo (`underSmoke`, en el orden del análisis), las carreteras afectadas precalculadas del par (sin ellas, el
 *  parte no tiene esa sección) y la hora de la emisión. */
export interface SitrepContext {
  title: string
  province: string | null
  smoke: boolean[]
  roads?: AffectedRoad[] | null
  now: Date
}

/** Los núcleos cercanos que se nombran con su distancia: a esto o menos del frente activo… */
const NAMED_UP_TO_M = 2000
/** …y como mucho estos. */
const NAMED = 5

const clock = new Intl.DateTimeFormat('es-ES', {
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
  timeZone: 'Europe/Madrid',
})

/** Una fila con su nombre a 15 caracteres: «   Área quemada   ≈ 31.500 ha (…)». */
const row = (name: string, value: string) => `   ${name.padEnd(15)}${value}`
/** Un nombre a `width` caracteres, cortado con «…» si no cabe. */
const fit = (text: string, width: number) => (text.length > width ? `${text.slice(0, width - 1)}…` : text.padEnd(width))

/** «≈ 31.500 ha (29.200–34.000)», con ≥ si es un mínimo. */
function hectares(area: Measure, exact = false): string {
  const round = exact ? (v: number) => formatNumber(Math.round(v)) : about
  const mark = area.bound === 'lower' ? '≥ ' : exact ? '' : '≈ '
  const range = area.range ? ` (${round(area.range[0])}–${round(area.range[1])})` : ''
  return `${mark}${round(area.value)} ha${range}`
}

function situation(analysis: Analysis): string[] {
  const burned = okLayer(analysis, 'burned_area')
  const area = burned?.measures?.area
  if (!area) return [row('Área quemada', 'no hay')]
  if (!detectsFire(analysis)) return [row('Incendio', 'no se detecta (lo marcado es de nivel bajo)')]
  if (area.unit !== 'ha') return [row('Área quemada', 'sin escala: las hectáreas llegan al situar la imagen')]
  const lines = [row('Área quemada', hectares(area))]
  const line = burned.fire_perimeter
  if (line?.length.unit === 'm') {
    const parts = `${formatNumber(line.parts)} ${line.parts === 1 ? 'parte' : 'partes'}`
    lines.push(row('Perímetro', `${kmValue(line.length.value)} km · ${parts}`))
  }
  const fire = okLayer(analysis, 'active_fire')?.measures?.area
  if (fire?.unit === 'ha') lines.push(row('Fuego activo', hectares(fire, true)))
  const smoke = okLayer(analysis, 'smoke')?.measures?.area
  if (smoke?.unit === 'ha' && smoke.value > 0) {
    const toward = analysis.smoke_direction ? ` · hacia ${compass16(analysis.smoke_direction.toward_deg)}` : ''
    const range = smoke.range ? ` (${about(smoke.range[0])}–${about(smoke.range[1])})` : ''
    lines.push(row('Humo', `${about(smoke.value)} ha${range}${toward}`))
  }
  return lines
}

function reliability(analysis: Analysis): string[] {
  const geo = analysis.georeference
  const registration = analysis.extras.find((e) => e.name === 'registration')
  const lines =
    geo?.source === 'registration' && geo.residual_m != null
      ? [
          `   Registro: residuo ${formatNumber(Math.round(geo.residual_m))} m, ${formatNumber(geo.inliers ?? 0)} puntos`,
        ]
      : geo
        ? ['   Situado por las coordenadas del archivo.']
        : [`   Sin situar en el mapa${registration?.reason ? `: ${registration.reason}` : ''}.`]
  const smoke = okLayer(analysis, 'smoke')?.measures?.area
  if (smoke && smoke.value > 0) lines.push('   El humo puede ocultar área quemada.')
  return lines
}

function settlements(analysis: Analysis, smoke: boolean[]): string[] {
  const nearby = analysis.nearby
  if (!nearby) return []
  const all = nearby.settlements
  const inside = all.filter((s) => s.in_burned_area).map((s) => s.name)
  const close = all.filter((s) => !s.in_burned_area && s.distance.value <= NAMED_UP_TO_M).slice(0, NAMED)
  const people = (list: typeof all) => list.reduce((sum, s) => sum + (s.population ?? 0), 0)
  const under = all.filter((_, i) => smoke[i])
  const radius = formatNumber(nearby.radius_m / 1000)
  return [
    ...(inside.length ? [`   Dentro: ${inside.join(', ')}`] : []),
    ...close.map((s) => {
      const hab = s.population == null ? '' : ` ${formatNumber(s.population).padStart(6)} hab`
      return `   ${fit(s.name, 19)} ${distanceText(s.distance.value).padStart(7)} ${compass(s.bearing_deg).padEnd(2)}${hab}`
    }),
    `   ${formatNumber(all.length)} a ≤ ${radius} km · ≈ ${formatNumber(people(all))} hab`,
    ...(under.length ? [`   Bajo el humo: ${formatNumber(under.length)} · ≈ ${formatNumber(people(under))} hab`] : []),
  ]
}

/** Las carreteras que se nombran; del resto, «…». */
const ROADS_NAMED = 6
/** El ancho de una línea de carreteras, sin la sangría. */
const ROADS_WIDTH = 46

/** «M-957 (40 m) · M-510 (140 m) · M-501 (190 m)»: las primeras, con la distancia de las que pasan junto al fuego
 *  activo, en líneas de 46 caracteres como mucho (`parte()` de la maqueta). */
function roadLines(roads: AffectedRoad[]): string[] {
  if (!roads.length) return ['   Ninguna.']
  const names = roads.slice(0, ROADS_NAMED).map((r) => {
    const near = r.states.includes('near_active_fire') && r.active_fire_distance_m !== null
    return `${r.ref ?? r.name ?? 'sin nombre'}${near ? ` (${distanceText(r.active_fire_distance_m!)})` : ''}`
  })
  const packed = names.reduce<string[]>((rows, name) => {
    const last = rows[rows.length - 1]
    if (last !== undefined && `${last} · ${name}`.length <= ROADS_WIDTH) rows[rows.length - 1] = `${last} · ${name}`
    else rows.push(name)
    return rows
  }, [])
  return packed.map((row, i) => `   ${row}${i === packed.length - 1 && roads.length > ROADS_NAMED ? ' …' : ''}`)
}

/** El parte del análisis abierto, en texto de ancho fijo (`<pre>`), listo para copiar. */
export function sitrep(analysis: Analysis, { title, province, smoke, roads, now }: SitrepContext): string {
  const when = imageTime(analysis)
  const image =
    when?.instant != null
      ? `${dtg(new Date(when.instant))} (${clock.format(when.instant)} h. pen.${when.approximate ? ' aprox.' : ''})`
      : analysis.acquisition_date
        ? `${analysis.acquisition_date.value}, sin hora`
        : 'fecha desconocida'
  const center = fireZones(analysis)[0]?.center
  const sections: [string, string[]][] = [
    ['SITUACIÓN', situation(analysis)],
    ['FIABILIDAD', reliability(analysis)],
    ['NÚCLEOS (desde el frente activo)', settlements(analysis, smoke)],
    [`CARRETERAS AFECTADAS (${formatNumber(roads?.length ?? 0)})`, roads ? roadLines(roads) : []],
    [
      'FUENTES',
      [
        '   Sentinel-2 (ESA/Copernicus)' + (analysis.georeference ? ' · PNOA © IGN' : ''),
        `   ${analysis.nearby ? 'IGN · INE · ' : ''}${roads ? 'OSM · ' : ''}análisis ${analysis.id.slice(0, 8)}`,
      ],
    ],
  ]
  const body = sections
    .filter(([, lines]) => lines.length > 0)
    .flatMap(([name, lines], i) => ['', `${i + 1}. ${name}`, ...lines])
  return [
    'PARTE DE SITUACIÓN · SITREP',
    `IMAGEN    ${image}`,
    `EMISIÓN   ${dtg(now)}`,
    `LUGAR     ${title.toUpperCase()}`,
    ...(province ? [`          ${province.toUpperCase()}`] : []),
    ...(center ? [`MGRS      ${mgrsText(...center)} (centro)`] : []),
    ...body,
    '',
    'INFORMA; NO RECOMIENDA MEDIOS.',
    'ANÁLISIS AUTOMÁTICO: VERIFICAR ANTES DE DIFUNDIR.',
  ].join('\n')
}
