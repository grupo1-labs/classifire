import { useFrame, useThree } from '@react-three/fiber'
import { useEffect, useMemo } from 'react'
import { CanvasTexture, LinearFilter, Mesh, MeshBasicMaterial, SRGBColorSpace, type BufferGeometry } from 'three'
import { appLink, useAppValue } from '../app/appLink'
import { useSceneValue } from '../deck/sceneValue'
import { useAnalysis } from './analysisFile'
import {
  CANVAS_SCALE,
  DRAW_ORDER,
  analysisSteps,
  drawFirePerimeter,
  drawLayer,
  drawPlumes,
  drawScale,
  drawViewerPlumes,
  partProgress,
  shownLayers,
  type AnalysisLayer,
  type Part,
} from './analysisLayers'
import { viewerImage } from './appView'
import { SCENE } from './coords'
import { GRID } from './emsComparison'
import { appFit } from './appFit'
import { flatteningPlane } from './ground'
import { BURNED_LINES } from './mapStyle'
import { burnedAreaLines } from './perimeter'
import { useRelief } from './relief'
import { TRACE_DECODE, drawTrace, traceProgress, traceRings } from './trace'

/**
 * Nuestras capas sobre el terreno en la transición a la app, con los colores y las tramas del visor de la app.
 * Entran con el valor de escena `analysis` (`partProgress`): primero se traza solo el perímetro del incendio, como
 * un rotulador, y después se encienden el área quemada, el fuego activo, el humo y su dirección. Cada
 * parte va en su propio lienzo. Van en `MapLayers`, encima de la escena ya terminada, como capas de mapa. Al llegar
 * a la app encajan con ella como el suelo, y la flecha de la dirección del humo deja paso a la del visor. Si la
 * transición acaba en la vista 3D, la flecha se va sin más: la del mapa llega con la app.
 */
export function AnalysisLayers() {
  const analysis = useAnalysis()
  const heightAt = useRelief()
  const value = useSceneValue('analysis')
  const app = useAppValue()
  const gl = useThree((s) => s.gl)
  // los grosores y las tramas, en px de pantalla a este ancho
  const px = drawScale(useThree((s) => s.size.width))
  const parts = useMemo(() => {
    const steps = analysisSteps(analysis)
    const layers = shownLayers(analysis)
    // por encima del suelo de la escena (lift 1,5), con vértices cada 300 m como él
    const geometry = appFit.shape(flatteningPlane(SCENE.width, SCENE.height, 0, 0, 2, 3, heightAt), heightAt)
    const meshes = steps.map((step) =>
      layerPart(geometry, step.id, (ctx) => {
        const layer = layers.find((l) => l.kind === step.id)
        if (layer) drawLayer(ctx, layer, px)
        else if (analysis.smoke_direction) drawPlumes(ctx, analysis.smoke_direction, px)
      }),
    )
    const burned = layers.find((l) => l.kind === 'burned_area')
    const perimeter = burned && tracedPerimeter(geometry, burned, px)
    // en la transición, la flecha del análisis deja paso a la del visor, que se pinta cuando se sabe dónde enseña la
    // app su imagen: mide lo mismo en pantalla a cualquier zoom
    const hasArrow = steps.some((step) => step.id === 'smoke_direction')
    const viewerArrow = !hasArrow || !appFit.viewerArrow ? null : { ...layerPart(geometry, 'smoke_direction', () => {}), imageWidth: 0 }
    const all = [...meshes, ...(perimeter ? [perimeter] : []), ...(viewerArrow ? [viewerArrow] : [])]
    return { geometry, meshes, perimeter, viewerArrow, all }
  }, [analysis, heightAt, px])
  // los lienzos se suben al cargar: si no, se suben al entrar en el análisis y el cambio se queda pillado
  useEffect(() => {
    for (const { map } of parts.all) gl.initTexture(map)
    if (parts.perimeter) gl.initTexture(parts.perimeter.trace)
  }, [parts, gl])
  useEffect(
    () => () => {
      parts.geometry.dispose()
      for (const { map, material } of parts.all) {
        map.dispose()
        material.dispose()
      }
      parts.perimeter?.trace.dispose()
    },
    [parts],
  )
  useFrame(() => {
    const flat = app()
    const v = value()
    for (const { id, material, mesh } of parts.meshes) {
      appFit.fit(mesh, flat)
      material.opacity = partProgress(v, id) * (id === 'smoke_direction' ? 1 - flat : 1)
      material.visible = material.opacity > 0.001
    }
    const perimeter = parts.perimeter
    if (perimeter) {
      appFit.fit(perimeter.mesh, flat)
      perimeter.uniforms.uTraced.value = traceProgress(v)
      // la punta brilla mientras traza y se apaga al encenderse el área quemada: al llegar la app, la línea es la suya
      perimeter.uniforms.uGlow.value = 1 - partProgress(v, 'burned_area')
      perimeter.material.visible = perimeter.uniforms.uTraced.value > 0
    }
    const arrow = parts.viewerArrow
    const direction = analysis.smoke_direction
    if (!arrow || !direction) return
    const image = appLink.view && viewerImage(appLink.view.viewer, GRID)
    if (image && image.width !== arrow.imageWidth) {
      const { canvas } = arrow.ctx
      arrow.ctx.clearRect(0, 0, canvas.width, canvas.height)
      drawViewerPlumes(arrow.ctx, direction, image)
      // se sube ya, al medir la app (al cargar): si no, se subiría al empezar la transición
      arrow.map.needsUpdate = true
      gl.initTexture(arrow.map)
      arrow.imageWidth = image.width
    }
    appFit.fit(arrow.mesh, flat)
    arrow.material.opacity = partProgress(v, 'smoke_direction') * flat
    arrow.material.visible = arrow.material.opacity > 0.001
  })
  return (
    <>
      {parts.all.map((m) => (
        <primitive key={m.mesh.uuid} object={m.mesh} />
      ))}
    </>
  )
}

/**
 * Una parte en su lienzo, que cubre la escena a la mitad y va sobre el relieve: su textura, su material y su malla,
 * que entra con `partProgress`. `draw` pinta el lienzo.
 */
function layerPart(geometry: BufferGeometry, id: Part, draw: (ctx: CanvasRenderingContext2D) => void) {
  const ctx = sceneCanvas()
  draw(ctx)
  const map = new CanvasTexture(ctx.canvas)
  map.colorSpace = SRGBColorSpace
  map.anisotropy = 8
  // sin tono (toneMapped), como todo lo de `MapLayers`
  const material = new MeshBasicMaterial({ map, transparent: true, depthTest: false, depthWrite: false, fog: false, toneMapped: false, opacity: 0 })
  // en código, para que nazca con la forma aplanada preparada (ver flatteningPlane)
  const mesh = new Mesh(geometry, material)
  mesh.renderOrder = 4 + DRAW_ORDER.indexOf(id)
  return { id, ctx, map, material, mesh }
}

/** Un lienzo 2D que cubre la escena a `CANVAS_SCALE`. */
function sceneCanvas(): CanvasRenderingContext2D {
  const canvas = document.createElement('canvas')
  canvas.width = Math.round(GRID.width * CANVAS_SCALE)
  canvas.height = Math.round(GRID.height * CANVAS_SCALE)
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('Sin canvas 2D')
  return ctx
}

/** El largo de la punta que brilla, en px de pantalla. */
const TIP_PX = 70

/** El color al que va la punta: el de la línea, casi blanco. */
const TIP_COLOR = 'vec3(1.0, 0.82, 0.92)'

/**
 * La línea del perímetro del incendio, que se traza sola: su lienzo, como lo pinta el visor, y una segunda
 * textura con cuándo pasa la punta por cada píxel (`drawTrace`), las dos pintadas una vez. El shader enseña lo que va
 * por detrás de la punta (`uTraced`, la fracción trazada) y aclara la punta (`uGlow`). Sin perímetro, nada.
 */
function tracedPerimeter(geometry: BufferGeometry, layer: AnalysisLayer, px: number) {
  const { rings, mainLength } = traceRings(burnedAreaLines(layer).perimeter)
  if (rings.length === 0) return null
  const part = layerPart(geometry, 'fire_perimeter', (ctx) => drawFirePerimeter(ctx, layer, px))
  const traceCtx = sceneCanvas()
  // dos px de pantalla más ancho que el halo: el suavizado de su borde, que mezcla la fracción con el vacío, queda fuera
  drawTrace(traceCtx, rings, (BURNED_LINES.perimeter.halo.width + 2) * px, CANVAS_SCALE)
  const trace = new CanvasTexture(traceCtx.canvas)
  // la fracción, tal cual: sin espacio de color ni mipmaps, que la mezclarían con el vacío de alrededor
  trace.generateMipmaps = false
  trace.minFilter = LinearFilter
  // hasta el primer fotograma, nada trazado (-1), pero visible, para que `MapLayers` compile su programa al cargar
  const uniforms = { uTraceMap: { value: trace }, uTraced: { value: -1 }, uGlow: { value: 1 }, uTip: { value: (TIP_PX * px) / mainLength } }
  part.material.opacity = 1
  part.material.customProgramCacheKey = () => 'traced-perimeter'
  part.material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms)
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', '#include <common>\nuniform sampler2D uTraceMap;\nuniform float uTraced;\nuniform float uGlow;\nuniform float uTip;')
      .replace(
        '#include <map_fragment>',
        `#include <map_fragment>
        // cuándo pasa la punta por aquí (0–1): lo que va por delante aún no se ha trazado
        float behind = uTraced - dot(texture2D(uTraceMap, vMapUv).rg, vec2(${TRACE_DECODE.map((d) => d.toFixed(10)).join(', ')}));
        // con un margen: al acabar (uTraced = 1), el redondeo de la lectura no deja fuera el final del trazo
        diffuseColor.a *= step(-1e-5, behind);
        // la punta, algo más brillante: solo la línea, no su halo negro
        float line = smoothstep(0.1, 0.5, max(diffuseColor.r, max(diffuseColor.g, diffuseColor.b)));
        diffuseColor.rgb = mix(diffuseColor.rgb, ${TIP_COLOR}, 0.8 * uGlow * line * (1.0 - smoothstep(0.0, uTip, behind)));`,
      )
  }
  return { ...part, trace, uniforms }
}
