import { useFrame } from '@react-three/fiber'
import { useEffect, useMemo, useRef } from 'react'
import type { Mesh } from 'three'
import { useDeck } from '../deck/deck'
import type { SmokeField } from './smokeField'
import { createSmokeMaterial } from './smokeMaterial'
import { SMOKE_BOX } from './smokeVolume'
import { smokeGone, type SweepUniforms } from './sweep'

/**
 * El penacho de humo del 26 jul, a partir de lo montado en `useSmokeField`. Cuando la línea de barrido
 * ha pasado ya por toda su caja, no se pinta: no queda humo y así no cuesta nada.
 */
export function Smoke({ field, sweep }: { field: SmokeField; sweep: SweepUniforms }) {
  const { time } = useDeck()
  const mesh = useRef<Mesh>(null)
  const material = useMemo(() => createSmokeMaterial(field, sweep), [field, sweep])
  useEffect(() => () => material.dispose(), [material])
  useFrame(() => {
    material.uniforms.uTime!.value = time()
    if (mesh.current) mesh.current.visible = !smokeGone(sweep)
  })
  const center = SMOKE_BOX.min.clone().add(SMOKE_BOX.max).multiplyScalar(0.5)
  const size = SMOKE_BOX.max.clone().sub(SMOKE_BOX.min)
  return (
    <mesh ref={mesh} position={center} material={material} renderOrder={3}>
      <boxGeometry args={[size.x, size.y, size.z]} />
    </mesh>
  )
}
