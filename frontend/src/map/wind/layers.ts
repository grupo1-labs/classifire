import type { CustomLayerInterface, CustomRenderMethodInput, LngLat, Map as MapLibreMap } from 'maplibre-gl'

import { EXAGGERATION, horizonY } from '../terrain'
import { Particles, SLOTS, STATE, STATE_FLOATS, TRAIL_POINTS } from './particles'
import {
  apply,
  cameraZ,
  degreesPerPixel,
  invert,
  latOf,
  lonOf,
  type Mat4,
  mercX,
  mercY,
  mercZ,
  pointOnPlane,
  rayToRelief,
} from './projection'
import { ReliefHeights, terrainTiles } from './relief'
import { ALOFT, GROUND, gridBox, particleCount, type WindGrid, type WindStyle } from './wind'

// Las dos capas del viento, de WebGL dentro del mapa, como en la maqueta del cliente final: cada partícula es
// un trazo continuo que se ensancha y se hace opaco hacia la cabeza (rectángulos con instancias de WebGL2), con su
// recorrido en coordenadas del mapa, así que las estelas se mueven con él. Con la profundidad del relieve: lo que queda
// detrás de una montaña no se ve. En 2D, sin relieve, van sobre el plano. Las monta MapView.

export const WIND_GROUND = 'wind-ground'
export const WIND_ALOFT = 'wind-aloft'

/** Metros por encima del relieve del viento a 10 m: que no se meta en él. */
const ABOVE_RELIEF = 30
/** Px por debajo del horizonte desde los que nace el viento a ~1.500 m: no en la niebla de lo lejano. */
const BELOW_HORIZON = 30

/** Cada instancia es un tramo de la estela de una partícula, ensanchado a los dos lados en la pantalla: del punto j de
 *  su anillo al j + 1 (con j = 29, la copia del 0) y, la última, de su último punto a donde está ahora. El orden de cada
 *  punto, del más viejo al más nuevo (`Particles.trail`), da su opacidad y su ancho, de 0,45 en la cola a 1 en la
 *  cabeza. `u_center_w`: la distancia al centro de la vista (su w), para el ancho con la perspectiva y para desvanecer lo
 *  que pasa cerca de la cámara (`u_near_fade`). */
const VERTEX = `#version 300 es
in vec2 a_corner;
in vec3 a_p0; in vec3 a_p1;
in vec4 a_color; in vec2 a_trail; in vec3 a_last; in vec3 a_head;
uniform mat4 u_matrix; uniform vec2 u_half_screen; uniform float u_width; uniform float u_center_w; uniform float u_near_fade;
out vec4 v_color; out float v_across; out float v_half_width;
const int POINTS = ${TRAIL_POINTS};
const int SLOTS = ${SLOTS};
void main() {
  int j = gl_InstanceID % SLOTS;
  int n = int(a_trail.x + 0.5);
  vec3 p0 = a_p0, p1 = a_p1;
  float f0, f1;
  if (j == POINTS) {
    p0 = a_last; p1 = a_head;
    f0 = float(n) / float(n + 1); f1 = 1.0;
  } else {
    int order = (j - int(a_trail.y + 0.5) + n + 2 * POINTS) % POINTS;
    f0 = float(order + 1) / float(n + 1); f1 = float(order + 2) / float(n + 1);
    if (order + 1 >= n) n = 0;
  }
  vec4 c0 = u_matrix * vec4(p0, 1.0), c1 = u_matrix * vec4(p1, 1.0);
  if (n == 0 || c0.w <= 0.0 || c1.w <= 0.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
  vec2 s0 = c0.xy / c0.w * u_half_screen, s1 = c1.xy / c1.w * u_half_screen, d = s1 - s0;
  float len = length(d); d = len > 0.001 ? d / len : vec2(1.0, 0.0);
  float t = a_corner.x; vec4 c = mix(c0, c1, t); float f = mix(f0, f1, t);
  float w = 0.5 * u_width * (0.45 + 0.55 * f) * clamp(u_center_w / c.w, 0.6, 1.4);
  c.xy += vec2(-d.y, d.x) * a_corner.y * (w + 1.0) / u_half_screen * c.w;
  gl_Position = c; v_color = vec4(a_color.rgb, a_color.a * f); v_across = a_corner.y * (w + 1.0); v_half_width = w;
  v_color *= u_near_fade > 0.0 ? smoothstep(0.5 * u_near_fade, u_near_fade, c.w / u_center_w) : 1.0;
}`
/** El borde, suavizado un píxel; el color, con el alfa premultiplicado, como mezcla MapLibre. */
const FRAGMENT = `#version 300 es
precision mediump float;
in vec4 v_color; in float v_across; in float v_half_width;
out vec4 frag_color;
void main() {
  float a = v_color.a * clamp(v_half_width + 0.5 - abs(v_across), 0.0, 1.0);
  if (a <= 0.0) discard;
  frag_color = vec4(v_color.rgb * a, a);
}`
/** Cómo se leen los búferes, [atributo, floats, byte]: los puntos de la estela (3 floats), el j y, un punto después,
 *  el j + 1; y lo de cada partícula (`STATE`), una vez por partícula: el color con la opacidad detrás, y los puntos de
 *  la estela con el siguiente hueco detrás. */
const POINT_ATTRIBUTES: [string, number, number][] = [
  ['a_p0', 3, 0],
  ['a_p1', 3, 12],
]
const STATE_ATTRIBUTES: [string, number, number][] = [
  ['a_color', 4, STATE.color * 4],
  ['a_trail', 2, STATE.filled * 4],
  ['a_last', 3, STATE.last * 4],
  ['a_head', 3, STATE.head * 4],
]
const POINT_BYTES = 3 * 4
const STATE_BYTES = STATE_FLOATS * 4

/** Las dos capas del viento para `map.addLayer`: `ground`, a 10 m, pegada al relieve; `aloft`, a ~1.500 m. Se
 *  encienden y apagan con su visibilidad (`setLayoutProperty`). `getWind` se pide en cada fotograma y da la malla de la
 *  hora que toca (`viento.json`, o la de un paso de la línea de tiempo); null, no se dibuja nada. Con otra hora (otros
 *  nodos u otro campo), las partículas empiezan de cero; la misma hora en otro objeto (`{ ...malla }`), no. */
export function createWindLayers(getWind: () => WindGrid | null): {
  ground: CustomLayerInterface
  aloft: CustomLayerInterface
} {
  return { ground: new WindLayer(WIND_GROUND, GROUND, getWind), aloft: new WindLayer(WIND_ALOFT, ALOFT, getWind) }
}

/** La cámara y el viento de un fotograma. */
interface View {
  map: MapLibreMap
  wind: WindGrid
  /** De Mercator a clip, y su inversa. */
  matrix: Mat4
  inverse: Mat4
  center: LngLat
  /** El alto del mapa, en px de CSS. */
  height: number
  /** Las distancias de la cámara a sus planos cercano y lejano. */
  near: number
  far: number
}

/** Dónde van las partículas de una capa en un fotograma: el punto del centro de la vista a su altura (null si no se
 *  sabe), dónde nacen y a qué altura van. */
interface SurfaceFrame {
  center: [number, number, number] | null
  spawn(): [number, number] | null
  altitude(x: number, y: number, lat: number): number
}

/** La superficie de una capa: la de cada fotograma; null, en este no se dibuja. */
type Surface = (view: View) => SurfaceFrame | null

const toLonLat = (at: number[] | null): [number, number] | null => (at ? [lonOf(at[0]!), latOf(at[1]!)] : null)
const randomNdc = () => Math.random() * 2 - 1

/** La del viento a 10 m: pegada al relieve, en 3D, con la exageración que pinta MapLibre en ese momento (crece al
 *  inclinar la cámara); sin relieve, el plano a 0 m. Nacen donde la cámara ve el relieve. */
function reliefSurface(): Surface {
  let relief: ReliefHeights | null = null
  return ({ map, wind, inverse, center }) => {
    let heightAt: ((x: number, y: number) => number) | null = null
    if (map.terrain) {
      relief ??= new ReliefHeights(terrainTiles(map))
      void relief.load(gridBox(wind))
      heightAt = relief.heightAt
    }
    const exaggeration = map.terrain?.exaggeration ?? 0
    /** De metros del relieve a unidades de Mercator, con la exageración. */
    const metersToZ = mercZ(exaggeration, center.lat)
    return {
      center: rayToRelief(inverse, 0, 0, heightAt, metersToZ),
      spawn: () => toLonLat(rayToRelief(inverse, randomNdc(), randomNdc(), heightAt, metersToZ)),
      altitude: heightAt ? (x, y, lat) => mercZ(heightAt(x, y) * exaggeration + ABOVE_RELIEF, lat) : () => 0,
    }
  }
}

/** La del viento a ~1.500 m: un plano a `meters` sobre el nivel del mar, exagerados como el relieve en 3D, también en
 *  2D, como en la maqueta. Si la cámara baja de él, no se dibuja. Nacen por debajo del horizonte. */
function planeSurface(meters: number): Surface {
  const exaggerated = meters * EXAGGERATION
  return ({ map, inverse, center, height, near, far }) => {
    const z = mercZ(exaggerated, center.lat)
    if (cameraZ(inverse, near, far) <= z) return null
    const horizon = horizonY(height, map.getPitch(), map.getVerticalFieldOfView())
    const top = Math.min(Math.max(horizon + BELOW_HORIZON, 0), height - 1)
    return {
      center: [mercX(center.lng), mercY(center.lat), z],
      spawn: () => {
        const y = top + Math.random() * (height - top)
        return toLonLat(pointOnPlane(inverse, randomNdc(), 1 - (2 * y) / height, z))
      },
      altitude: (_x, _y, lat) => mercZ(exaggerated, lat),
    }
  }
}

interface Gpu {
  program: WebGLProgram
  uniforms: Record<'matrix' | 'halfScreen' | 'width' | 'centerW' | 'nearFade', WebGLUniformLocation | null>
  quad: WebGLBuffer
  points: WebGLBuffer
  states: WebGLBuffer
  vao: WebGLVertexArrayObject
}

class WindLayer implements CustomLayerInterface {
  readonly type = 'custom'
  readonly renderingMode = '3d'
  readonly id: string
  private readonly style: WindStyle
  private readonly getWind: () => WindGrid | null
  private readonly particles: Particles
  private readonly surface: Surface
  private map: MapLibreMap | null = null
  private gpu: Gpu | null = null
  /** La matriz de la GPU, relativa al centro de la malla del viento. */
  private readonly relative = new Float32Array(16)

  constructor(id: string, style: WindStyle, getWind: () => WindGrid | null) {
    this.id = id
    this.style = style
    this.getWind = getWind
    this.particles = new Particles(style)
    this.surface = style.altitude === null ? reliefSurface() : planeSurface(style.altitude)
  }

  onAdd(map: MapLibreMap, gl: WebGL2RenderingContext): void {
    this.map = map
    const program = link(gl)
    const buffer = (data: Float32Array, usage: GLenum) => {
      const created = gl.createBuffer()
      gl.bindBuffer(gl.ARRAY_BUFFER, created)
      gl.bufferData(gl.ARRAY_BUFFER, data, usage)
      return created
    }
    const quad = buffer(new Float32Array([0, -1, 0, 1, 1, -1, 1, 1]), gl.STATIC_DRAW)
    const points = buffer(this.particles.points, gl.DYNAMIC_DRAW)
    const states = buffer(this.particles.states, gl.DYNAMIC_DRAW)
    const vao = gl.createVertexArray()
    gl.bindVertexArray(vao)
    const read = (from: WebGLBuffer, attributes: [string, number, number][], stride: number, divisor: number) => {
      gl.bindBuffer(gl.ARRAY_BUFFER, from)
      for (const [name, floats, byte] of attributes) {
        const at = gl.getAttribLocation(program, name)
        gl.enableVertexAttribArray(at)
        gl.vertexAttribPointer(at, floats, gl.FLOAT, false, stride, byte)
        gl.vertexAttribDivisor(at, divisor)
      }
    }
    read(quad, [['a_corner', 2, 0]], 0, 0)
    read(points, POINT_ATTRIBUTES, POINT_BYTES, 1)
    read(states, STATE_ATTRIBUTES, STATE_BYTES, SLOTS)
    gl.bindVertexArray(null)
    const uniform = (name: string) => gl.getUniformLocation(program, name)
    this.gpu = {
      program,
      uniforms: {
        matrix: uniform('u_matrix'),
        halfScreen: uniform('u_half_screen'),
        width: uniform('u_width'),
        centerW: uniform('u_center_w'),
        nearFade: uniform('u_near_fade'),
      },
      quad,
      points,
      states,
      vao,
    }
  }

  onRemove(_map: MapLibreMap, gl: WebGL2RenderingContext): void {
    const gpu = this.gpu
    if (!gpu) return
    gl.deleteVertexArray(gpu.vao)
    for (const buffer of [gpu.quad, gpu.points, gpu.states]) gl.deleteBuffer(buffer)
    gl.deleteProgram(gpu.program)
    this.gpu = null
    this.map = null
  }

  render(gl: WebGL2RenderingContext, args: CustomRenderMethodInput): void {
    const { map, gpu, style, particles } = this
    const wind = this.getWind()
    if (!map || !gpu || !wind) return
    const matrix = args.defaultProjectionData.mainMatrix
    const inverse = invert(matrix)
    if (!inverse) return
    // El tamaño del mapa, del búfer de dibujo: leerlo de la página en cada fotograma la obliga a recolocarse
    const pixelRatio = map.getPixelRatio()
    const [width, height] = [gl.drawingBufferWidth / pixelRatio, gl.drawingBufferHeight / pixelRatio]
    const center = map.getCenter()
    const surface = this.surface({ map, wind, matrix, inverse, center, height, near: args.nearZ, far: args.farZ })
    if (!surface) return

    // Lo que avanza un píxel, a la distancia de las partículas en el centro de la vista
    const seaW = apply(matrix, mercX(center.lng), mercY(center.lat), 0)[3]
    const centerW = surface.center ? apply(matrix, ...surface.center)[3] : seaW
    const zoom = map.getZoom()
    const count = particleCount(style, width, height)
    const { first, end } = particles.step({
      now: performance.now(),
      zoom,
      count,
      wind,
      degreesPerPixel: degreesPerPixel(zoom, centerW, seaW),
      matrix,
      spawn: surface.spawn,
      altitude: surface.altitude,
    })

    // La matriz, relativa al centro de la malla del viento, como las posiciones de la GPU: así no tiemblan en Float32
    const [ox, oy] = particles.origin
    const relative = this.relative
    relative.set(matrix)
    for (let r = 0; r < 4; r++) relative[12 + r] = matrix[r]! * ox + matrix[4 + r]! * oy + matrix[12 + r]!
    gl.useProgram(gpu.program)
    gl.uniformMatrix4fv(gpu.uniforms.matrix, false, relative)
    gl.uniform2f(gpu.uniforms.halfScreen, gl.drawingBufferWidth / 2, gl.drawingBufferHeight / 2)
    gl.uniform1f(gpu.uniforms.width, style.width * pixelRatio)
    gl.uniform1f(gpu.uniforms.centerW, centerW)
    gl.uniform1f(gpu.uniforms.nearFade, style.nearFade)
    // Solo lo que ha cambiado (con 0 de largo, WebGL subiría el resto del búfer)
    if (end > first) {
      gl.bindBuffer(gl.ARRAY_BUFFER, gpu.points)
      gl.bufferSubData(gl.ARRAY_BUFFER, first * SLOTS * POINT_BYTES, particles.points, first * SLOTS * 3, (end - first) * SLOTS * 3)
      gl.bindBuffer(gl.ARRAY_BUFFER, gpu.states)
      gl.bufferSubData(gl.ARRAY_BUFFER, first * STATE_BYTES, particles.states, first * STATE_FLOATS, (end - first) * STATE_FLOATS)
    }
    // Sin escribir la profundidad: las estelas no se tapan entre sí. La mezcla (alfa premultiplicado) y la prueba de
    // profundidad con el relieve las pone MapLibre.
    gl.depthMask(false)
    gl.bindVertexArray(gpu.vao)
    gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, count * SLOTS)
    gl.bindVertexArray(null)
    map.triggerRepaint()
  }
}

/** El programa de las estelas. */
function link(gl: WebGL2RenderingContext): WebGLProgram {
  const program = gl.createProgram()
  for (const [type, source] of [
    [gl.VERTEX_SHADER, VERTEX],
    [gl.FRAGMENT_SHADER, FRAGMENT],
  ] as const) {
    const shader = gl.createShader(type)
    if (!shader) throw new Error('El viento: WebGL no crea el shader.')
    gl.shaderSource(shader, source)
    gl.compileShader(shader)
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS))
      throw new Error(`El viento: el shader no compila: ${gl.getShaderInfoLog(shader)}`)
    gl.attachShader(program, shader)
  }
  gl.linkProgram(program)
  if (!gl.getProgramParameter(program, gl.LINK_STATUS))
    throw new Error(`El viento: el programa no enlaza: ${gl.getProgramInfoLog(program)}`)
  return program
}
