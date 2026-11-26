/** Las paletas de la interfaz, guardadas como temas. Sus tokens están en `index.css`, cada uno en
 *  `[data-theme='<id>']`. La app va fija en la primera, Grafito de mando, que es también la de `:root`: sin selector ni
 *  `data-theme`, como la maqueta v23. Indra claro y Oliva se guardan como alternativos. Los colores de los
 *  datos (fuego, quemado, humo) no son tokens: no cambian con el tema. */
export const THEMES = [
  { id: 'grafito', label: 'Grafito de mando' },
  { id: 'indra-claro', label: 'Indra claro' },
  { id: 'oliva', label: 'Oliva' },
] as const
