import React from 'react'
import ReactDOM from 'react-dom/client'
import './src/styles/tokens.css'
import '@fontsource/marcellus/400.css'
import '@fontsource/alegreya-sans/400.css'
import '@fontsource/alegreya-sans/700.css'
import './src/styles/base.css'
import './src/styles/layout.css'
import './src/styles/pages.css'
import './src/lib/session'
import App from './App.jsx'

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)
