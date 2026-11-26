import { useDeck } from './deck'

/** Oscurece la escena bajo la capa HTML lo que diga la diapositiva (`dim`), con un fundido al cambiar. */
export function SceneDim() {
  const { slide } = useDeck()
  return (
    <div
      className="pointer-events-none fixed inset-0 bg-black transition-opacity duration-1000"
      style={{ opacity: slide.dim ?? 0 }}
    />
  )
}

/** La capa HTML de la diapositiva, encima de la escena. Deja pasar el ratón salvo donde la diapositiva diga `pointer-events-auto`. */
export function SlideOverlay() {
  const { slide } = useDeck()
  const Overlay = slide.overlay
  if (!Overlay) return null
  return (
    <div key={slide.id} className="slide-in pointer-events-none fixed inset-0">
      <Overlay />
    </div>
  )
}

/** Barra de progreso, número de diapositiva y aviso del modo libre. */
export function Hud() {
  const { index, slides, free } = useDeck()
  return (
    <>
      <div className="pointer-events-none fixed inset-x-0 bottom-0 h-0.5 bg-rule">
        <div
          className="h-full bg-accent transition-[width] duration-500"
          style={{ width: `${((index + 1) / slides.length) * 100}%` }}
        />
      </div>
      <div className="pointer-events-none num fixed right-4 bottom-3 text-xs text-muted [text-shadow:0_1px_6px_rgb(0_0_0/0.8)]">
        {String(index + 1).padStart(2, '0')} / {String(slides.length).padStart(2, '0')}
      </div>
      {free && (
        <div className="hud fixed top-4 left-4 px-3 py-1.5 text-sm">
          Modo libre: arrastra para girar, rueda para acercar, P copia el encuadre y C vuelve
        </div>
      )}
    </>
  )
}
