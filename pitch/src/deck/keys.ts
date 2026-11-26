/** Lo que hace una tecla en la presentación. `swallow` no hace nada, pero no deja que llegue al navegador. */
export type DeckAction = 'next' | 'previous' | 'first' | 'last' | 'fullscreen' | 'free' | 'stats' | 'swallow'

/** Lo que mira `deckKey` de un `KeyboardEvent`. */
export interface KeyPress {
  key: string
  repeat: boolean
  ctrlKey: boolean
  metaKey: boolean
  altKey: boolean
}

const ACTIONS: Record<string, DeckAction> = {
  ArrowRight: 'next',
  ArrowDown: 'next',
  PageDown: 'next',
  ' ': 'next',
  Enter: 'next',
  ArrowLeft: 'previous',
  ArrowUp: 'previous',
  PageUp: 'previous',
  Backspace: 'previous',
  Home: 'first',
  End: 'last',
  f: 'fullscreen',
  c: 'free',
  s: 'stats',
}

/**
 * Teclado y mando de presentaciones (los mandos mandan AvPág/RePág o las flechas, y algunos, F5). Con la
 * tecla pulsada no se repite: un toque de más no salta diapositivas. F5 no recarga ni sale de pantalla
 * completa. Las letras valen en mayúscula. Lo que no es de la presentación (null) sigue al navegador.
 */
export function deckKey(e: KeyPress): DeckAction | null {
  if (e.key === 'F5') return 'swallow'
  if (e.ctrlKey || e.metaKey || e.altKey) return null
  const action = ACTIONS[e.key.length === 1 ? e.key.toLowerCase() : e.key]
  if (!action) return null
  return e.repeat ? 'swallow' : action
}
