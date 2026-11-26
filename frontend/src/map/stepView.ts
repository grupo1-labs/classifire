/** Lo que cambia en el mapa con el paso de la línea de tiempo (`ponPaso()` y `aplicaCapas()` de la maqueta del
 *  cliente final): qué capas se ven, sus filtros y el viento de esa hora. Puro: MapView lo aplica. */
import type { ExpressionSpecification, FilterSpecification } from 'maplibre-gl'

import type { PrecomputedLayers, WindGrid } from '@/capas'
import type { Step } from '@/shell/steps'

import type { LayerToggles } from './mapControls'

/** El paso, la prop `step` de MapView: el `Step` de la línea de tiempo de la pantalla, un día anterior del
 *  mismo incendio (`day`, AAAA-MM-DD), la imagen del par o unas horas modeladas desde ella. Sin línea de tiempo, la
 *  imagen. */
export type MapStep = Step

export const IMAGE_STEP: MapStep = { kind: 'image' }

/** Si el paso es el de la imagen o lo modelado desde ella: lo que se mide desde la imagen (las capas del par, los
 *  núcleos con su distancia, las carreteras) es suyo. Un día anterior tiene sus propias capas. */
export const fromImage = (step: MapStep) => step.kind !== 'day'

/** Las horas modeladas hasta el paso; 0 fuera de lo modelado. */
export const modelHours = (step: MapStep) => (step.kind === 'model' ? step.hours : 0)

/** El viento de la hora del paso: el del par (`viento.json`), el de cada hora modelada (el mismo que usa el modelo) o
 *  el del día anterior, a las 11 UTC. Null si el par no lo tiene. */
export function stepWind(step: MapStep, layers: PrecomputedLayers | null): WindGrid | null {
  if (!layers) return null
  if (step.kind === 'model') return layers.propagation?.wind[String(step.hours)] ?? null
  if (step.kind === 'day') return layers.timeline?.days.find((d) => d.date === step.day)?.wind ?? null
  return layers.wind
}

/** Lo encendido de las capas del par en el paso: en un día anterior, las que salen de la imagen se apagan (las pinta su
 *  día); los núcleos, las carreteras (tenues), el contexto, el viento y la cuadrícula siguen. Lo que la persona enciende
 *  en «Capas» no cambia: al volver a la imagen, vuelve todo. */
export function pairToggles(step: MapStep, shown: LayerToggles): LayerToggles {
  if (fromImage(step)) return shown
  return { ...shown, firePerimeter: false, burned: false, saved: false, fire: false, smoke: false, newArea: false, rings: false }
}

/** Las capas propias del paso: las del día anterior (su área quemada, su borde, su fuego activo con su frente y su
 *  humo, y el perímetro del par, discontinuo, de referencia) y las de lo modelado (las bandas de llegada y las
 *  isocronas con su hora). */
export interface StepLayers {
  dayBurned: boolean
  dayBorder: boolean
  dayFire: boolean
  daySmoke: boolean
  perimeterReference: boolean
  propagation: boolean
}

export function stepLayers(step: MapStep, shown: LayerToggles): StepLayers {
  const day = step.kind === 'day'
  return {
    dayBurned: day && shown.burned,
    dayBorder: day && (shown.firePerimeter || shown.burned),
    dayFire: day && shown.fire,
    daySmoke: day && shown.smoke,
    perimeterReference: day && shown.firePerimeter,
    propagation: step.kind === 'model',
  }
}

/** Las carreteras afectadas el día de la imagen, en un día anterior: de referencia, más tenues. */
export const roadOpacity = (step: MapStep) => (fromImage(step) ? 1 : 0.4)

/** Los filtros del paso: las líneas de su día (el borde de lo quemado y el frente activo) y, en lo modelado, las
 *  isocronas hasta su hora, con la de su hora más gruesa y rotulada. */
export function stepFilters(step: MapStep): {
  dayBorder: FilterSpecification
  dayFront: FilterSpecification
  isochrones: FilterSpecification
  isochroneLabels: FilterSpecification
  isochroneWidth: ExpressionSpecification
} {
  const day = step.kind === 'day' ? step.day : ''
  const hours = modelHours(step)
  const of = (kind: string): FilterSpecification => ['all', ['==', ['get', 'kind'], kind], ['==', ['get', 'date'], day]]
  return {
    dayBorder: of('perimeter'),
    dayFront: of('active_front'),
    isochrones: ['<=', ['get', 'hours'], hours],
    isochroneLabels: ['==', ['get', 'hours'], hours],
    isochroneWidth: ['case', ['==', ['get', 'hours'], hours], 3, 1.5],
  }
}

/** Los núcleos en el paso (`aplicaCapas()` de la maqueta). En lo modelado, los alcanzados hasta su hora (llegada de 0
 *  a esas horas; los que ya ardían no cuentan) llevan el rombo naranja y el rótulo con la hora de llegada, y van con los
 *  primeros rótulos; en un día anterior, solo el nombre: la distancia es desde el frente activo de la imagen. Las
 *  propiedades son las de `NearbyMarks`: `arrival` (minutos, −1 sin llegada), `label`, `name`, `arrivalLabel`,
 *  `diamond`, `candidate` y `rank`. */
export function settlementStyle(
  step: MapStep,
  firstLabels: number,
): {
  diamond: ExpressionSpecification
  label: ExpressionSpecification
  first: FilterSpecification
  rest: FilterSpecification
} {
  const minutes = modelHours(step) * 60
  const reached: ExpressionSpecification = ['all', ['>', ['get', 'arrival'], 0], ['<=', ['get', 'arrival'], minutes]]
  const rank: ExpressionSpecification = ['get', 'rank']
  const candidate: ExpressionSpecification = ['to-boolean', ['get', 'candidate']]
  return {
    diamond: ['case', reached, 'nearby-diamond-reached', ['get', 'diamond']],
    label: fromImage(step) ? ['case', reached, ['get', 'arrivalLabel'], ['get', 'label']] : ['get', 'name'],
    first: ['any', ['all', candidate, ['<', rank, firstLabels]], reached],
    rest: ['all', candidate, ['>=', rank, firstLabels], ['!', reached]],
  }
}
