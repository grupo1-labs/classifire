import { useSyncExternalStore } from 'react'

import type { Analysis } from '@/api/types'
import type { AffectedRoad, Propagation } from '@/capas'
import type { ZoneCamera } from '@/map/camera'
import type { FireZone } from '@/map/zones'
import { formatMeasure, formatNumber } from '@/measures/format'
import { latLonText, mgrsText, utmText } from '@/shell/coordinates'
import { modelTimeText, pairText } from '@/shell/steps'

import { roadClassText } from './roads'
import type { Selection } from './selection'
import { bearingText, distanceText, kmRounded } from './settlements'
import { zoneName } from './zoneText'

/** La rosa de la ficha de un núcleo: el frente activo en el centro y el núcleo en su rumbo, con el norte arriba. */
function Rose({ degrees, inside }: { degrees: number; inside: boolean }) {
  const a = ((degrees - 90) * Math.PI) / 180
  const [x, y] = [42 + Math.cos(a) * 28, 42 + Math.sin(a) * 28]
  return (
    <svg className="rose" viewBox="0 0 84 84" role="img" aria-label={inside ? 'Dentro del área quemada' : `Rumbo ${Math.round(degrees)}°`}>
      <circle cx="42" cy="42" r="34" fill="none" stroke="rgb(232 234 236 / 0.18)" />
      <circle cx="42" cy="42" r="20" fill="none" stroke="rgb(232 234 236 / 0.08)" />
      {[0, 45, 90, 135, 180, 225, 270, 315].map((g) => {
        const b = ((g - 90) * Math.PI) / 180
        return (
          <line
            key={g}
            x1={42 + Math.cos(b) * 31}
            y1={42 + Math.sin(b) * 31}
            x2={42 + Math.cos(b) * 34}
            y2={42 + Math.sin(b) * 34}
            stroke="rgb(232 234 236 / 0.4)"
          />
        )
      })}
      <text x="42" y="6.5" fill="#9ca5ae" fontSize="8" textAnchor="middle" fontFamily="IBM Plex Mono">
        N
      </text>
      <circle cx="42" cy="42" r="3.5" fill="rgb(255 170 0)" />
      {!inside && (
        <>
          <line x1="42" y1="42" x2={x} y2={y} stroke="#2fc4cf" strokeWidth="1.5" strokeDasharray="3 2" />
          <rect x={x - 4} y={y - 4} width="8" height="8" fill="#fff" transform={`rotate(45 ${x} ${y})`} />
        </>
      )}
    </svg>
  )
}

interface InspectorProps {
  analysis: Analysis
  zones: FireZone[]
  underSmoke: boolean[]
  selection: Selection
  camera: ZoneCamera
  /** Las carreteras afectadas precalculadas del par, en el orden de su lista. */
  roads?: AffectedRoad[]
  /** Vuelve a ir a lo elegido. */
  onCenter: () => void
  onClose: () => void
  onNotice: (text: string) => void
}

function Head({ kind, title, detail, onClose }: { kind: React.ReactNode; title: React.ReactNode; detail: string | null; onClose: () => void }) {
  return (
    <div className="inspector-head">
      <div>
        <p className="caps">{kind}</p>
        <h2>
          {title}
          {detail && <small>{detail}</small>}
        </h2>
      </div>
      <button type="button" className="icon-btn" aria-label="Cerrar la ficha" title="Cerrar (Esc)" onClick={onClose}>
        ✕
      </button>
    </div>
  )
}

/** La ficha de lo elegido (`pintaInspector()` de la maqueta), arriba a la derecha del mapa, junto a la columna: el
 *  núcleo (distancia con su horquilla, rumbo con su rosa, si está bajo el humo, MGRS, lat/lon y UTM), la zona (con
 *  Orbitar / Detener, la cámara de las zonas) o la carretera (sus estados). */
export function Inspector(props: InspectorProps) {
  const { analysis, zones, underSmoke, selection, camera, roads = [], onCenter, onClose, onNotice } = props
  const { motion } = useSyncExternalStore(camera.subscribe, camera.getState)
  if (selection.kind === 'settlement') {
    const s = analysis.nearby?.settlements[selection.index]
    if (!s) return null
    const [lon, lat] = s.lonlat
    const [low, high] = s.distance.range ?? [s.distance.value, s.distance.value]
    const coordinates = `${mgrsText(lon, lat)} · ${latLonText(lon, lat)}`
    return (
      <section className="inspector glass cut hud" aria-label={`Ficha de ${s.name}`}>
        <Head
          kind={
            <>
              Núcleo de población
              {s.in_burned_area && (
                <>
                  {' · '}
                  <span className="text-(--data-burned)">dentro del área quemada</span>
                </>
              )}
            </>
          }
          title={s.name}
          detail={s.population == null ? null : `${formatNumber(s.population)} hab · INE ${s.population_year ?? ''}`.trim()}
          onClose={onClose}
        />
        <div className="inspector-body">
          <dl>
            <dt>Distancia</dt>
            <dd>
              {s.in_burned_area ? (
                'dentro'
              ) : (
                <>
                  {distanceText(s.distance.value)}{' '}
                  <span className="text-muted-foreground">
                    ({distanceText(low)}–{distanceText(high)})
                  </span>
                </>
              )}
            </dd>
            <dt>Rumbo</dt>
            <dd>{s.in_burned_area ? '—' : bearingText(s.bearing_deg)}</dd>
            {underSmoke[selection.index] && (
              <>
                <dt>Humo</dt>
                <dd className="text">bajo el humo de la imagen: el True Color no ve el suelo</dd>
              </>
            )}
            <dt>MGRS</dt>
            <dd>{mgrsText(lon, lat)}</dd>
            <dt>Lat · lon</dt>
            <dd className="whitespace-pre">{latLonText(lon, lat)}</dd>
            <dt>UTM</dt>
            <dd>{utmText(lon, lat)}</dd>
          </dl>
          <Rose degrees={s.bearing_deg} inside={s.in_burned_area} />
        </div>
        <div className="inspector-actions">
          <button type="button" className="btn" onClick={onCenter}>
            Centrar
          </button>
          <button
            type="button"
            className="btn"
            onClick={() =>
              navigator.clipboard
                ?.writeText(coordinates)
                .then(() => onNotice('Coordenadas copiadas'), () => onNotice(coordinates))
            }
          >
            Copiar coordenadas
          </button>
        </div>
      </section>
    )
  }
  if (selection.kind === 'zone') {
    const z = zones[selection.index]
    if (!z) return null
    const [lon, lat] = z.center
    const radius = formatNumber((analysis.nearby?.radius_m ?? 10_000) / 1000)
    const orbiting = motion !== 'still'
    return (
      <section className="inspector glass cut hud" aria-label={`Ficha de ${zoneName(z)}`}>
        <Head kind="Zona del incendio" title={zoneName(z)} detail={z.namedAfter && `junto a ${z.namedAfter}`} onClose={onClose} />
        <div className="inspector-body single">
          <dl>
            <dt>Quemado</dt>
            <dd>{z.burned ? formatMeasure(z.burned) : '—'}</dd>
            <dt>Fuego activo</dt>
            <dd>{z.fire ? formatMeasure(z.fire) : '—'}</dd>
            {z.nearbyCount !== null && (
              <>
                <dt>Núcleos</dt>
                <dd>
                  {formatNumber(z.nearbyCount)} a ≤ {radius} km de su frente
                </dd>
              </>
            )}
            <dt>MGRS</dt>
            <dd>{mgrsText(lon, lat)}</dd>
            <dt>Lat · lon</dt>
            <dd className="whitespace-pre">{latLonText(lon, lat)}</dd>
          </dl>
        </div>
        <div className="inspector-actions">
          {camera.reducedMotion() ? (
            <span className="text-[12px] text-muted-foreground">Sin órbita: movimiento reducido</span>
          ) : (
            <button
              type="button"
              className="btn primary"
              onClick={() => (orbiting ? camera.stop() : camera.orbit())}
            >
              {orbiting ? 'Detener la órbita' : 'Orbitar'}
            </button>
          )}
          <button type="button" className="btn" onClick={onCenter}>
            Volver a encuadrar
          </button>
        </div>
      </section>
    )
  }
  if (selection.kind === 'road') {
    const r = roads[selection.index]
    if (!r) return null
    const near = r.states.includes('near_active_fire')
    const fire = r.active_fire_distance_m === null ? '—' : `a ${distanceText(r.active_fire_distance_m)}`
    return (
      <section className="inspector glass cut hud" aria-label={`Ficha de ${r.ref ?? r.name ?? 'la carretera'}`}>
        <Head
          kind={`Carretera afectada · ${roadClassText(r)}`}
          title={
            <>
              {r.ref && <span className="shield">{r.ref}</span>}
              {r.name ?? ''}
            </>
          }
          detail={null}
          onClose={onClose}
        />
        <div className="inspector-body single">
          <dl>
            <dt>Fuego activo</dt>
            <dd className={near ? 'hot' : undefined}>{fire}</dd>
            <dt>Perímetro</dt>
            <dd>
              {r.states.includes('crosses_fire_perimeter')
                ? `lo cruza ${r.crossings === 1 ? 'una vez' : `${formatNumber(r.crossings)} veces`}`
                : 'no lo cruza'}
            </dd>
            <dt>Quemado</dt>
            <dd>
              {r.states.includes('in_burned_area') ? `${kmRounded(r.burned_length_m)} dentro del área quemada` : '—'}
            </dd>
            <dt>Fuente</dt>
            <dd>OpenStreetMap · {r.ref ?? 'sin código'}</dd>
          </dl>
        </div>
        <p className="inspector-note">
          La imagen no sabe si está cerrada al tráfico: eso lo deciden los servicios de emergencia.
        </p>
        <div className="inspector-actions">
          <button type="button" className="btn" onClick={onCenter}>
            Centrar
          </button>
        </div>
      </section>
    )
  }
  return null
}

const twoDecimals = new Intl.NumberFormat('es-ES', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const percent = (share: number) => `${formatNumber(Math.round(share * 100))} %`
const startDay = new Intl.DateTimeFormat('es-ES', {
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
  timeZone: 'Europe/Madrid',
})
/** «26.07.2026», como en el resto de la pantalla; «—» sin una fecha válida. */
const dayWithDots = (iso: string) => {
  const at = Date.parse(iso)
  return Number.isNaN(at) ? '—' : startDay.format(at).replaceAll('/', '.')
}

interface ModelCardProps {
  propagation: Propagation
  /** Si el par es uno oficial del reto. */
  official: boolean
  onClose: () => void
}

/** La ficha del modelo, en el sitio de la ficha de lo elegido: de dónde sale la propagación potencial (el modelo
 *  de R04, `wildfire.spread`, precalculado por scripts/precalcular_capas_web.py), con qué combustible y cuánto se parece a lo que ardió. Es el
 *  único sitio del contraste con Copernicus EMS del día siguiente: va solo donde se explican las
 *  fuentes. */
export function ModelCard({ propagation, official, onClose }: ModelCardProps) {
  const { k, ems_contrast: contrast } = propagation
  // El precálculo contrasta con EMS lo modelado hasta la última hora (`HORAS_MODELO[-1]` de precalcular_capas_web.py).
  const last = propagation.hours[propagation.hours.length - 1]
  return (
    <section className="inspector glass cut hud" aria-label="Ficha del modelo">
      <Head
        kind="Propagación potencial · modelo"
        title="Modelo de propagación"
        detail={`desde el ${pairText(official)}`}
        onClose={onClose}
      />
      <div className="inspector-body single">
        <dl>
          <dt>Desde</dt>
          <dd>
            {dayWithDots(propagation.start_utc)} · {modelTimeText(propagation.start_utc, 0, ' h. pen.')}
          </dd>
          <dt>Horas</dt>
          <dd>{propagation.hours.map((h) => `+${h}`).join(' · ')} h</dd>
          <dt>Sensibilidad (k)</dt>
          <dd>
            {twoDecimals.format(k.central)} ({twoDecimals.format(k.low)}–{twoDecimals.format(k.high)})
          </dd>
          <dt>Combustible</dt>
          <dd className="text">
            {propagation.fuel_source === 'worldcover'
              ? 'ESA WorldCover (cobertura del suelo): el fuego corre más'
              : 'Mapa Forestal de España (MITECO)'}
          </dd>
          <dt>Frente a EMS</dt>
          <dd className="text">
            {contrast
              ? `del día siguiente, en la caja de su delineación: de lo que ardió (${formatNumber(Math.round(contrast.ems_new_ha))} ha), el ${percent(contrast.recall)} cae dentro de lo modelado a +${last} h; de lo modelado (${formatNumber(Math.round(contrast.model_ha))} ha), ardió el ${percent(contrast.precision)}. Jaccard ${twoDecimals.format(contrast.jaccard)} · ${contrast.products.join(', ')}`
              : 'Copernicus EMS no delineó el día siguiente: no hay con qué contrastarlo'}
          </dd>
          {propagation.reaches_edge && (
            <>
              <dt>Borde</dt>
              <dd className="text">llega al borde de la zona de datos y se corta</dd>
            </>
          )}
        </dl>
      </div>
      <p className="inspector-note">
        Con el viento, la pendiente y el combustible de ese día y sin la extinción: no es un pronóstico.{' '}
        {/* La atribución llega de los datos con «(plan B de R04)», que no es para el cliente final. */}
        {propagation.attribution.replace(' (plan B de R04)', '')}.
      </p>
    </section>
  )
}
