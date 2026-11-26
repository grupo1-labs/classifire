import { useEffect, useState } from 'react'

import type { Analysis } from '@/api/types'
import { okLayer } from '@/data/layers'
import { formatNumber } from '@/measures/format'
import { EXTRA_LABEL } from '@/panel/extraText'

import { dtg } from './coordinates'
import { imageAge, imageTime, type ImageTimeText } from './imageTime'

/** Cada cuánto se vuelve a mirar el reloj: la edad va al minuto. */
const TICK_MS = 15_000
const DAY_MS = 86_400_000

function useNow(): Date {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), TICK_MS)
    return () => clearInterval(timer)
  }, [])
  return now
}

/** «hace 81 d» desde dos días; antes, «hace 2 h 40 min». Null sin hora o si el reloj va antes que la imagen. */
function shortAge(when: ImageTimeText, now: Date): string | null {
  if (when.instant !== null && now.getTime() - when.instant >= 2 * DAY_MS)
    return `hace ${Math.floor((now.getTime() - when.instant) / DAY_MS)} d`
  return imageAge(when, now)
}

/** El nivel de proceso de la imagen, si lo dice el nombre de sus archivos (Copernicus Browser pone «L2A» o «L1C»). */
function sensor(analysis: Analysis): string {
  const names = `${analysis.source.true_color_name ?? ''} ${analysis.source.swir_name ?? ''}`
  const level = /L2A/i.test(names) ? ' L2A' : /L1C/i.test(names) ? ' L1C' : ''
  return `Sentinel-2${level}`
}

/** Si la imagen está situada en el mapa, cómo; si no, por qué. */
function situated(analysis: Analysis, stalled: boolean) {
  const geo = analysis.georeference
  const registration = analysis.extras.find((e) => e.name === 'registration')
  if (geo?.source === 'registration' && geo.residual_m != null)
    return (
      <span className="chip glass" title={`Situado por registro con ${geo.reference_scene ?? 'la biblioteca'}`}>
        <i className="ok" />
        Situado · ±{formatNumber(Math.round(geo.residual_m))} m{' '}
        {geo.inliers != null && <small>{formatNumber(geo.inliers)} puntos</small>}
      </span>
    )
  if (geo)
    return (
      <span className="chip glass">
        <i className="ok" />
        Situado <small>{geo.source === 'file' ? 'coordenadas del archivo' : 'coordenadas declaradas'}</small>
      </span>
    )
  if (registration?.status === 'pending')
    return (
      <span className="chip glass">
        <i className="accent" />
        {stalled ? 'Situar en el mapa: sin respuesta' : 'Situando en el mapa…'}
      </span>
    )
  const why = registration?.reason ?? 'sin datos externos: se analiza como escenario 1'
  return (
    <span className="chip glass" title={`Sin situar en el mapa: ${why}`}>
      <i className="off" />
      Sin situar <small className="max-w-[420px] truncate normal-case">{why}</small>
    </span>
  )
}

/** Las fichas de estado de B (`#b-chips`): la imagen en grupo fecha-hora con su fecha y hora peninsular, su edad, si
 *  está situada y cuánto, el sensor y la escala, el aviso del humo, y los extras que aún llegan. Es lo que responde a
 *  «¿de cuándo es y cuánto me fío?». */
export function Chips({ analysis, stalled = false }: { analysis: Analysis; stalled?: boolean }) {
  const now = useNow()
  const when = imageTime(analysis)
  const age = when && shortAge(when, now)
  const smoke = okLayer(analysis, 'smoke')?.measures?.area
  const pending = analysis.extras.filter((e) => e.status === 'pending' && e.name !== 'registration')
  return (
    <div className="chips">
      <span className="chip glass" title={when?.origin}>
        <i className="accent" />
        {when?.instant != null ? (
          <>
            <span>Imagen {dtg(new Date(when.instant))}</span>{' '}
            <small className="long">
              {when.day} · {when.clock} h. pen.
            </small>
          </>
        ) : (
          <span>Imagen · {when?.day ?? 'fecha desconocida'}</span>
        )}
      </span>
      {age && (
        <span className="chip glass">
          <i className="warn" />
          <b>{age}</b>
        </span>
      )}
      {situated(analysis, stalled)}
      <span className="chip glass">
        {sensor(analysis)}{' '}
        <small>{analysis.scale_m ? `${formatNumber(analysis.scale_m, 2)} m/px` : 'sin escala'}</small>
      </span>
      {smoke && smoke.value > 0 && (
        <span className="chip glass" title="Bajo el humo, la imagen no ve el suelo: puede haber área quemada debajo">
          <i className="warn" />
          Humo: la cifra puede quedarse corta
        </span>
      )}
      {pending.map((extra) => (
        <span key={extra.name} className="chip glass">
          <i className="accent" />
          {stalled
            ? `${EXTRA_LABEL[extra.name]?.name ?? extra.name}: sin respuesta`
            : (EXTRA_LABEL[extra.name]?.pending ?? `${extra.name}…`)}
        </span>
      ))}
    </div>
  )
}
