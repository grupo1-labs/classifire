import { type CSSProperties, useLayoutEffect, useRef } from 'react'

import type { Propagation } from '@/capas'

import { dayText, modelTimeText, pairText, type Step, stepLabel } from './steps'
import type { TimelineControl } from './useTimeline'

interface TimelineProps {
  control: TimelineControl
  /** La fecha de la imagen (AAAA-MM-DD), o null. */
  imageDate: string | null
  /** Si el par es uno oficial del reto: su paso se llama «Par oficial». */
  official: boolean
}

/** La línea de tiempo del bloque de abajo (`#b-tiempo` y `pintaTiempo()` de la maqueta del cliente final): ▶ y
 *  los pasos, y debajo, en el ordenador, sus tramos (observado, el par y modelado). Lo modelado, en ámbar rayado. En el
 *  móvil, la fila de pasos se desplaza, con ▶ fijo y el paso elegido en medio. */
export function Timeline({ control, imageDate, official }: TimelineProps) {
  const { steps, index, playing } = control
  const row = useRef<HTMLDivElement>(null)
  const days = steps.filter((s) => s.kind === 'day').length
  const hours = steps.filter((s) => s.kind === 'model').length

  // El paso elegido, en medio de la fila (cuando se desplaza: en el móvil).
  useLayoutEffect(() => {
    const element = row.current
    const on = element?.querySelector<HTMLElement>('.tick[aria-pressed="true"]')
    if (element && on && element.scrollWidth > element.clientWidth)
      element.scrollLeft = Math.max(0, on.offsetLeft - (element.clientWidth - on.offsetWidth) / 2)
  }, [index])

  return (
    <section className="timeline glass hud" aria-label="Línea de tiempo">
      <div ref={row} className="timeline-row" style={{ '--steps': steps.length } as CSSProperties}>
        <button
          type="button"
          className="play"
          aria-label={playing ? 'Parar la línea de tiempo' : 'Reproducir la línea de tiempo'}
          title={playing ? 'Parar (espacio)' : 'Reproducir (espacio)'}
          onClick={control.toggle}
        >
          {playing ? '❚❚' : '▶'}
        </button>
        {steps.map((step, i) => (
          <button
            key={stepLabel(step, imageDate)}
            type="button"
            className={`tick ${step.kind}`}
            aria-pressed={i === index}
            onClick={() => control.go(i)}
          >
            {stepLabel(step, imageDate)}
          </button>
        ))}
      </div>
      <div
        className="timeline-spans"
        style={{ gridTemplateColumns: ['var(--play)', days && `${days}fr`, '1fr', hours && `${hours}fr`].filter(Boolean).join(' ') }}
        aria-hidden
      >
        <span />
        {days > 0 && <span className="observed">Observado · nuestro análisis de cada escena</span>}
        <span className="image">{pairText(official)}</span>
        {hours > 0 && (
          <span className="modeled">
            Modelado desde el {imageDate ? dayText(imageDate) : 'par'} · propagación potencial
          </span>
        )}
      </div>
    </section>
  )
}

interface StepNoteProps {
  step: Step
  propagation: Propagation | null
  official: boolean
  /** Abre la ficha del modelo: sus fuentes y el contraste con Copernicus EMS. */
  onSources: () => void
}

/** El rótulo del paso, bajo las fichas de estado (`#b-paso` de la maqueta): «Observado» en un día anterior, y
 *  «Modelado, no observado» en lo modelado, que no es un pronóstico. En el paso de la imagen no hay rótulo. */
export function StepNote({ step, propagation, official, onSources }: StepNoteProps) {
  if (step.kind === 'day')
    return (
      <div className="step-note observed glass" role="status">
        <b>Observado</b>
        Sentinel-2 del {dayText(step.day)} · nuestro análisis de esa escena
      </div>
    )
  if (step.kind !== 'model' || !propagation) return null
  const from = `el ${pairText(official)}`
  const fuel =
    propagation.fuel_source === 'worldcover'
      ? 'con el viento y la pendiente de ese día y el combustible de ESA WorldCover, con el que corre más,'
      : 'con el viento, la pendiente y el combustible de ese día'
  return (
    <div className="step-note modeled glass" role="status">
      <b>Modelado, no observado</b>
      <span className="long">
        Propagación potencial hasta +{step.hours} h desde {from} (
        {modelTimeText(propagation.start_utc, step.hours * 60, ' h. pen.')}): {fuel} y sin la extinción. No es un
        pronóstico.
      </span>
      <span className="short">
        +{step.hours} h desde {from} · no es un pronóstico
      </span>
      <button type="button" className="sources" onClick={onSources}>
        Fuentes y contraste ▸
      </button>
    </div>
  )
}
