import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
// the extension, as where names differ only in case ./Remote is remote.ts's too
import Remote from './Remote.jsx'
import './remote.css'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Remote />
  </StrictMode>,
)
