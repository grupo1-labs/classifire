import { useEffect, useState } from 'react'

import type { Margin } from './view'

/** Lo que tapa la interfaz del visor: las variables `--cromo-*` de `:root`, que pone la pantalla y cambia con
 *  el evento `cromo`. Sin ellas (en las pruebas), nada. */
function read(): Margin {
  const style = getComputedStyle(document.documentElement)
  const px = (name: string) => Number.parseFloat(style.getPropertyValue(name)) || 0
  return {
    top: px('--cromo-arriba'),
    right: px('--cromo-derecha'),
    bottom: px('--cromo-abajo'),
    left: px('--cromo-izquierda'),
  }
}

export function useChromeMargin(): Margin {
  const [margin, setMargin] = useState(read)
  useEffect(() => {
    const update = () =>
      setMargin((current) => {
        const next = read()
        const same = (Object.keys(next) as (keyof Margin)[]).every((k) => next[k] === current[k])
        return same ? current : next
      })
    update()
    window.addEventListener('cromo', update)
    return () => window.removeEventListener('cromo', update)
  }, [])
  return margin
}
