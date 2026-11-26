import { type RefObject, useMemo, useState } from 'react'

import { SearchIcon } from '@/icons/BearingArrow'

/** Algo que se puede buscar y elegir: un núcleo, una carretera o una zona. */
export interface SearchItem {
  /** Único en la lista. */
  key: string
  name: string
  /** A la derecha, en pequeño: la distancia o «zona». */
  detail: string
  /** Lo que pasa al elegirlo. */
  choose: () => void
}

/** Sin tildes ni mayúsculas: «avila» encuentra «Ávila». */
const plain = (text: string) =>
  text
    .toLowerCase()
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '')

/** La búsqueda de la barra de arriba (`/`): núcleos, carreteras (por su código o su nombre) y zonas. Con Intro elige
 *  el primero; con Esc se vacía. */
export function Search({ items, inputRef }: { items: SearchItem[]; inputRef: RefObject<HTMLInputElement | null> }) {
  const [query, setQuery] = useState('')
  const found = useMemo(() => {
    const q = plain(query.trim())
    return q ? items.filter((item) => plain(item.name).includes(q)).slice(0, 8) : []
  }, [items, query])

  function choose(item: SearchItem) {
    setQuery('')
    inputRef.current?.blur()
    item.choose()
  }

  return (
    <label className="search">
      <SearchIcon />
      <input
        ref={inputRef}
        value={query}
        placeholder="Buscar núcleo, carretera o zona"
        aria-label="Buscar núcleo, carretera o zona"
        autoComplete="off"
        onChange={(e) => setQuery(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && found[0]) choose(found[0])
          if (e.key === 'Escape') {
            setQuery('')
            e.currentTarget.blur()
          }
        }}
      />
      <kbd>/</kbd>
      {query.trim() && (
        <div className="search-results glass" role="listbox" aria-label="Resultados">
          {found.length ? (
            found.map((item, i) => (
              <button
                key={item.key}
                type="button"
                role="option"
                aria-selected={i === 0}
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => choose(item)}
              >
                {item.name}
                <small>{item.detail}</small>
              </button>
            ))
          ) : (
            <p>Nada con ese nombre.</p>
          )}
        </div>
      )}
    </label>
  )
}
