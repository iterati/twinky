import { createRoot } from 'react-dom/client'
import Listen from './Listen'

// The DJ page (pages/dj.html) is plain HTML: this puts the web UI's own Listen panel in it, built
// beside the pages as dj-listen.js. The page hands over the way to send twinky a message.
declare global {
  interface Window {
    sendMusic: (message: string) => void
  }
}

createRoot(document.getElementById('listen')!).render(<Listen send={window.sendMusic} />)
