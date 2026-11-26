import type { AnalysisLayer } from './analysisLayers'
import type { MultiPolygon } from './mapStyle'

// Las líneas del área quemada, las mismas que traza el Visor de la app (`burnedAreaLayers` de
// frontend/src/viewer/border.ts): el perímetro del incendio y los trozos sueltos, el nivel
// bajo. Las pinta `drawLayer` en la diapositiva del análisis y en la transición a la app.

export type Point = [number, number]

/** Lo que traza el área quemada: el perímetro del incendio y los trozos sueltos (el nivel bajo), como MultiPolygon. */
export function burnedAreaLines(layer: Pick<AnalysisLayer, 'contours' | 'fire_perimeter'>): {
  perimeter: MultiPolygon
  loosePieces: MultiPolygon
} {
  return {
    perimeter: layer.fire_perimeter?.pixel.coordinates ?? [],
    loosePieces: (layer.contours?.pixel.features ?? [])
      .filter((f) => f.properties.level === 'low')
      .flatMap((f) => f.geometry.coordinates),
  }
}
