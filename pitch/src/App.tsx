import { PerformanceMonitor, Preload, Stats } from '@react-three/drei'
import { Canvas, useThree } from '@react-three/fiber'
import { Component, Suspense, useEffect, useState, type ReactNode } from 'react'
import { AppFrame } from './app/AppFrame'
import { CameraRig } from './deck/CameraRig'
import { useDeck } from './deck/deck'
import { DeckProvider } from './deck/DeckProvider'
import { Hud, SceneDim, SlideOverlay } from './deck/overlay'
import { Ready } from './deck/Ready'
import { globeFlight } from './scene/flight'
import { World } from './scene/World'
import { slides } from './slides'

/**
 * Con la pantalla escalada, el lienzo crece hasta 1,5 veces por lado. Si la gráfica no llega a `SLOW_FPS`, baja a 1 y
 * se queda así (`LowerDprWhenSlow`): el humo, lo que más pesa, cuesta en proporción a los píxeles (2,25 veces más a 1,5).
 */
const MAX_DPR = 1.5
const SLOW_FPS = 40

export default function App() {
  // con la app delante (la transición), la escena 3D no se pinta: no le quita CPU ni GPU al análisis
  const [appInFront, setAppInFront] = useState(false)
  const [maxDpr, setMaxDpr] = useState(MAX_DPR)
  return (
    <DeckProvider slides={slides}>
      <SceneBoundary>
        {/* Profundidad logarítmica: en la misma escena hay cosas a 1 cm (el satélite) y a 60 000 unidades (la Tierra). */}
        <Canvas
          camera={{ near: 0.01, far: 2e6 }}
          gl={{ logarithmicDepthBuffer: true, antialias: false, powerPreference: 'high-performance' }}
          dpr={[1, maxDpr]}
        >
          <Suspense fallback={null}>
            <World />
            {/* Al cargar, compila todos los materiales y sube todas las texturas, también lo que aún no se ve
                (el suelo desde el espacio, el satélite, la comparación): si no, cada cosa lo hace la primera
                vez que sale y el cambio de diapositiva se queda pillado. */}
            <Preload all />
            <Ready />
            <LowerDprWhenSlow paused={appInFront} onSlow={() => setMaxDpr(1)} />
          </Suspense>
          <CameraRig path={globeFlight} />
          <PauseBehind paused={appInFront} />
          <WhenStats>
            <Stats />
          </WhenStats>
        </Canvas>
      </SceneBoundary>
      <SceneDim />
      <SlideOverlay />
      <Hud />
      <AppFrame onFront={setAppInFront} />
    </DeckProvider>
  )
}

/**
 * Con la app delante, la escena deja de pintarse: pinta un último fotograma, ya en el encuadre de la app (si el
 * portátil va lento, el anterior pudo salir a mitad del vuelo), y para hasta que la app se recoge.
 */
function PauseBehind({ paused }: { paused: boolean }) {
  const setFrameloop = useThree((s) => s.setFrameloop)
  const invalidate = useThree((s) => s.invalidate)
  useEffect(() => {
    setFrameloop(paused ? 'demand' : 'always')
    if (paused) invalidate()
  }, [paused, setFrameloop, invalidate])
  return null
}

/**
 * Avisa (`onSlow`) si la gráfica no llega a `SLOW_FPS`: mira los FPS en tandas de 2,5 s y salta si el 75 % va por debajo.
 * No mira en la portada (al cargar, la app que va detrás también carga y quita fotogramas) ni con la app delante, cuando
 * la escena no se pinta. Con `?dpr=fijo` no mira nunca: así scripts/rendimiento.mjs mide a 1,5 aunque la gráfica no llegue.
 * El lienzo no vuelve a subir: cada cambio rehace sus búferes, y se notaría en cada diapositiva pesada.
 */
function LowerDprWhenSlow({ paused, onSlow }: { paused: boolean; onSlow: () => void }) {
  const { index } = useDeck()
  if (paused || index === 0 || new URLSearchParams(location.search).get('dpr') === 'fijo') return null
  return <PerformanceMonitor bounds={() => [SLOW_FPS, Infinity]} onDecline={onSlow} />
}

function WhenStats({ children }: { children: ReactNode }) {
  return useDeck().stats ? children : null
}

/**
 * Si la escena 3D falla (sin WebGL, una textura que no carga, un `analysis.json` raro), la presentación no se
 * queda en negro: siguen el texto de cada diapositiva y el teclado, y una línea dice qué pasa.
 */
class SceneBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <p className="num fixed bottom-3 left-4 text-xs text-muted">
        La escena 3D no ha podido pintarse: sigue el texto. Plan B: el PDF (npm run pdf).
      </p>
    )
  }
}
