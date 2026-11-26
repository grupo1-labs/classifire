import { useFrame } from '@react-three/fiber'
import { useRef } from 'react'

/**
 * Marca la página como lista (`<html data-ready="true">`) cuando la escena ya ha pintado:
 * `npm run snap` espera a esto para hacer la captura. Va dentro del mismo Suspense que la escena,
 * así que no se monta hasta que han cargado las texturas.
 */
export function Ready() {
  const frames = useRef(0)
  useFrame(() => {
    frames.current += 1
    if (frames.current === 3) document.documentElement.dataset.ready = 'true'
  })
  return null
}
