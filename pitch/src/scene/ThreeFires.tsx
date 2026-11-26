import { useFrame, useLoader, useThree } from '@react-three/fiber'
import { useLayoutEffect, useMemo, useRef } from 'react'
import { createRoot } from 'react-dom/client'
import { FileLoader, Mesh, SphereGeometry, Vector3, type ShaderMaterial } from 'three'
import { useSceneValue } from '../deck/sceneValue'
import { surfacePoint } from './coords'
import { createGlowMaterial } from './glowMaterial'
import { CARD, FIRES, FIRES_URL, cardBox, markOpacity, remFor, shortDate, type FireMark, type FiresFile } from './threeFires'

/**
 * El punto de cada marca: va 10 km sobre el suelo, para que el relieve exagerado de la escena no tape el de
 * Ávila-Madrid, y por encima de todo. Un núcleo que pasa del umbral del bloom y un halo suave (unidades de 100 m: a la
 * altura de la Península, unos 6 y 20 px a 1920 de ancho).
 */
const POINT = { height: 100, core: 45, halo: 160 }

/** El color del haz de la 3D-02, el de la línea de barrido (`SWEEP_COLOR`, en lineal). */
const BEAM: [number, number, number] = [0.25, 1.0, 0.85]

const GLOW = { core: 6, halo: 1.4 }

const number = (value: number) => new Intl.NumberFormat('es-ES', { useGrouping: 'always' }).format(value)

/** La línea de cada marca: del punto a la tarjeta, con un tramo horizontal de `elbow` rem antes de entrar en ella. */
const LINE = { gap: 0.6, elbow: 1.5 }

interface Refs {
  cards: (HTMLDivElement | null)[]
  lines: (SVGPolylineElement | null)[]
  caption: HTMLParagraphElement | null
}

/** La tarjeta de una marca: la miniatura de su resultado, el nombre, la fecha y el área quemada con su horquilla. */
function Card({ fire, slot, refs }: { fire: FireMark; slot: number; refs: Refs }) {
  const said = FIRES[slot]!
  const middle = (FIRES.length - 1) / 2
  return (
    <div
      ref={(el) => {
        refs.cards[slot] = el
      }}
      className="hud absolute overflow-hidden"
      style={{
        right: `${CARD.right}rem`,
        top: `calc(50% + ${(slot - middle) * CARD.step - CARD.height / 2}rem)`,
        width: `${CARD.width}rem`,
        height: `${CARD.height}rem`,
        opacity: 0,
      }}
    >
      <div className="relative">
        <img src={fire.image} alt={`${said.name}: el área quemada y el fuego activo`} className="block aspect-[3/2] w-full object-cover" />
        {/* la fecha, como la hora de una imagen en la maqueta: sobre la miniatura, arriba a la izquierda */}
        <span className="num absolute top-0 left-0 bg-glass px-1.5 py-0.5 text-[0.6rem] text-ink">{shortDate(fire.date)}</span>
      </div>
      <div className="px-2.5 pt-1.5 whitespace-nowrap">
        <p className="caps text-ink">{said.name}</p>
        <p className="num text-lg text-accent">≈ {number(said.ha)} ha</p>
        <p className="num text-[0.65rem] text-muted">
          {number(said.range[0])}–{number(said.range[1])} ha
        </p>
      </div>
    </div>
  )
}

function Cards({ fires, refs }: { fires: FireMark[]; refs: Refs }) {
  const middle = (FIRES.length - 1) / 2
  return (
    <>
      <svg className="absolute inset-0 h-full w-full overflow-visible">
        {FIRES.map((said, slot) => (
          <polyline
            key={said.slug}
            ref={(el) => {
              refs.lines[slot] = el
            }}
            fill="none"
            stroke="var(--color-accent)"
            strokeWidth={1.25}
            opacity={0}
          />
        ))}
      </svg>
      {FIRES.map((said, slot) => {
        const fire = fires.find((f) => f.slug === said.slug)
        return fire ? <Card key={said.slug} fire={fire} slot={slot} refs={refs} /> : null
      })}
      <p
        ref={(el) => {
          refs.caption = el
        }}
        className="caps absolute text-right whitespace-nowrap text-ink/80"
        style={{ right: `${CARD.right}rem`, top: `calc(50% + ${middle * CARD.step + CARD.height / 2 + 0.8}rem)`, opacity: 0 }}
      >
        Mismo código, mismos umbrales
      </p>
    </>
  )
}

/**
 * La Península con los tres incendios, en «¿Por qué fiarse?». Cada par oficial es un punto que brilla en
 * su sitio del globo y una tarjeta en la columna de la derecha, unidos por una línea. Se encienden una tras otra con el
 * valor de escena `fires` y, al ir al cierre, se funden con su `blend`.
 *
 * Las tarjetas son HTML, con las clases de la maqueta (`.hud`, `.caps`, `.num`): van en una capa propia sobre el lienzo,
 * siempre montada (así las miniaturas cargan al empezar), y cada fotograma solo cambia su opacidad y la línea. Con
 * `fires` a 0, la capa no se pinta y los puntos no se dibujan.
 */
export function ThreeFires() {
  const file = useLoader(FileLoader, FIRES_URL, (loader) => loader.setResponseType('json')) as unknown as FiresFile
  const fires = useSceneValue('fires')
  const gl = useThree((s) => s.gl)
  const camera = useThree((s) => s.camera)
  const size = useThree((s) => s.size)
  const screen = useMemo(() => new Vector3(), [])
  /** La capa de las tarjetas del montaje en curso y sus elementos, que cambia cada fotograma. */
  const view = useRef<{ layer: HTMLDivElement; refs: Refs } | null>(null)

  const marks = useMemo(
    () =>
      FIRES.map((said) => {
        const fire = file.fires.find((f) => f.slug === said.slug)
        if (!fire) throw new Error(`fires.json no trae ${said.slug}: pasa scripts/tres_incendios.py`)
        const point = surfacePoint(fire.lat, fire.lon, POINT.height)
        const glow = (radius: number, intensity: number, power: number) => {
          const material = createGlowMaterial({ color: BEAM, rim: false, power, intensity })
          material.depthTest = false
          const mesh = new Mesh(new SphereGeometry(radius, 24, 12), material)
          mesh.position.copy(point)
          mesh.renderOrder = 10
          mesh.visible = false
          return mesh
        }
        return { point, core: glow(POINT.core, GLOW.core, 1.5), halo: glow(POINT.halo, GLOW.halo, 3) }
      }),
    [file],
  )

  useLayoutEffect(() => {
    const parent = gl.domElement.parentNode
    if (!parent) return
    // una capa por montaje: con StrictMode, la de un montaje se quita después de que llegue la del siguiente
    const layer = document.createElement('div')
    layer.style.cssText = 'position:absolute;inset:0;pointer-events:none;display:none'
    parent.appendChild(layer)
    const mounted = { layer, refs: { cards: [], lines: [], caption: null } }
    view.current = mounted
    const root = createRoot(layer)
    root.render(<Cards fires={file.fires} refs={mounted.refs} />)
    return () => {
      // fuera del render en curso: React no deja desmontar una raíz mientras pinta otra
      queueMicrotask(() => {
        root.unmount()
        layer.remove()
      })
      if (view.current === mounted) view.current = null
    }
  }, [gl, file])

  useFrame(() => {
    const value = fires()
    const opacity = FIRES.map((_, slot) => markOpacity(value, slot))
    const shown = opacity.some((o) => o > 0)
    const { layer, refs } = view.current ?? {}
    if (layer) layer.style.display = shown ? '' : 'none'
    for (const [slot, mark] of marks.entries()) {
      for (const [mesh, intensity] of [
        [mark.core, GLOW.core],
        [mark.halo, GLOW.halo],
      ] as const) {
        mesh.visible = opacity[slot]! > 0
        ;(mesh.material as ShaderMaterial).uniforms.uIntensity!.value = intensity * opacity[slot]!
      }
    }
    if (!shown || !refs) return
    const rem = remFor(size.width)
    for (const [slot, mark] of marks.entries()) {
      screen.copy(mark.point).project(camera)
      const x = ((screen.x + 1) / 2) * size.width
      const y = ((1 - screen.y) / 2) * size.height
      const card = cardBox(slot, size)
      const end = { x: card.left, y: card.top + card.height / 2 }
      const elbow = end.x - LINE.elbow * rem
      // sale del punto hacia el codo, dejando un hueco alrededor del brillo
      const length = Math.hypot(elbow - x, end.y - y) || 1
      const start = { x: x + ((elbow - x) / length) * LINE.gap * rem, y: y + ((end.y - y) / length) * LINE.gap * rem }
      refs.lines[slot]?.setAttribute('points', `${start.x},${start.y} ${elbow},${end.y} ${end.x},${end.y}`)
      refs.lines[slot]?.setAttribute('opacity', String(0.8 * opacity[slot]!))
      const el = refs.cards[slot]
      if (el) el.style.opacity = String(opacity[slot])
    }
    if (refs.caption) refs.caption.style.opacity = String(Math.min(...opacity))
  })

  return (
    <>
      {marks.map((mark, slot) => (
        <group key={FIRES[slot]!.slug}>
          <primitive object={mark.halo} />
          <primitive object={mark.core} />
        </group>
      ))}
    </>
  )
}
