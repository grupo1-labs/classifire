// La cortina de Comparar: dónde está, en fracción del ancho del mapa, y qué parte del segundo mapa se ve. Con
// los mismos topes y teclas que la del visor (`viewer/Viewer.tsx`).

/** La cortina se queda a un 5 % de cada borde, como en la maqueta: el asa no se sale. */
const EDGE = 0.05
/** Lo que la mueve cada pulsación de una flecha, como en el visor. */
const KEY_STEP = 0.05

const clamp = (fraction: number) => Math.min(1 - EDGE, Math.max(EDGE, fraction))

/** Dónde va la línea, en px enteros desde el borde izquierdo del mapa, y el recorte del segundo mapa: solo se ve a la
 *  derecha de la línea. Los dos con el mismo px, para que el corte quede justo debajo de ella. */
export function curtainCut(fraction: number, width: number): { x: number; clipPath: string } {
  const x = Math.round(fraction * width)
  return { x, clipPath: `inset(0 0 0 ${x}px)` }
}

/** La cortina con el puntero (ratón o dedo) en `clientX`; `box`, la caja del mapa en la pantalla. */
export function curtainAtPointer(clientX: number, box: { left: number; width: number }): number {
  return clamp((clientX - box.left) / box.width)
}

/** La cortina tras pulsar `key` con el asa enfocada: ← y ↓ la mueven a la izquierda, → y ↑ a la derecha, e Inicio y
 *  Fin la llevan a cada borde. null si la tecla no es suya. */
export function curtainAfterKey(fraction: number, key: string): number | null {
  const next: Record<string, number> = {
    ArrowLeft: fraction - KEY_STEP,
    ArrowDown: fraction - KEY_STEP,
    ArrowRight: fraction + KEY_STEP,
    ArrowUp: fraction + KEY_STEP,
    Home: 0,
    End: 1,
  }
  return Object.hasOwn(next, key) ? clamp(next[key]!) : null
}
