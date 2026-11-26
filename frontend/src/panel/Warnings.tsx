import type { Layer, SmokeDirection } from '@/api/types'
import { Card, CardTitle } from '@/components/ui/card'
import { KIND_LABEL } from '@/measures/format'
import { smokeDirectionText } from '@/viewer/smokeDirection'

interface WarningsProps {
  warnings: string[]
  layers?: Layer[]
  /** `analysis.smoke_direction`. Sin el campo (un análisis 1.0.0), no se dice nada de la dirección. */
  smokeDirection?: SmokeDirection | null
}

/** Avisos del análisis y de cada capa: cuánto podemos fiarnos de cada cifra. Encima, la dirección del humo en
 *  palabras; si es nula, el porqué es uno de los avisos de la capa de humo. */
export function Warnings({ warnings, layers = [], smokeDirection }: WarningsProps) {
  const all = [
    ...warnings.map((text) => ({ key: text, text })),
    ...layers.flatMap((layer) =>
      layer.warnings.map((text) => ({ key: `${layer.id}:${text}`, text: `${KIND_LABEL[layer.kind]}: ${text}` })),
    ),
  ]
  return (
    <Card>
      <CardTitle>Avisos</CardTitle>
      {smokeDirection !== undefined && <p className="mb-2 text-sm">{smokeDirectionText(smokeDirection)}</p>}
      {all.length === 0 ? (
        <p className="text-sm text-muted-foreground">Sin avisos.</p>
      ) : (
        <ul className="flex flex-col gap-1.5 text-sm">
          {all.map((w) => (
            <li key={w.key} className="flex gap-2">
              <span className="text-warning" aria-hidden>
                ⚠
              </span>
              <span>{w.text}</span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
