import { useState } from 'react'

import type { Analysis } from '@/api/types'
import { Button } from '@/components/ui/button'

import { analysisGeoJson } from './geojson'

/** Ms que vive la URL del archivo: revocarla en el mismo turno que el clic puede cortar la descarga. */
const REVOKE_MS = 60_000

/** Descarga un archivo hecho en el navegador, sin pasar por la API: también en la web estática. */
function download(name: string, blob: Blob) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = name
  document.body.append(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), REVOKE_MS)
}

/** El botón que descarga el resultado en GeoJSON (`analysisGeoJson`), para abrirlo en un SIG, en la barra del mapa.
 *  Sin georreferencia, nada. Si el análisis no trae lo que la georreferencia garantiza, lo dice en vez de bajar un
 *  archivo a medias. */
export function ExportGeoJson({ analysis }: { analysis: Analysis }) {
  const [failure, setFailure] = useState<string | null>(null)
  if (!analysis.georeference) return null
  const save = () => {
    try {
      const text = JSON.stringify(analysisGeoJson(analysis))
      download(`incendio-${analysis.id}.geojson`, new Blob([text], { type: 'application/geo+json' }))
      setFailure(null)
    } catch (error) {
      setFailure(error instanceof Error ? error.message : String(error))
    }
  }
  return (
    <>
      <Button
        variant="outline"
        size="sm"
        title="Las capas por nivel y sus trozos más grandes, en lon/lat, para abrirlos en un SIG"
        onClick={save}
      >
        Descargar GeoJSON
      </Button>
      {failure && (
        <span role="alert" className="text-xs text-danger">
          No se puede exportar: {failure}
        </span>
      )}
    </>
  )
}
