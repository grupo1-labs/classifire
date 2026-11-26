import type { ContextKind, LayerKind } from '@/api/types'
import { levelLabel } from '@/measures/format'

import { CONTEXT_LABEL } from './context'
import { CONTEXT_PATTERN, type Hatch, HATCH_MAPPING } from './pattern'
import { DATA_COLOR, FILL_ALPHA, KIND_COLOR, KIND_LEVELS, type Rgb, zoneLook } from './styles'

interface SwatchProps {
  color: Rgb
  fill: 'solid' | 'hatch' | 'none'
  /** La opacidad del relleno, de 0 a 255, como en el mapa. */
  fillAlpha?: number
  hatch?: Hatch
  line: 'none' | 'solid' | 'dashed'
  /** En px. */
  lineWidth?: number
  /** Lo que dice al pasar por encima. */
  title: string
}

/** Una marca de muestra: un cuadrado con el relleno, la trama y la línea de una capa, como se pintan en el visor y en
 *  el mapa, no solo su color. Es decorativa: el
 *  nombre de la capa va al lado. */
export function Swatch({ color, fill, fillAlpha = FILL_ALPHA, hatch = 'hatch', line, lineWidth = 1, title }: SwatchProps) {
  const paint = `rgba(${color.join(', ')}, ${(fillAlpha / 255).toFixed(3)})`
  const { angle, strokeWidth, gap } = HATCH_MAPPING[hatch]
  const stripes = `repeating-linear-gradient(${angle}deg, ${paint} 0 ${strokeWidth}px, transparent ${strokeWidth}px ${strokeWidth + gap}px)`
  return (
    <span
      aria-hidden
      data-swatch-mark
      title={title}
      className="inline-block size-3 shrink-0 rounded-[2px]"
      style={{
        backgroundColor: fill === 'solid' ? paint : undefined,
        backgroundImage: fill === 'hatch' ? stripes : undefined,
        border: line === 'none' ? undefined : `${lineWidth}px ${line} rgb(${color.join(', ')})`,
      }}
    />
  )
}

/** La muestra de una capa del análisis: una marca por nivel, con la trama y el trazo de cada uno (R11: el color dice
 *  qué es; la trama, cuánto nos fiamos). */
export function LayerSwatch({ kind }: { kind: LayerKind }) {
  return (
    <span className="flex shrink-0 gap-0.5">
      {KIND_LEVELS[kind].map((level) => (
        <Swatch key={level} color={KIND_COLOR[kind]} {...zoneLook(kind, level)} title={levelLabel(kind, level)} />
      ))}
    </span>
  )
}

/** Lo claro de la ortofoto (`scripts/colores_de_fondo.py`), como los tejados: la cuadrícula casi negra de la ciudad va
 *  encima, que sobre el fondo oscuro de la leyenda no se vería. */
const ROOFS: Rgb = [182, 174, 154]

/** La muestra de una capa de contexto: su trama y su línea, como las pinta `contextLayers`. El agua, sus
 *  puntos; la ciudad, su cuadrícula sobre un tejado. */
export function ContextSwatch({ kind }: { kind: ContextKind }) {
  const color = `rgb(${DATA_COLOR[kind].join(', ')})`
  const pattern = CONTEXT_PATTERN[kind]
  let style
  if (pattern.type === 'dots') {
    const period = 2 * pattern.radius + pattern.gap
    style = {
      backgroundImage: `radial-gradient(${color} ${pattern.radius}px, transparent ${pattern.radius + 0.2}px)`,
      backgroundSize: `${period}px ${period}px`,
    }
  } else {
    // La cuadrícula de la ciudad: sus rayas a 0° y a 90°, horizontales y verticales.
    const line = (side: string) =>
      `linear-gradient(to ${side}, ${color} ${pattern.strokeWidth}px, transparent ${pattern.strokeWidth}px)`
    const period = pattern.strokeWidth + pattern.gap
    style = {
      backgroundColor: `rgb(${ROOFS.join(', ')})`,
      backgroundImage: `${line('right')}, ${line('bottom')}`,
      backgroundSize: `${period}px ${period}px`,
    }
  }
  return (
    <span
      aria-hidden
      data-swatch-mark
      title={CONTEXT_LABEL[kind].name}
      className="inline-block size-3 shrink-0 rounded-[2px]"
      style={{ ...style, border: `1px solid ${color}` }}
    />
  )
}
