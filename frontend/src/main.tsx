// Las fuentes del estilo de mando, dentro de la compilación: la app no pide nada a internet para pintar el texto.
import '@fontsource/barlow/latin-300.css'
import '@fontsource/barlow/latin-400.css'
import '@fontsource/barlow/latin-500.css'
import '@fontsource/barlow/latin-600.css'
import '@fontsource/barlow/latin-700.css'
import '@fontsource/barlow-semi-condensed/latin-500.css'
import '@fontsource/barlow-semi-condensed/latin-600.css'
import '@fontsource/ibm-plex-mono/latin-400.css'
import '@fontsource/ibm-plex-mono/latin-500.css'

import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import App from './App'
import './index.css'

const root = document.getElementById('root')
if (!root) throw new Error('Falta #root en index.html')
createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
