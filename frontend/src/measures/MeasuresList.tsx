import { type ReactNode, useEffect, useState } from 'react'

import type { Intensity, Layer } from '@/api/types'
import { Card, CardTitle } from '@/components/ui/card'

import {
  cumulativeIntensityLabels,
  cumulativeLevelLabels,
  formatFirePerimeter,
  formatMeasure,
  formatNumber,
  KIND_LABEL,
  mostIntenseTitle,
} from './format'
import { INITIAL_NOTICE, nextHectaresNotice, NOTICE_MS } from './hectaresNotice'

/** Si se enseña ahora el aviso "Ahora en hectáreas reales". El componente se monta una vez por análisis. */
function useHectaresNotice(layers: Layer[]): boolean {
  const [tracked, setTracked] = useState({ layers: null as Layer[] | null, notice: INITIAL_NOTICE, showing: false })
  if (tracked.layers !== layers) {
    // Cada consulta trae capas nuevas: se mira durante el render, sin esperar a un efecto.
    const next = nextHectaresNotice(tracked.notice, layers)
    setTracked({ layers, notice: next.state, showing: tracked.showing || next.show })
  }
  useEffect(() => {
    if (!tracked.showing) return
    const timer = setTimeout(() => setTracked((t) => ({ ...t, showing: false })), NOTICE_MS)
    return () => clearTimeout(timer)
  }, [tracked.showing])
  return tracked.showing
}

/** La intensidad relativa del fuego (R03): el área acumulada de cada clase y los trozos más intensos. Sin clases,
 *  por qué, y los trozos solo por tamaño. Sin fuego no hay nada que ordenar: no se enseña. */
function IntensityMeasures({ intensity }: { intensity: Intensity }) {
  if (intensity.most_intense.length === 0) return null
  const labels = cumulativeIntensityLabels(intensity.by_class.map((item) => item.intensity))
  const title = mostIntenseTitle(intensity.most_intense.length, intensity.reason !== null)
  return (
    <div className="mt-2 flex flex-col gap-1">
      <h4 className="font-medium">Intensidad relativa</h4>
      {intensity.reason ? (
        <p className="text-muted-foreground">{intensity.reason}</p>
      ) : (
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5">
          {/* Como los niveles, el área de una clase cuenta también las más intensas. */}
          {intensity.by_class.map((item, i) => (
            <div key={item.intensity} className="contents">
              <dt className="pl-3 text-muted-foreground">{i === 0 ? `intensidad ${labels[i]}` : labels[i]}</dt>
              <dd>{formatMeasure(item.area)}</dd>
            </div>
          ))}
        </dl>
      )}
      <p className="text-muted-foreground">{title}</p>
      <ol aria-label={title} className="list-decimal pl-8">
        {intensity.most_intense.map((piece, i) => (
          <li key={i}>
            {piece.high_pixels === null
              ? formatMeasure(piece.area)
              : `${formatNumber(piece.high_pixels)} px de intensidad alta · ${formatMeasure(piece.area)}`}
          </li>
        ))}
      </ol>
      <p className="text-xs text-muted-foreground">Ordena el fuego de la imagen: no es temperatura ni potencia.</p>
    </div>
  )
}

/** Medidas de cada capa con su unidad, su horquilla o su cota, y el área acumulada por nivel. Después, las de los
 *  extras que se le pasen (`children`, p. ej. el área nueva), antes de la nota de la horquilla. */
export function MeasuresList({ layers, children }: { layers: Layer[]; children?: ReactNode }) {
  const hectaresArrived = useHectaresNotice(layers)
  return (
    <Card>
      <CardTitle>Medidas</CardTitle>
      <div className="flex flex-col gap-3 text-sm">
        {hectaresArrived && (
          <p role="status" className="rounded-md bg-muted px-2 py-1 font-medium">
            Ahora en hectáreas reales
          </p>
        )}
        {layers.map((layer) => (
          <div key={layer.id}>
            <h3 className="font-medium">{KIND_LABEL[layer.kind]}</h3>
            {layer.measures ? (
              <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5">
                <dt className="text-muted-foreground">Área</dt>
                <dd>{formatMeasure(layer.measures.area)}</dd>
                {/* El área de un nivel cuenta también los más seguros: la del último es la de arriba. El humo no
                    tiene niveles: su área ya es la de la zona potencialmente oculta. */}
                {layer.kind !== 'smoke' &&
                  layer.measures.by_level.map((item, i, levels) => (
                    <div key={item.level} className="contents">
                      <dt className="pl-3 text-muted-foreground">
                        {cumulativeLevelLabels(layer.kind, levels.map((l) => l.level))[i]}
                      </dt>
                      <dd>{formatMeasure(item.area)}</dd>
                    </div>
                  ))}
                {/* El área quemada da la línea del comunicado, el perímetro del incendio, y no todo su borde: dos
                    perímetros confunden. Un análisis anterior al contrato 1.8.0 no la trae y da el de siempre. */}
                {layer.fire_perimeter ? (
                  <>
                    <dt className="text-muted-foreground">Perímetro del incendio</dt>
                    <dd>{formatFirePerimeter(layer.fire_perimeter)}</dd>
                    <dt className="pl-3 text-muted-foreground">quemado fuera de la línea</dt>
                    <dd>{formatMeasure(layer.fire_perimeter.outside)}</dd>
                  </>
                ) : (
                  <>
                    <dt className="text-muted-foreground">Perímetro</dt>
                    <dd>{formatMeasure(layer.measures.perimeter)}</dd>
                  </>
                )}
                <dt className="text-muted-foreground">Trozos</dt>
                <dd>{formatNumber(layer.measures.component_count)}</dd>
              </dl>
            ) : (
              <p className="text-muted-foreground">No aplica: {layer.reason}</p>
            )}
            {layer.intensity && <IntensityMeasures intensity={layer.intensity} />}
          </div>
        ))}
        {children}
        <p className="text-xs text-muted-foreground">
          Entre paréntesis, la cifra con el borde o la línea 1 px hacia dentro y hacia fuera: sensibilidad al borde, no
          un intervalo de confianza.
        </p>
      </div>
    </Card>
  )
}
