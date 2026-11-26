import type { ReactNode } from 'react'

import type { Analysis, Measure } from '@/api/types'
import type { Propagation, Timeline } from '@/capas'
import { BearingArrow } from '@/icons/BearingArrow'
import { bilinear } from '@/map/wind/wind'
import { detectsFire, type FireZone } from '@/map/zones'
import { formatNumber } from '@/measures/format'
import { okLayer } from '@/data/layers'
import { compass16 } from '@/shell/coordinates'
import { imageTime } from '@/shell/imageTime'
import { dayText, modelTimeText, type StepContext } from '@/shell/steps'

import { about, communique, kmValue } from './communique'
import { threatenedBy } from './settlements'

/** La horquilla de una cifra en una barra: el tramo de la horquilla y una marca en la cifra. */
function RangeBar({ measure }: { measure: Measure }) {
  if (!measure.range) return null
  const [low, high] = measure.range
  const top = high * 1.12 || 1
  return (
    <div className="range" aria-hidden>
      <span style={{ left: `${(low / top) * 100}%`, width: `${((high - low) / top) * 100}%` }} />
      <b style={{ left: `${(measure.value / top) * 100}%` }} />
    </div>
  )
}

interface TileProps {
  className: string
  swatch: string
  label: string
  value: string
  unit: string
  sub: string
  children?: ReactNode
}

/** Una cifra de la Situación: su nombre con su muestra de color (cortado con «…» si no cabe, y entero al pasar por
 *  encima), la cifra, lo que va debajo (la barra de la horquilla) y una línea pequeña. */
export function Tile({ className, swatch, label, value, unit, sub, children }: TileProps) {
  return (
    <div className={`tile ${className}`}>
      <p className="tile-label" title={label}>
        <i className={`sw ${swatch}`} aria-hidden />
        <span>{label}</span>
      </p>
      <p className="tile-value">
        {value}
        <small>{unit}</small>
      </p>
      {children}
      <p className="tile-sub" title={sub}>
        {sub}
      </p>
    </div>
  )
}

const rangeText = (m: Measure) => (m.range ? `${about(m.range[0])}–${about(m.range[1])} ha` : '')

function Head({ title, detail }: { title: string; detail: string | null }) {
  return (
    <div className="section-head">
      <span className="caps">{title}</span>
      {detail && <span className="num">{detail}</span>}
    </div>
  )
}

/** La situación de un día anterior (`situacionHTML()` de la maqueta): nuestro análisis de esa escena, con lo que creció
 *  desde la anterior. */
function ObservedSituation({ timeline, date }: { timeline: Timeline; date: string }) {
  const at = timeline.days.findIndex((d) => d.date === date)
  const day = timeline.days[at]
  if (!day) return null
  const before = timeline.days[at - 1]
  const { burned_area: burned, active_fire: fire, smoke } = day.measures
  const growth = before ? burned.value - before.measures.burned_area.value : null
  return (
    <>
      <Head title="Situación observada" detail={date.split('-').reverse().join('.')} />
      <div className="tiles">
        <Tile
          className="area"
          swatch="sw-burned"
          label={`Quemado · ${dayText(date)}`}
          value={`≈ ${about(burned.value)}`}
          unit="ha"
          sub={rangeText(burned)}
        >
          <RangeBar measure={burned} />
        </Tile>
        <Tile className="fire" swatch="sw-fire" label="Fuego activo" value={about(fire.value)} unit="ha" sub={rangeText(fire)}>
          <RangeBar measure={fire} />
        </Tile>
        <Tile
          className="perimeter"
          swatch="sw-burned"
          label={before ? `Desde el ${dayText(before.date)}` : 'Primera escena'}
          value={growth === null ? '—' : `${growth >= 0 ? '+' : '−'}${about(Math.abs(growth))}`}
          unit={growth === null ? '' : 'ha'}
          sub={growth === null ? 'la primera de la serie' : 'área quemada nueva'}
        />
        <Tile
          className="smoke"
          swatch="sw-smoke"
          label="Humo"
          value={smoke.value ? about(smoke.value) : '0'}
          unit="ha"
          sub={smoke.value ? 'puede ocultar área quemada' : 'sin humo en la escena'}
        />
      </div>
    </>
  )
}

/** Lo modelado desde la imagen (`situacionModelo()` de la maqueta): hasta qué hora llega, el área nueva con la
 *  sensibilidad de la k (nunca una cifra sola), los núcleos que alcanza y el viento de esa hora en la zona del incendio,
 *  el que usa el modelo. El contraste con Copernicus EMS va en la ficha del modelo, con sus fuentes. */
function ModeledSituation(props: {
  analysis: Analysis
  hours: number
  propagation: Propagation
  arrivals: (number | null)[]
  zones: FireZone[]
}) {
  const { analysis, hours, propagation, arrivals, zones } = props
  const when = imageTime(analysis)
  const area = propagation.new_area_ha[String(hours)]
  const settlements = analysis.nearby?.settlements ?? []
  const threatened = threatenedBy(settlements, arrivals, hours)
  const reached = settlements.filter((_, i) => threatened[i] !== null)
  const people = reached.reduce((sum, s) => sum + (s.population ?? 0), 0)
  const first = reached.length ? Math.min(...threatened.filter((t) => t !== null)) : null
  const fire = okLayer(analysis, 'active_fire')?.measures?.area
  const grid = propagation.wind[String(hours)]
  const [[west, north], , [east, south]] = propagation.bands.corners_lonlat
  const center = zones[0]?.center ?? [(west + east) / 2, (north + south) / 2]
  const wind = [0, 0]
  const speed = grid && bilinear(grid, grid.suelo, center[0], center[1], wind) ? Math.hypot(wind[0]!, wind[1]!) : null
  const imageDate = analysis.acquisition_date?.value
  return (
    <>
      <Head
        title="Situación modelada"
        detail={when ? `${when.day}${when.clock ? ` · ${when.clock}` : ''} + ${hours} h` : `+ ${hours} h`}
      />
      <div className="tiles">
        <Tile
          className="area modeled"
          swatch="sw-bands"
          label="Propagación"
          value={`+${hours}`}
          unit="h"
          sub={[
            `hasta las ${modelTimeText(propagation.start_utc, hours * 60)}`,
            area && `${about(area.low)}–${about(area.high)} ha nuevas`,
          ]
            .filter(Boolean)
            .join(' · ')}
        />
        <Tile
          className="perimeter modeled"
          swatch="sw-threatened"
          label="Núcleos alcanzados"
          value={formatNumber(reached.length)}
          unit={reached.length === 1 ? 'núcleo' : 'núcleos'}
          sub={
            first !== null
              ? `≈ ${formatNumber(people)} hab · el primero a las ${modelTimeText(propagation.start_utc, first)}`
              : 'ninguno en este plazo'
          }
        />
        {fire?.unit === 'ha' && (
          <Tile
            className="fire"
            swatch="sw-fire"
            label={`Fuego activo${imageDate ? ` · ${dayText(imageDate)}` : ''}`}
            value={about(fire.value)}
            unit="ha"
            sub="desde donde parte el modelo"
          />
        )}
        {speed !== null && (
          <Tile
            className="smoke"
            swatch="sw-wind"
            label={`Viento · ${grid!.utc} UTC`}
            value={formatNumber(Math.round(speed))}
            unit="km/h"
            sub="a 10 m · el que usa el modelo"
          />
        )}
      </div>
    </>
  )
}

interface SituationProps {
  analysis: Analysis
  /** Qué núcleos quedan bajo el humo, en el orden del análisis. */
  underSmoke: boolean[]
  /** El paso de la línea de tiempo; sin él, el de la imagen. */
  stepContext?: StepContext
  /** Las zonas del incendio: el viento modelado se lee en el centro de la primera. */
  zones?: FireZone[]
}

/** La Situación de la columna (`situacionHTML()` de la maqueta): el área quemada, el perímetro del incendio, el fuego
 *  activo y el humo, cada uno con su horquilla. Sin hectáreas, por qué. En un día anterior de la línea de tiempo, la de
 *  ese día; en lo modelado, lo que dice la propagación potencial. */
export function Situation({ analysis, underSmoke, stepContext, zones = [] }: SituationProps) {
  const step = stepContext?.step
  if (step?.kind === 'day' && stepContext?.timeline)
    return <ObservedSituation timeline={stepContext.timeline} date={step.day} />
  if (step?.kind === 'model' && stepContext?.propagation)
    return (
      <ModeledSituation
        analysis={analysis}
        hours={step.hours}
        propagation={stepContext.propagation}
        arrivals={stepContext.arrivals}
        zones={zones}
      />
    )
  const when = imageTime(analysis)
  const burnedLayer = okLayer(analysis, 'burned_area')
  const burned = burnedLayer?.measures?.area
  const fire = okLayer(analysis, 'active_fire')?.measures?.area
  const smoke = okLayer(analysis, 'smoke')?.measures?.area
  const line = burnedLayer?.fire_perimeter
  const fireDetected = detectsFire(analysis)
  const settlements = analysis.nearby?.settlements ?? []
  const covered = settlements.filter((_, i) => underSmoke[i])
  const people = covered.reduce((sum, s) => sum + (s.population ?? 0), 0)
  const direction = analysis.smoke_direction

  const head = <Head title="Situación" detail={when ? `${when.day}${when.clock ? ` · ${when.clock}` : ''}` : null} />
  // Sin hectáreas, o sin nada por encima del nivel bajo, no hay cifras: la frase dice por qué.
  if (!burned || burned.unit !== 'ha' || !fireDetected) {
    const { note, text } = communique(analysis)
    return (
      <>
        {head}
        <p className="text-[12.5px] leading-snug text-muted-foreground">{note ?? text}</p>
      </>
    )
  }
  return (
    <>
      {head}
      <div className="tiles">
        <Tile
          className="area"
          swatch="sw-burned"
          label="Área quemada"
          value={`${burned.bound === 'lower' ? '≥' : '≈'} ${about(burned.value)}`}
          unit="ha"
          sub={rangeText(burned)}
        >
          <RangeBar measure={burned} />
        </Tile>
        {line?.length.unit === 'm' && (
          <Tile
            className="perimeter"
            swatch="sw-perimeter"
            label="Perímetro"
            value={kmValue(line.length.value)}
            unit="km"
            sub={`${formatNumber(line.parts)} ${line.parts === 1 ? 'parte' : 'partes'}`}
          >
            <RangeBar measure={line.length} />
          </Tile>
        )}
        {fire?.unit === 'ha' && (
          <Tile
            className="fire"
            swatch="sw-fire"
            label="Fuego activo"
            value={`${fire.bound === 'lower' ? '≥ ' : ''}${about(fire.value)}`}
            unit="ha"
            sub={rangeText(fire)}
          >
            <RangeBar measure={fire} />
          </Tile>
        )}
        {smoke?.unit === 'ha' && smoke.value > 0 && (
          <Tile
            className="smoke"
            swatch="sw-smoke"
            label="Humo"
            value={about(smoke.value)}
            unit="ha"
            sub={
              covered.length
                ? `cubre ${formatNumber(covered.length)} ${covered.length === 1 ? 'núcleo' : 'núcleos'} · ≈ ${formatNumber(people)} hab`
                : `${rangeText(smoke)} · puede ocultar área quemada`
            }
          >
            <RangeBar measure={smoke} />
            {direction && (
              <div
                className="toward"
                title={direction.reference === 'image' ? 'Respecto a la imagen' : 'Respecto al norte'}
              >
                <BearingArrow degrees={direction.toward_deg} />
                hacia {compass16(direction.toward_deg)} ±{formatNumber(Math.round(direction.uncertainty_deg))}°
              </div>
            )}
          </Tile>
        )}
      </div>
      <div className="mini-legend" aria-hidden>
        <span>
          <i className="sw sw-perimeter" />
          Perímetro
        </span>
        <span>
          <i className="sw sw-burned" />
          Quemado
        </span>
        <span>
          <i className="sw sw-fire" />
          Fuego activo
        </span>
        {settlements.length > 0 && (
          <span>
            <i className="sw sw-settlement" />
            Núcleos
          </span>
        )}
      </div>
    </>
  )
}
