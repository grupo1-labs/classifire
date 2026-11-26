import type { Analysis } from '@/api/types'
import type { Roads } from '@/capas'
import { BearingArrow } from '@/icons/BearingArrow'
import { SmokeIcon } from '@/icons/SmokeIcon'
import { compass } from '@/map/nearby'
import type { FireZone } from '@/map/zones'
import { formatNumber } from '@/measures/format'
import { dayText, modelTimeText, pairText, type StepContext } from '@/shell/steps'

import { roadClassText, roadStateText } from './roads'
import { type Selection, sameSelection } from './selection'
import { distanceText, kmRounded, settlementOrder, threatenedBy } from './settlements'
import { zoneName, zoneRanges, zoneValue } from './zoneText'

export type ListTab = 'zones' | 'settlements' | 'roads'

const TAB_NAME: Record<ListTab, string> = { zones: 'Zonas', settlements: 'Núcleos', roads: 'Carreteras' }

/** Lo que se dice al pasar por encima del icono del humo. */
const UNDER_SMOKE = 'Bajo el humo de la imagen: el True Color no ve el suelo'

interface ListsProps {
  analysis: Analysis
  zones: FireZone[]
  underSmoke: boolean[]
  tab: ListTab
  onTab: (tab: ListTab) => void
  selection: Selection | null
  onSelect: (selection: Selection) => void
  /** El paso de la línea de tiempo: en lo modelado, los núcleos alcanzados van detrás de los de dentro. */
  stepContext?: StepContext
  /** Las carreteras afectadas precalculadas del par, o null. */
  roads?: Roads | null
}

/** Las pestañas Zonas · Núcleos · Carreteras de la columna (`listaB()` y `listaPar()` de la maqueta). Cada fila elige
 *  lo suyo: el mapa va a ello y se abre su ficha. */
export function Lists(props: ListsProps) {
  const { analysis, zones, underSmoke, tab, onTab, selection, onSelect, stepContext, roads = null } = props
  const nearby = analysis.nearby
  const extra = analysis.extras.find((e) => e.name === 'nearby')
  const settlements = nearby?.settlements ?? []
  const step = stepContext?.step
  const start = stepContext?.propagation?.start_utc
  /** Los núcleos alcanzados hasta el paso modelado, con su llegada en minutos; null los demás. */
  const threatened =
    step?.kind === 'model' && stepContext ? threatenedBy(settlements, stepContext.arrivals, step.hours) : []
  const counts: Record<ListTab, number> = {
    zones: zones.length,
    settlements: settlements.length,
    roads: roads?.roads.length ?? 0,
  }
  const pressed = (kind: Selection['kind'], index: number) => sameSelection(selection, { kind, index })

  const settlementList = nearby ? (
    <>
      {settlementOrder(settlements, threatened).map((i) => {
        const s = settlements[i]!
        // Con el día si ya es otro: ordenados por llegada, «21:08» y «05:06» se leerían al revés.
        const arrival = threatened[i] != null && start ? modelTimeText(start, threatened[i]!) : null
        return (
          <button
            key={`${s.name}-${i}`}
            type="button"
            className="row"
            aria-pressed={pressed('settlement', i)}
            onClick={() => onSelect({ kind: 'settlement', index: i })}
          >
            <span className="icon" aria-hidden>
              <i className={`sw ${arrival ? 'sw-threatened' : 'sw-settlement'} ${s.in_burned_area ? 'inside' : ''}`} />
            </span>
            <span className="name">
              {s.name}
              {s.in_burned_area && <span className="inside-tag">DENTRO</span>}
              {underSmoke[i] && (
                <span className="smoke-mark" title={UNDER_SMOKE}>
                  <SmokeIcon />
                </span>
              )}
              <small>
                {arrival && <span className="arrival">llega ~{arrival} · modelado</span>}
                {s.population == null ? 'sin dato de habitantes' : `${formatNumber(s.population)} hab`}
              </small>
            </span>
            <span className="distance">{s.in_burned_area ? '0 m' : distanceText(s.distance.value)}</span>
            <span className="bearing">
              {!s.in_burned_area && (
                <>
                  <BearingArrow degrees={s.bearing_deg} />
                  {compass(s.bearing_deg)}
                </>
              )}
            </span>
          </button>
        )
      })}
      <p className="list-note">
        {formatNumber(settlements.length)} {settlements.length === 1 ? 'núcleo' : 'núcleos'} a ≤{' '}
        {formatNumber(nearby.radius_m / 1000)} km del frente activo, ≈{' '}
        {formatNumber(settlements.reduce((sum, s) => sum + (s.population ?? 0), 0))} hab. {nearby.attribution}
      </p>
    </>
  ) : (
    <p className="list-note">
      {!extra || !analysis.external_sources?.includes('settlements')
        ? 'Sin núcleos: el análisis no tiene permiso para los datos externos.'
        : extra.status === 'pending'
          ? 'Midiendo qué hay cerca del frente activo…'
          : `${extra.status === 'failed' ? 'Ha fallado' : 'No aplica'}: ${extra.reason ?? ''}`}
    </p>
  )

  const zoneList = (
    <>
      {zones.map((z, i) => (
        <button
          key={z.name}
          type="button"
          className="row zone"
          title={zoneRanges(z)}
          aria-pressed={pressed('zone', i)}
          onClick={() => onSelect({ kind: 'zone', index: i })}
        >
          <span className="name">
            {zoneName(z)}
            <small>
              {[
                z.namedAfter && `junto a ${z.namedAfter}`,
                z.burned && `${zoneValue(z.burned)}`,
                `fuego ${z.fire ? zoneValue(z.fire) : '—'}`,
                z.nearbyCount !== null && `${formatNumber(z.nearbyCount)} núcleos`,
              ]
                .filter(Boolean)
                .join(' · ')}
            </small>
          </span>
          <span className="go">IR ▸</span>
        </button>
      ))}
      <p className="list-note">
        {zones.length
          ? 'Una zona agrupa el fuego activo y lo quemado a ≤ 1,5 km. Al pulsar, la cámara va a ella y la orbita en 3D.'
          : 'Sin zonas: hacen falta la imagen situada en el mapa y un incendio.'}
      </p>
    </>
  )

  const roadList = roads ? (
    <>
      {roads.roads.map((r, i) => (
        <button
          key={`${r.ref ?? r.name}-${i}`}
          type="button"
          className="row road"
          aria-pressed={pressed('road', i)}
          onClick={() => onSelect({ kind: 'road', index: i })}
        >
          {r.ref ? <span className="shield">{r.ref}</span> : <span className="shield none">s/c</span>}
          <span className="name">
            {r.name ?? roadClassText(r)}
            {r.name && <small>{roadClassText(r)}</small>}
          </span>
          <span className="states">
            {r.states.includes('near_active_fire') && r.active_fire_distance_m !== null && (
              <span className="hot" title={roadStateText(r, 'near_active_fire')}>
                <i className="sw sw-near" aria-hidden />
                {distanceText(r.active_fire_distance_m)}
              </span>
            )}
            {r.states.includes('crosses_fire_perimeter') && (
              <span title={roadStateText(r, 'crosses_fire_perimeter')}>
                <i className="sw sw-cut" aria-hidden />
                {formatNumber(r.crossings)}
              </span>
            )}
            {r.states.includes('in_burned_area') && (
              <span title={roadStateText(r, 'in_burned_area')}>
                <i className="sw sw-road" aria-hidden />
                {kmRounded(r.burned_length_m)}
              </span>
            )}
          </span>
        </button>
      ))}
      <p className="list-note">
        Primero las que pasan junto al fuego activo (≤ {formatNumber(roads.near_active_fire_m)} m); después, por clase.
        «La corta el perímetro» dice dónde cruza la línea, no si está cerrada.
        {roads.unnamed ? ` Además, ${formatNumber(roads.unnamed.segments)} tramos sin código ni nombre.` : ''}{' '}
        {roads.attribution}.
      </p>
    </>
  ) : (
    <p className="list-note">
      {analysis.georeference
        ? 'Sin carreteras: no hay datos de carreteras para esta zona.'
        : 'Sin carreteras: hace falta la imagen situada en el mapa.'}
    </p>
  )

  // En un día anterior, las listas son las de la imagen: elegir algo vuelve a ella.
  const imageDate = analysis.acquisition_date?.value
  const pastNote = step?.kind === 'day' && (
    <p className="list-note past">
      Del {pairText(stepContext?.official ?? false)}
      {imageDate ? ` (${dayText(imageDate)})` : ''}. Elige uno para volver a él.
    </p>
  )

  return (
    <>
      <div className="tabs" role="tablist" aria-label="Zonas, núcleos y carreteras">
        {(['zones', 'settlements', 'roads'] as const).map((t, i) => (
          <button
            key={t}
            type="button"
            role="tab"
            aria-selected={tab === t}
            title={`${TAB_NAME[t]} (${i + 1})`}
            onClick={() => onTab(t)}
          >
            {TAB_NAME[t]}
            <span>{counts[t]}</span>
          </button>
        ))}
      </div>
      <div className="list" role="tabpanel">
        {pastNote}
        {tab === 'zones' ? zoneList : tab === 'roads' ? roadList : settlementList}
      </div>
    </>
  )
}
