import './panel.css'

import { type RefObject, useRef } from 'react'

import type { Analysis } from '@/api/types'
import type { Roads } from '@/capas'
import type { StepContext } from '@/shell/steps'
import type { FireZone } from '@/map/zones'
import { MeasuresList } from '@/measures/MeasuresList'
import { NewBurnedArea } from '@/measures/NewBurnedArea'

import { InputQuality } from './InputQuality'
import { type ListTab, Lists } from './Lists'
import { Messages } from './Messages'
import type { Selection } from './selection'
import type { SitrepContext } from './sitrep'
import { Situation } from './Situation'
import { Timings } from './Timings'
import type { SheetState } from './useSheet'
import { Warnings } from './Warnings'

/** El asa de la hoja del móvil: se arrastra o se toca. */
function SheetHandle({ sheet, column }: { sheet: SheetState; column: RefObject<HTMLElement | null> }) {
  const start = useRef<{ y: number; height: number; moved: boolean } | null>(null)
  return (
    <div
      className="sheet-handle"
      role="button"
      tabIndex={0}
      aria-label="Subir o bajar el panel"
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') sheet.release(column.current?.clientHeight ?? 0, false)
      }}
      onPointerDown={(e) => {
        start.current = { y: e.clientY, height: column.current?.clientHeight ?? 0, moved: false }
        e.currentTarget.setPointerCapture(e.pointerId)
      }}
      onPointerMove={(e) => {
        const s = start.current
        if (!s) return
        if (Math.abs(e.clientY - s.y) > 4) s.moved = true
        if (s.moved) sheet.drag(s.height + (s.y - e.clientY))
      }}
      onPointerUp={(e) => {
        const s = start.current
        start.current = null
        if (!s) return
        sheet.drag(null)
        sheet.release(s.height + (s.y - e.clientY), s.moved)
      }}
      onPointerCancel={() => {
        start.current = null
        sheet.drag(null)
      }}
    />
  )
}

interface ColumnProps {
  analysis: Analysis
  zones: FireZone[]
  underSmoke: boolean[]
  stalled: boolean
  tab: ListTab
  onTab: (tab: ListTab) => void
  selection: Selection | null
  onSelect: (selection: Selection) => void
  messagesOpen: boolean
  onMessages: () => void
  sitrepContext: Omit<SitrepContext, 'now'>
  onNotice: (text: string) => void
  /** En el móvil, la columna es la hoja de abajo. */
  sheet: SheetState
  /** El paso de la línea de tiempo, con lo precalculado del par. */
  stepContext?: StepContext
  /** Las carreteras afectadas precalculadas del par, o null. */
  roads?: Roads | null
}

/** La columna de la derecha de B (`#b-col`, `columnaB()` de la maqueta): la Situación (la del paso de la línea de
 *  tiempo), «Parte y comunicado» plegado, las medidas al detalle con los avisos, la ficha de la entrada y los tiempos,
 *  también plegados, y las pestañas Zonas · Núcleos · Carreteras. En el móvil es la hoja de abajo, con su asa. */
export function Column(props: ColumnProps) {
  const { analysis, zones, underSmoke, stalled, tab, onTab, selection, onSelect } = props
  const column = useRef<HTMLElement>(null)
  return (
    <aside
      ref={column}
      className={`column glass cut hud ${props.sheet.dragging ? 'dragging' : ''}`}
      aria-label="Situación, parte y listas"
    >
      <SheetHandle sheet={props.sheet} column={column} />
      <div className="column-scroll">
        <section className="section situation">
          <Situation analysis={analysis} underSmoke={underSmoke} stepContext={props.stepContext} zones={zones} />
        </section>
        <section className="section">
          <Messages
            analysis={analysis}
            open={props.messagesOpen}
            onToggle={props.onMessages}
            context={props.sitrepContext}
            onNotice={props.onNotice}
          />
        </section>
        <details className="more section">
          <summary>Medidas al detalle, avisos ({analysis.warnings.length}), ficha de la entrada y tiempos</summary>
          <div className="mt-3 flex flex-col gap-3">
            <MeasuresList layers={analysis.layers}>
              <NewBurnedArea analysis={analysis} stalled={stalled} />
            </MeasuresList>
            <Warnings warnings={analysis.warnings} layers={analysis.layers} smokeDirection={analysis.smoke_direction} />
            <InputQuality analysis={analysis} stalled={stalled} />
            <Timings timings={analysis.timings} />
          </div>
        </details>
        <section className="section pb-0">
          <Lists
            analysis={analysis}
            zones={zones}
            underSmoke={underSmoke}
            tab={tab}
            onTab={onTab}
            selection={selection}
            onSelect={onSelect}
            stepContext={props.stepContext}
            roads={props.roads}
          />
        </section>
        <p className="column-note">
          Informa; no recomienda medios. Distancias desde el frente activo: datos de la imagen, no predicciones.
        </p>
      </div>
    </aside>
  )
}
