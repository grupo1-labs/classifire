/** Lo que tiene que arder (máscara de fuego por la puerta de los frentes) para que haya llama. */
const BURNING = 0.35

/** Los trazos de menos píxeles que esto se ven como puntitos sueltos: no dan llama. */
const MIN_STROKE = 5

/**
 * Las llamas de los frentes: el eje de lo que arde (`fire` por la puerta `gate`, 0–1), un trazo de un
 * píxel. Una banda que arde da una sola línea (su borde daría dos y, alrededor de una mancha, un
 * lazo), un frente fino se queda entero y los trazos muy cortos se quitan. Fila a fila; 1 donde hay
 * llama.
 */
export function flameLines(fire: Float32Array, gate: Float32Array, width: number, height: number): Float32Array {
  const burning = new Uint8Array(width * height)
  for (let n = 0; n < burning.length; n++) burning[n] = fire[n]! * gate[n]! > BURNING ? 1 : 0
  const axis = skeleton(burning, width)
  const lines = new Float32Array(width * height)
  for (const stroke of strokes(axis, width, height)) {
    if (stroke.length >= MIN_STROKE) for (const n of stroke) lines[n] = 1
  }
  return lines
}

/**
 * El esqueleto de una máscara (Zhang y Suen, 1984): la adelgaza capa a capa hasta un píxel de ancho
 * sin partirla ni acortar sus trazos. Los píxeles del marco no se tocan.
 */
function skeleton(mask: Uint8Array, width: number): Uint8Array {
  const img = mask.slice()
  const height = img.length / width
  let pixels: number[] = []
  for (let y = 1; y < height - 1; y++) {
    for (let x = 1; x < width - 1; x++) if (img[x + width * y]) pixels.push(x + width * y)
  }
  for (let changed = true; changed; ) {
    changed = false
    for (const pass of [0, 1]) {
      const removable = pixels.filter((n) => {
        // los vecinos, de norte en sentido horario
        const p2 = img[n - width]!
        const p3 = img[n - width + 1]!
        const p4 = img[n + 1]!
        const p5 = img[n + width + 1]!
        const p6 = img[n + width]!
        const p7 = img[n + width - 1]!
        const p8 = img[n - 1]!
        const p9 = img[n - width - 1]!
        const neighbours = p2 + p3 + p4 + p5 + p6 + p7 + p8 + p9
        if (neighbours < 2 || neighbours > 6) return false
        // un solo paso de vacío a lleno al dar la vuelta: quitarlo no parte la máscara
        const turns =
          Number(p2 < p3) + Number(p3 < p4) + Number(p4 < p5) + Number(p5 < p6) +
          Number(p6 < p7) + Number(p7 < p8) + Number(p8 < p9) + Number(p9 < p2)
        if (turns !== 1) return false
        return pass === 0 ? !(p2 && p4 && p6) && !(p4 && p6 && p8) : !(p2 && p4 && p8) && !(p2 && p6 && p8)
      })
      for (const n of removable) img[n] = 0
      if (removable.length > 0) {
        changed = true
        pixels = pixels.filter((n) => img[n])
      }
    }
  }
  return img
}

/** Los trazos de un esqueleto: sus grupos de píxeles unidos, también en diagonal. */
function strokes(img: Uint8Array, width: number, height: number): number[][] {
  const seen = new Uint8Array(img.length)
  const found: number[][] = []
  for (let start = 0; start < img.length; start++) {
    if (!img[start] || seen[start]) continue
    const stroke: number[] = []
    const stack = [start]
    seen[start] = 1
    while (stack.length > 0) {
      const n = stack.pop()!
      stroke.push(n)
      const x = n % width
      const y = (n - x) / width
      for (let dy = -1; dy <= 1; dy++) {
        for (let dx = -1; dx <= 1; dx++) {
          const [nx, ny] = [x + dx, y + dy]
          const m = nx + width * ny
          if (nx >= 0 && ny >= 0 && nx < width && ny < height && img[m] && !seen[m]) {
            seen[m] = 1
            stack.push(m)
          }
        }
      }
    }
    found.push(stroke)
  }
  return found
}
