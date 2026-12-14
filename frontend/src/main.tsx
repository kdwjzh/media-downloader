import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import './i18n'
import App from './App.tsx'
import { followTheme } from './stores/settings'
import { start } from './stores/start'

// Outside React: the stores keep listening even if the whole screen breaks.
start()
followTheme()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
