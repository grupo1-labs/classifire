// Las fuentes de la maqueta del cliente final y de la app, en local (index.css dice cuál es cada una).
import '@fontsource/barlow/latin-300.css'
import '@fontsource/barlow/latin-400.css'
import '@fontsource/barlow/latin-500.css'
import '@fontsource/barlow/latin-600.css'
import '@fontsource/barlow/latin-700.css'
import '@fontsource/barlow-semi-condensed/latin-500.css'
import '@fontsource/barlow-semi-condensed/latin-600.css'
import '@fontsource/barlow-semi-condensed/latin-700.css'
import '@fontsource/ibm-plex-mono/latin-400.css'
import '@fontsource/ibm-plex-mono/latin-500.css'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { Object3D } from 'three'

import App from './App'
import './index.css'

// Z arriba, como en Blender: los planos de construir.py se portan sin cambiar los ejes. Tiene que
// ir antes de que se creen la cámara y las luces, que copian este valor al nacer.
Object3D.DEFAULT_UP.set(0, 0, 1)

const root = document.getElementById('root')
if (!root) throw new Error('Falta #root en index.html')
createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
