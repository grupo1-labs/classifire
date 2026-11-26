import './shell/shell.css'

import {
  Component,
  type CSSProperties,
  lazy,
  type ReactNode,
  Suspense,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react'

import { linkFor, openFromLink } from '@/data/link'
import { IS_STATIC } from '@/data/mode'
import { underSmoke } from '@/data/underSmoke'
import { useAnalysis } from '@/data/useAnalysis'
import { type GalleryEntry, loadGallery, rememberSummary } from '@/gallery'
import { ZoneCamera } from '@/map/camera'
import { type MapViewControl, ViewTabs } from '@/map/ViewTabs'
import { fireZones } from '@/map/zones'
import { Column } from '@/panel/Column'
import { Inspector, ModelCard } from '@/panel/Inspector'
import type { ListTab } from '@/panel/Lists'
import type { Selection } from '@/panel/selection'
import { roadName } from '@/panel/roads'
import { arrivals, distanceText } from '@/panel/settlements'
import { useSheet } from '@/panel/useSheet'
import { zoneName } from '@/panel/zoneText'
import { useChrome } from '@/shell/chrome'
import { Chips } from '@/shell/Chips'
import { setCursor } from '@/shell/cursor'
import { Help } from '@/shell/Help'
import { incidentName } from '@/shell/incident'
import { Search, type SearchItem } from '@/shell/Search'
import { StatusBar } from '@/shell/StatusBar'
import { StepNote, Timeline } from '@/shell/Timeline'
import { type Step, type StepContext, timelineSteps } from '@/shell/steps'
import { TopBar } from '@/shell/TopBar'
import { useDismiss } from '@/shell/useDismiss'
import { useMediaQuery } from '@/shell/useMediaQuery'
import { usePrecomputed } from '@/shell/usePrecomputed'
import { useTimeline } from '@/shell/useTimeline'
import { OpenDialog } from '@/upload/OpenDialog'
import { useFileDrop } from '@/upload/useFileDrop'
import { DATA_COLOR } from '@/viewer/styles'
import { Viewer } from '@/viewer/Viewer'

/** El mapa (MapLibre) va en su propio trozo: el visor no espera a descargarlo. */
const MapView = lazy(() => import('@/map/MapView').then((m) => ({ default: m.MapView })))

/** Lo que dice la pantalla sin nada abierto. */
const EMPTY = IS_STATIC ? 'Elige un análisis.' : 'Analiza un par o abre un análisis.'
/** Debajo de este ancho, la pantalla del móvil: la cabecera compacta y la columna en una hoja abajo. */
const MOBILE = '(max-width: 899px)'
/** Lo que dura un aviso («Parte copiado»). */
const NOTICE_MS = 2600
/** Los colores de los datos en las muestras de la columna: los de src/viewer/styles.ts, los del mapa y el visor. */
const DATA_SWATCHES = {
  '--data-burned': `rgb(${DATA_COLOR.burned_area.join(' ')})`,
  '--data-fire': `rgb(${DATA_COLOR.active_fire.join(' ')})`,
}

/** Si lo de dentro falla al pintar, enseña `fallback` en su sitio, y lo demás sigue. Vuelve a intentarlo con el
 *  análisis siguiente: entre dos aperturas no hay análisis, y se desmonta. */
class ErrorBoundary extends Component<{ fallback: ReactNode; children: ReactNode }, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    return this.state.failed ? this.props.fallback : this.props.children
  }
}

/** Lo que se ve donde va el mapa sin análisis, con una línea. Se parte en cualquier punto: un `slug` largo del enlace
 *  no ensancha la página. */
function StageNote({ children }: { children: ReactNode }) {
  return <p className="stage-note">{children}</p>
}

/** El paso de la imagen: el de siempre sin línea de tiempo. */
const IMAGE_STEP = { kind: 'image' } as const

/** Si la tecla va a un campo de texto: entonces no es un atajo. */
const typing = (target: EventTarget | null) =>
  target instanceof HTMLElement && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName))

/** Si el espacio es de lo que tiene el foco (un botón, una pestaña o un enlace, fuera de la línea de tiempo): entonces
 *  lo pulsa a él, y no reproduce la línea de tiempo. */
const spaceGoesToFocus = (target: EventTarget | null) =>
  target instanceof HTMLElement &&
  target.closest('button, a[href], summary, [role="button"], [role="tab"], [role="option"]') !== null &&
  target.closest('.timeline') === null

/** La pantalla de B: el mapa (o, sin situar, el visor) a toda la ventana y, encima, la barra con el título que
 *  abre o analiza, las fichas de estado, la columna, la ficha de lo elegido y el pie. Sin las franjas «Sin clasificar»
 *  de la maqueta: es la app real. */
export default function App() {
  /** Lo abierto. `seq` cuenta las aperturas: volver a abrir la misma URL la carga otra vez. */
  const [opened, setOpened] = useState<{ url: string | null; seq: number }>({ url: null, seq: 0 })
  const { url } = opened
  const [gallery, setGallery] = useState<GalleryEntry[]>([])
  const [galleryLoaded, setGalleryLoaded] = useState(false)
  /** La línea que dice que el resultado del enlace no está en la galería. */
  const [linkNotice, setLinkNotice] = useState<string | null>(null)
  const { analysis, error, stalled } = useAnalysis(url, opened.seq)
  /** La cámara de las zonas del incendio, una por análisis abierto: la del mapa que se monta con él. */
  const [zoneCamera, setZoneCamera] = useState(() => ({ url, camera: new ZoneCamera() }))
  if (zoneCamera.url !== url) setZoneCamera({ url, camera: new ZoneCamera() })
  /** Las zonas elegidas: cada una abre el mapa. */
  const [zonesPressed, setZonesPressed] = useState(0)
  /** Dónde pinta ViewTabs 2D | 3D: un hueco de la barra de arriba. */
  const [tabsTarget, setTabsTarget] = useState<HTMLElement | null>(null)
  /** La vista del mapa montado, para 2D | 3D: la dice el mapa, que lleva la cámara. */
  const [viewControl, setViewControl] = useState<MapViewControl | null>(null)

  /** Lo que enseña la ficha, una cosa a la vez y con cada apertura nada: lo elegido (`selection`, el contrato con el
   *  mapa) o la ficha del modelo. */
  const [card, setCard] = useState<{ seq: number; shown: Selection | 'model' | null }>({ seq: 0, shown: null })
  const shown = card.seq === opened.seq ? card.shown : null
  const selection = shown === 'model' ? null : shown
  const modelOpen = shown === 'model'
  const [tab, setTab] = useState<ListTab>('settlements')
  /** «Parte y comunicado», plegado por defecto (tecla P). */
  const [messagesOpen, setMessagesOpen] = useState(false)
  const [helpOpen, setHelpOpen] = useState(false)
  /** El desplegable de abrir u analizar (tecla O): se monta la primera vez que se abre, y sigue montado. */
  const [dialog, setDialog] = useState({ open: false, mounted: false })
  const [dropped, setDropped] = useState<{ files: File[]; seq: number }>({ files: [], seq: 0 })
  const [notice, setNotice] = useState<string | null>(null)
  const mobile = useMediaQuery(MOBILE)
  const sheet = useSheet()
  const scene = useRef<HTMLElement>(null)
  const searchInput = useRef<HTMLInputElement>(null)
  const titleButton = useRef<HTMLButtonElement>(null)
  const dialogPanel = useRef<HTMLDivElement>(null)
  const helpPanel = useRef<HTMLDivElement>(null)

  const entry = gallery.find((e) => url !== null && url.endsWith(e.path))
  /** Las capas precalculadas del par: las carreteras, la propagación y los días anteriores. */
  const layers = usePrecomputed(analysis, gallery)
  const official = analysis !== null && gallery.some((e) => e.id === analysis.id && e.official)
  const imageDate = analysis?.acquisition_date?.value ?? null
  const steps = useMemo(
    () => timelineSteps(layers?.timeline ?? null, layers?.propagation ?? null, imageDate),
    [layers, imageDate],
  )
  /** La línea de tiempo: con cada apertura, en la imagen. Al cambiar de paso, a mano o al reproducir: en un día
   *  anterior no hay nada en la ficha (los núcleos y las carreteras se miden desde la imagen, y son de su paso), y la
   *  ficha del modelo solo se ve en lo modelado. */
  const timeline = useTimeline(steps, opened.seq, (next) => {
    if (next.kind === 'day' || (next.kind === 'image' && modelOpen)) show(null)
  })
  const step = timeline.step ?? IMAGE_STEP
  /** El paso, para el mapa (la prop `step` de MapView). Va con un spread, de cuando MapView aún no la
   *  declaraba; ahora TypeScript la comprueba como las demás, y puede pasar a ser `step={…}`. */
  const stepForMap: { step?: Step } = { step: timeline.step ?? undefined }
  const zones = useMemo(() => (analysis ? fireZones(analysis) : []), [analysis])
  const stepContext = useMemo<StepContext>(
    () => ({
      step,
      propagation: layers?.propagation ?? null,
      timeline: layers?.timeline ?? null,
      arrivals: arrivals(analysis?.nearby?.settlements ?? [], layers?.propagation ?? null),
      official,
    }),
    [step, layers, analysis, official],
  )
  const smoke = useMemo(() => (analysis ? underSmoke(analysis) : []), [analysis])
  const incident = analysis ? incidentName(analysis, entry) : null
  const roads = layers?.roads ?? null
  const propagation = layers?.propagation ?? null
  const sitrepContext = useMemo(
    () => ({ title: incident?.title ?? 'Incendio', province: incident?.province ?? null, smoke, roads: roads?.roads }),
    [incident?.title, incident?.province, smoke, roads],
  )

  const openDialog = useCallback((open: boolean) => setDialog((d) => ({ open, mounted: d.mounted || open })), [])
  useDismiss(dialog.open, [dialogPanel, titleButton], () => openDialog(false))
  useDismiss(helpOpen, [helpPanel], () => setHelpOpen(false))
  // Soltar el par en cualquier sitio de la app lo abre en el desplegable, con los archivos puestos. En la web pública,
  // no: allí no se analiza (ADR 0005).
  const dragging = useFileDrop(!IS_STATIC, (files) => {
    setDropped((d) => ({ files, seq: d.seq + 1 }))
    openDialog(true)
  })
  // Lo que la interfaz tapa del mapa, para el mapa.
  useChrome(scene, mobile, analysis ? sheet.height : 0)

  useEffect(() => {
    loadGallery()
      .catch(() => [])
      .then((entries) => {
        setGallery(entries)
        setGalleryLoaded(true)
        // Abre el resultado del enlace (`?resultado=<slug>`), si lo hay.
        const link = openFromLink(window.location.search, entries)
        const linked = link.url
        if (linked) setOpened(({ seq }) => ({ url: linked, seq: seq + 1 }))
        setLinkNotice(link.notice ?? null)
      })
  }, [])

  // Sin nada abierto, el desplegable se abre solo: es lo único que se puede hacer.
  useEffect(() => {
    if (galleryLoaded && url === null) openDialog(true)
  }, [galleryLoaded, url, openDialog])

  // Las cifras del análisis abierto, para «Abrir un resultado».
  useEffect(() => {
    if (url && analysis) rememberSummary(url, analysis)
  }, [url, analysis])

  useEffect(() => {
    document.title = incident ? `${incident.title} · ClassiFire` : 'ClassiFire'
  }, [incident])

  const say = useCallback((text: string) => setNotice(text), [])
  useEffect(() => {
    if (!notice) return
    const timer = setTimeout(() => setNotice(null), NOTICE_MS)
    return () => clearTimeout(timer)
  }, [notice])

  /** Abre un análisis y deja en la dirección el `slug` si es un resultado precalculado. */
  function openAnalysis(next: string) {
    setOpened(({ seq }) => ({ url: next, seq: seq + 1 }))
    window.history.replaceState(null, '', linkFor(window.location.href, next, gallery))
    openDialog(false)
  }

  /** Enseña algo en la ficha, o nada: lo elegido en la lista, en la búsqueda o en el mapa (`selection` y `onSelect` de
   *  MapView), o la ficha del modelo. Una zona va con la cámara de las zonas de siempre y abre el mapa;
   *  a un núcleo o a una carretera los lleva el mapa al cambiar `selection`. Un objeto nuevo con lo mismo vuelve a ir
   *  («Centrar»). Elegir algo en un día anterior vuelve a la imagen, desde la que se mide. */
  function show(next: Selection | 'model' | null) {
    setCard({ seq: opened.seq, shown: next })
    const chosen = next === 'model' ? null : next
    if (chosen && step.kind === 'day') timeline.go(steps.findIndex((s) => s.kind === 'image'))
    if (chosen?.kind === 'zone') {
      const zone = zones[chosen.index]
      if (zone) {
        zoneCamera.camera.goTo(zone)
        setZonesPressed((n) => n + 1)
      }
    } else if (zoneCamera.camera.getState().motion === 'orbiting') zoneCamera.camera.stop()
    // En el móvil, la hoja baja y vuelve a sus cifras: encima queda la ficha.
    if (next && mobile) {
      sheet.lower()
      scene.current?.querySelector('.column-scroll')?.scrollTo({ top: 0 })
    }
  }
  const select = (next: Selection | null) => show(next)

  // Los atajos de la pantalla (O, /, 1·2·3, P, ← · →, espacio, Esc, ?); los del mapa (T, H, L, F, C) los atiende el
  // mapa.
  const keys = useRef<(e: KeyboardEvent) => void>(() => {})
  keys.current = (e: KeyboardEvent) => {
    // En un campo de texto, las teclas son suyas: la búsqueda se vacía ella sola con Esc.
    if (typing(e.target)) return
    if (e.key === 'Escape') {
      if (dialog.open) openDialog(false)
      else if (helpOpen) setHelpOpen(false)
      else if (shown) show(null)
      return
    }
    if (e.ctrlKey || e.metaKey || e.altKey) return
    const key = e.key.toLowerCase()
    if (steps.length && (key === 'arrowleft' || key === 'arrowright')) {
      // Con el foco en el mapa, las flechas lo mueven a él: MapLibre ya las ha usado.
      if (e.defaultPrevented) return
      e.preventDefault()
      timeline.move(key === 'arrowright' ? 1 : -1)
    } else if (steps.length && key === ' ' && !spaceGoesToFocus(e.target)) {
      e.preventDefault()
      // Mantenido, el espacio se repite: no alterna reproducir y parar.
      if (!e.repeat) timeline.toggle()
    } else if (key === '/' && analysis && !mobile) {
      e.preventDefault()
      searchInput.current?.focus()
    } else if (key === 'o') openDialog(!dialog.open)
    else if (key === '?') setHelpOpen((open) => !open)
    else if (analysis && key === 'p') setMessagesOpen((open) => !open)
    else if (analysis && key === '1') setTab('zones')
    else if (analysis && key === '2') setTab('settlements')
    else if (analysis && key === '3') setTab('roads')
  }
  useEffect(() => {
    const listener = (e: KeyboardEvent) => keys.current(e)
    window.addEventListener('keydown', listener)
    return () => window.removeEventListener('keydown', listener)
  }, [])

  const searchItems: SearchItem[] = analysis
    ? [
        ...zones.map((z, i) => ({
          key: `zone-${i}`,
          name: zoneName(z),
          detail: z.namedAfter ?? 'zona',
          choose: () => select({ kind: 'zone', index: i }),
        })),
        ...(analysis.nearby?.settlements ?? []).map((s, i) => ({
          key: `settlement-${i}`,
          name: s.name,
          detail: s.in_burned_area ? 'dentro' : distanceText(s.distance.value),
          choose: () => select({ kind: 'settlement', index: i }),
        })),
        ...(roads?.roads ?? []).map((r, i) => ({
          key: `road-${i}`,
          name: roadName(r),
          detail: 'carretera',
          choose: () => select({ kind: 'road', index: i }),
        })),
      ]
    : []

  const title = incident?.title ?? (url && !error ? 'Cargando…' : 'Ningún análisis abierto')
  const subtitle = incident ? incident.subtitle : 'abre un resultado o analiza un par'
  const stageNote = error ?? (url ? 'Cargando…' : (linkNotice ?? EMPTY))

  return (
    <div className="app" style={{ '--hoja-h': `${sheet.height}px`, ...DATA_SWATCHES } as CSSProperties}>
      <main ref={scene} className="scene">
        <div className="stage">
          {analysis && url ? (
            <ViewTabs
              key={url}
              analysis={analysis}
              openMap={zonesPressed}
              tabsTarget={tabsTarget}
              viewControl={viewControl}
              onTab={(next) => next === 'image' && zoneCamera.camera.stop()}
              image={
                <ErrorBoundary fallback={<StageNote>No se pudo enseñar este análisis. {EMPTY}</StageNote>}>
                  <Viewer key={url} analysis={analysis} url={url} />
                </ErrorBoundary>
              }
              map={
                <ErrorBoundary fallback={<StageNote>No se pudo enseñar el mapa de este análisis.</StageNote>}>
                  <Suspense fallback={<StageNote>Cargando el mapa…</StageNote>}>
                    <MapView
                      {...stepForMap}
                      analysis={analysis}
                      url={url}
                      selection={selection}
                      onSelect={select}
                      onCursor={setCursor}
                      onViewControl={setViewControl}
                      zoneCamera={zoneCamera.camera}
                    />
                  </Suspense>
                </ErrorBoundary>
              }
            />
          ) : (
            <StageNote>{stageNote}</StageNote>
          )}
        </div>
        <TopBar
          title={title}
          subtitle={subtitle}
          opened={dialog.open}
          onTitle={() => openDialog(!dialog.open)}
          titleRef={titleButton}
          viewSlot={setTabsTarget}
          views={analysis?.georeference != null}
          search={analysis && <Search items={searchItems} inputRef={searchInput} />}
          chips={analysis && <Chips analysis={analysis} stalled={stalled} />}
        />
        {analysis && (
          <ErrorBoundary
            fallback={
              <aside className="column glass cut">
                <p className="p-4 text-sm text-danger">No se pudo enseñar el panel de este análisis.</p>
              </aside>
            }
          >
            <Column
              analysis={analysis}
              zones={zones}
              underSmoke={smoke}
              stalled={stalled}
              tab={tab}
              onTab={setTab}
              selection={selection}
              onSelect={select}
              messagesOpen={messagesOpen}
              onMessages={() => setMessagesOpen((open) => !open)}
              sitrepContext={sitrepContext}
              onNotice={say}
              sheet={sheet}
              stepContext={stepContext}
              roads={roads}
            />
            {selection && (
              <Inspector
                analysis={analysis}
                zones={zones}
                underSmoke={smoke}
                selection={selection}
                camera={zoneCamera.camera}
                roads={roads?.roads}
                onCenter={() => select({ ...selection })}
                onClose={() => show(null)}
                onNotice={say}
              />
            )}
            {modelOpen && propagation && <ModelCard propagation={propagation} official={official} onClose={() => show(null)} />}
          </ErrorBoundary>
        )}
        {analysis && steps.length > 0 && (
          // Si los precalculados traen algo roto, la línea de tiempo no sale, y lo demás sigue.
          <ErrorBoundary fallback={null}>
            <Timeline control={timeline} imageDate={imageDate} official={official} />
            <StepNote step={step} propagation={propagation} official={official} onSources={() => show('model')} />
          </ErrorBoundary>
        )}
        <StatusBar analysis={analysis} onHelp={() => setHelpOpen(true)} roads={roads !== null} />
      </main>
      {dialog.mounted && (
        <OpenDialog
          open={dialog.open}
          onClose={() => openDialog(false)}
          gallery={gallery}
          selectedUrl={url}
          onOpen={openAnalysis}
          dropped={dropped}
          anchor={titleButton}
          dialogRef={dialogPanel}
        />
      )}
      {helpOpen && <Help onClose={() => setHelpOpen(false)} helpRef={helpPanel} />}
      {dragging && (
        <div className="drop-veil">
          <div>
            <b>Suelta la True Color y la SWIR</b>
            <small>se analizan en este equipo, sin conexión</small>
          </div>
        </div>
      )}
      {notice && (
        <div className="toast" role="status">
          {notice}
        </div>
      )}
    </div>
  )
}
