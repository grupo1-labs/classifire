import { type DragEvent, type FormEvent, useEffect, useRef, useState } from 'react'

import { createAnalysis, createBandsAnalysis, isAbort } from '@/api/client'
import { Switch } from '@/components/ui/switch'
import { EXTERNAL_SOURCES } from '@/data/analysisId'
import { entryUrl, findOfficial, type GalleryEntry } from '@/gallery/entries'

import { assignUpload, type Upload } from './assign'
import { dateFromNames, declaredFields, declaredFrom, type Declared, findPrecomputed } from './external'
import { parseScale } from './scale'

interface UploadFormProps {
  /** Abre un análisis por su URL (en directo o precalculado). */
  onOpen: (url: string) => void
  /** Resultados precalculados, para el plan B y para las opciones del par oficial principal. */
  gallery: GalleryEntry[]
  /** Los archivos soltados en cualquier sitio de la app: `seq` cuenta las veces, y con cada una se ponen. */
  dropped?: { files: File[]; seq: number }
}

/** La miniatura de un archivo del par, con su rótulo. */
function Slot({ file, label }: { file?: File; label: string }) {
  const [src, setSrc] = useState<string | null>(null)
  useEffect(() => {
    if (!file) return
    const url = URL.createObjectURL(file)
    setSrc(url)
    return () => {
      URL.revokeObjectURL(url)
      setSrc(null)
    }
  }, [file])
  return (
    <figure className="slot">
      <div>{file && src ? <img src={src} alt={`${label}: ${file.name}`} /> : '—'}</div>
      <p>
        {label}
        <small title={file?.name}>{file ? file.name : 'sin elegir'}</small>
      </p>
    </figure>
  )
}

/** «26.07.2026». */
const day = (date: string | null | undefined) => (date ? date.split('-').reverse().join('.') : '')

/** Analizar un par (la columna derecha de «Abrir un resultado o analizar un par»): soltar o elegir la True Color
 *  y la SWIR, sus miniaturas, intercambiarlas, el par oficial reconocido por su huella con sus opciones ya puestas, las
 *  opciones plegadas, «Analizar» y el plan B, que abre su resultado precalculado si algo falla. También las bandas en
 *  bruto (escenario 3), sin plan B: no hay precalculado de unas bandas subidas. Sin progreso inventado: «Analizando…»
 *  mientras la API hace el resultado básico; los extras llegan después, en las fichas de estado. */
export function UploadForm({ onOpen, gallery, dropped }: UploadFormProps) {
  const [upload, setUpload] = useState<Upload>({})
  const [dragging, setDragging] = useState(false)
  // Lo que el ponente ha cambiado a mano. Lo demás son las opciones del par oficial reconocido o del principal (o las
  // de por defecto) y la fecha del nombre de los archivos.
  const [edited, setEdited] = useState<Partial<Declared>>({})
  /** El resultado precalculado de este par, si lo hay: el par oficial reconocido por su huella. */
  const [recognized, setRecognized] = useState<{ pair: Upload; entry: GalleryEntry | null } | null>(null)
  const { trueColor, swir, bands } = upload
  const known = recognized?.pair === upload ? recognized.entry : null
  const official = known ?? findOfficial(gallery)
  const nameDate = dateFromNames([trueColor, swir, ...(bands ?? [])].flatMap((file) => (file ? [file.name] : [])))
  const declared: Declared = { ...declaredFrom(official), date: nameDate || (known?.options?.date ?? ''), ...edited }
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  /** El análisis en directo en curso: el plan B lo cancela para que su respuesta ya no cambie la vista. */
  const live = useRef<AbortController | null>(null)
  const ready = Boolean((trueColor && swir) || bands?.length)

  function update(patch: Partial<Declared>) {
    setEdited((current) => ({ ...current, ...patch }))
  }

  function addFiles(files: File[], replace = false) {
    if (!files.length) return
    setUpload((current) => assignUpload(files, replace ? {} : current))
    // La fecha es de las imágenes: con otras, vuelve a ser la de su nombre.
    setEdited((current) => {
      const next = { ...current }
      delete next.date
      return next
    })
  }

  // Lo soltado en cualquier sitio de la app llega aquí: es otro par.
  const [droppedSeen, setDroppedSeen] = useState(0)
  if (dropped && dropped.seq !== droppedSeen) {
    setDroppedSeen(dropped.seq)
    addFiles(dropped.files, true)
  }

  // Reconoce el par por su huella, la del plan B: así sabe sus opciones antes de analizarlo.
  useEffect(() => {
    if (!trueColor || !swir) return
    let cancelled = false
    const pair = upload
    Promise.all([trueColor.arrayBuffer(), swir.arrayBuffer()])
      .then(([tc, sw]) => findPrecomputed(gallery, tc, sw))
      .then(
        (entry) => !cancelled && setRecognized({ pair, entry: entry ?? null }),
        () => !cancelled && setRecognized({ pair, entry: null }),
      )
    return () => {
      cancelled = true
    }
  }, [upload, trueColor, swir, gallery])

  function drop(event: DragEvent) {
    event.preventDefault()
    event.stopPropagation()
    setDragging(false)
    addFiles(Array.from(event.dataTransfer.files))
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!ready) return
    const scale = parseScale(declared.scaleText)
    if (scale.error) {
      setError(scale.error)
      return
    }
    const controller = new AbortController()
    live.current = controller
    setBusy(true)
    setError(null)
    try {
      const fields = declaredFields(declared)
      const loaded =
        trueColor && swir
          ? await createAnalysis(trueColor, swir, scale.value, fields, controller.signal)
          : await createBandsAnalysis(bands ?? [], scale.value, fields, controller.signal)
      onOpen(loaded.url)
    } catch (e) {
      if (!isAbort(e)) setError(e instanceof Error ? e.message : String(e))
    } finally {
      if (live.current === controller) {
        live.current = null
        setBusy(false)
      }
    }
  }

  async function planB() {
    if (!trueColor || !swir) return
    // Lo que responda el análisis en directo ya no cambia la vista ni pinta un error.
    live.current?.abort()
    live.current = null
    setBusy(false)
    try {
      const [tc, sw] = [await trueColor.arrayBuffer(), await swir.arrayBuffer()]
      const entry = await findPrecomputed(gallery, tc, sw)
      if (entry) {
        setError(null)
        onOpen(entryUrl(entry))
      } else {
        setError('No hay ningún análisis de este par. Abre uno de la lista.')
      }
    } catch {
      // crypto.subtle solo existe en localhost o https.
      setError('No se pudo calcular la huella del par en este navegador. Abre uno de la lista.')
    }
  }

  const pairChecked = Boolean(trueColor && swir && recognized?.pair === upload)
  return (
    <form onSubmit={submit}>
      <label
        className={`drop-zone ${dragging ? 'over' : ''}`}
        onDragOver={(e) => {
          e.preventDefault()
          e.stopPropagation()
          setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={drop}
      >
        <b>Suelta aquí la True Color y la SWIR</b>
        <span>o pulsa para elegir las dos · JPEG, PNG, GeoTIFF o las bandas en bruto (un TIFF o JP2 por banda)</span>
        <input
          type="file"
          accept="image/*,.tif,.tiff,.jp2"
          multiple
          className="sr-only"
          onChange={(e) => {
            addFiles(Array.from(e.target.files ?? []))
            e.target.value = ''
          }}
        />
      </label>
      {bands?.length ? (
        <div className="bands">
          <b>Bandas en bruto ({bands.length})</b>
          <ul>
            {bands.map((band) => (
              <li key={band.name} className="truncate" title={band.name}>
                {band.name}
              </li>
            ))}
          </ul>
          <span className="text-muted-foreground">
            Las imágenes se generan a partir de las bandas. Hacen falta B02, B03, B04, B8A y B12.
          </span>
          <button type="button" className="btn mt-2 w-full" onClick={() => setUpload({})}>
            Quitar las bandas
          </button>
        </div>
      ) : (
        <>
          <div className="slots">
            <Slot file={trueColor} label="True Color" />
            <Slot file={swir} label="SWIR" />
          </div>
          {(trueColor || swir) && (
            <button
              type="button"
              className="btn mt-2 h-7 w-full"
              onClick={() => setUpload({ trueColor: swir, swir: trueColor })}
            >
              ⇄ Intercambiar True Color y SWIR
            </button>
          )}
        </>
      )}
      {pairChecked &&
        (known ? (
          <p className="recognized">
            Par oficial reconocido: <b>{known.title.split(',')[0]}</b>, {day(known.options?.date)}.{' '}
            {Object.keys(edited).length === 0
              ? 'Sus opciones, ya puestas.'
              : 'Se analiza con las opciones que has cambiado abajo.'}
          </p>
        ) : (
          <p className="recognized no">Par sin reconocer: se analiza con las opciones de abajo.</p>
        ))}
      <details className="options">
        <summary>Opciones · escala, fecha y datos externos</summary>
        {official?.options && Object.keys(edited).length === 0 && (
          <p className="hint">Opciones del par oficial ya puestas. Se pueden cambiar.</p>
        )}
        <label>
          Metros por píxel
          <input
            type="text"
            name="scale_m"
            inputMode="decimal"
            placeholder="del registro"
            value={declared.scaleText}
            onChange={(e) => update({ scaleText: e.target.value })}
          />
        </label>
        <label>
          <span>
            Fecha de la imagen
            {edited.date === undefined && nameDate && <span className="hint block">Del nombre del archivo.</span>}
          </span>
          <input type="date" name="date" value={declared.date} onChange={(e) => update({ date: e.target.value })} />
        </label>
        <label>
          Datos externos
          <small>mapa, núcleos, escena anterior</small>
          <Switch
            id="external"
            checked={declared.externalSources.length > 0}
            onCheckedChange={(on) => update({ externalSources: on ? EXTERNAL_SOURCES : [] })}
          />
        </label>
        <label>
          Solo el incendio principal
          <Switch
            id="main-fire-only"
            checked={declared.mainFireOnly}
            onCheckedChange={(mainFireOnly) => update({ mainFireOnly })}
          />
        </label>
        <p className="hint">
          Lo quemado a más de 5 km se excluye y se cuenta en un aviso. Composición SWIR: {declared.swirComposite}.
        </p>
      </details>
      <div className="open-actions">
        <button type="submit" className="btn primary" disabled={!ready || busy}>
          {busy ? 'Analizando…' : 'Analizar'}
        </button>
        <button
          type="button"
          className="btn"
          disabled={!trueColor || !swir}
          title="Abrir el análisis ya hecho de este par, sin esperar al nuevo"
          onClick={planB}
        >
          Abrir el análisis ya hecho
        </button>
      </div>
      {busy && <p className="open-progress">Analizando en este equipo, sin conexión…</p>}
      {error && <p className="open-error">{error}</p>}
    </form>
  )
}
