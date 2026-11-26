import type { RefObject } from 'react'

/** Los atajos de teclado, en la ayuda (`?`). Los de la pantalla los atiende App; los del mapa, el
 *  mapa. */
const SHORTCUTS: [keys: string[], what: string][] = [
  [['O'], 'Abrir un resultado o analizar un par'],
  [['/'], 'Buscar un núcleo, una carretera o una zona'],
  [['1', '2', '3'], 'Zonas, núcleos y carreteras'],
  [['P'], 'Parte y comunicado'],
  [['T'], '2D | 3D'],
  [['H'], 'Vista inicial'],
  [['L'], 'Capas'],
  [['F'], 'Fondo'],
  [['C'], 'Comparar con cortina'],
  [['←', '→'], 'Línea de tiempo: paso anterior o siguiente'],
  [['Espacio'], 'Reproducir la línea de tiempo'],
  [['Esc'], 'Cerrar la ficha o el panel'],
  [['?'], 'Esta ayuda'],
]

/** La ayuda de los atajos, en medio de la pantalla. */
export function Help({ onClose, helpRef }: { onClose: () => void; helpRef: RefObject<HTMLDivElement | null> }) {
  return (
    <div ref={helpRef} className="help glass hud" role="dialog" aria-label="Atajos de teclado">
      <div className="section-head">
        <span className="caps">Atajos de teclado</span>
        <button type="button" className="icon-btn" aria-label="Cerrar la ayuda" onClick={onClose}>
          ✕
        </button>
      </div>
      <table>
        <tbody>
          {SHORTCUTS.map(([keys, what]) => (
            <tr key={what}>
              <td>
                {keys.map((k, i) => (
                  <span key={k}>
                    {i > 0 && ' · '}
                    <kbd>{k}</kbd>
                  </span>
                ))}
              </td>
              <td>{what}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
