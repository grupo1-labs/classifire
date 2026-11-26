import { useMemo, useState } from 'react'

import type { Analysis } from '@/api/types'
import { analysisGeoJson } from '@/map/geojson'

import { communique } from './communique'
import { sitrep, type SitrepContext } from './sitrep'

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

interface MessagesProps {
  analysis: Analysis
  /** Si está desplegado (tecla P): plegado por defecto (16 oct: «no debe ser algo principal»). */
  open: boolean
  onToggle: () => void
  /** Lo que el parte no saca del análisis, sin la hora de la emisión, que es la de cada vez que se pinta. */
  context: Omit<SitrepContext, 'now'>
  /** Avisa de lo que ha pasado («Parte copiado»). */
  onNotice: (text: string) => void
}

/** «Parte y comunicado» (`mensajes()` de la maqueta): plegado; dentro, el parte en formato SITREP y el comunicado, con
 *  «Copiar»; al lado, GeoJSON y KML para el SIG del puesto de mando. Informa; no recomienda medios. */
export function Messages({ analysis, open, onToggle, context, onNotice }: MessagesProps) {
  const [tab, setTab] = useState<'sitrep' | 'communique'>('sitrep')
  const report = useMemo(() => (open ? sitrep(analysis, { ...context, now: new Date() }) : ''), [analysis, context, open])
  const phrase = useMemo(() => communique(analysis, context.roads ?? null), [analysis, context.roads])
  const text = tab === 'sitrep' ? report : (phrase.text ?? phrase.note ?? '')

  function copy() {
    const done = () => onNotice(tab === 'sitrep' ? 'Parte copiado' : 'Comunicado copiado')
    navigator.clipboard?.writeText(text).then(done, () => onNotice('No se pudo copiar: selecciona el texto'))
  }

  function exportGeoJson() {
    try {
      const body = JSON.stringify(analysisGeoJson(analysis))
      download(`incendio-${analysis.id}.geojson`, new Blob([body], { type: 'application/geo+json' }))
    } catch (error) {
      onNotice(`No se puede exportar: ${error instanceof Error ? error.message : String(error)}`)
    }
  }

  return (
    <>
      <div className="section-head mb-0">
        <button type="button" className="fold caps" aria-expanded={open} onClick={onToggle} title="Parte y comunicado (P)">
          <span className="arrow" aria-hidden>
            ▶
          </span>
          Parte y comunicado
        </button>
        <div className="exports">
          <button
            type="button"
            className="btn"
            disabled={!analysis.georeference}
            title={
              analysis.georeference
                ? 'Las capas por nivel y sus trozos más grandes, en lon/lat, para el SIG del puesto de mando'
                : 'Sin situar en el mapa: no hay coordenadas que exportar'
            }
            onClick={exportGeoJson}
          >
            GeoJSON
          </button>
          <button type="button" className="btn" disabled title="Exportar en KML: no disponible">
            KML
          </button>
        </div>
      </div>
      {open && (
        <div>
          <div className="subtabs" role="tablist" aria-label="Parte y comunicado">
            <button type="button" role="tab" aria-selected={tab === 'sitrep'} onClick={() => setTab('sitrep')}>
              Parte · SITREP
            </button>
            <button type="button" role="tab" aria-selected={tab === 'communique'} onClick={() => setTab('communique')}>
              Comunicado
            </button>
          </div>
          {tab === 'sitrep' ? (
            <pre className="sitrep" data-sitrep>
              {report}
            </pre>
          ) : (
            <p className="phrase" data-communique>
              {text}
            </p>
          )}
          <div className="messages-actions">
            <button type="button" className="btn primary" onClick={copy}>
              Copiar {tab === 'sitrep' ? 'el parte' : 'el comunicado'}
            </button>
            <span className="tag draft">borrador automático</span>
          </div>
        </div>
      )}
    </>
  )
}
