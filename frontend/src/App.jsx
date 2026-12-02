import { NavLink, Navigate, Route, Routes } from 'react-router-dom'
import DetailAlerte from './pages/DetailAlerte'
import ListeAlertes from './pages/ListeAlertes'
import PageIntrouvable from './pages/PageIntrouvable'
import Statistiques from './pages/Statistiques'
import './App.css'

// Pour ajouter une page : un fichier dans src/pages/, une <Route> ci-dessous,
// et un <NavLink> dans le menu si elle doit y apparaître (voir docs/frontend.md).
function App() {
  return (
    <>
      <header className="barre">
        <span className="logo">
          <svg
            width="20"
            height="22"
            viewBox="0 0 20 22"
            fill="none"
            stroke="#2EE6D6"
            strokeWidth="1.8"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            <path d="M10 1.5 18 4.5V10c0 5-3.4 8.6-8 10.5C5.4 18.6 2 15 2 10V4.5z" />
            <circle cx="10" cy="10.5" r="2.2" fill="#2EE6D6" stroke="none" />
          </svg>
          CyberSentinel
        </span>
        <nav aria-label="Navigation principale">
          <NavLink to="/alertes">Alertes</NavLink>
          <NavLink to="/statistiques">Statistiques</NavLink>
        </nav>
      </header>

      <main className="contenu">
        <Routes>
          <Route path="/" element={<Navigate to="/alertes" replace />} />
          <Route path="/alertes" element={<ListeAlertes />} />
          <Route path="/alertes/:id" element={<DetailAlerte />} />
          <Route path="/statistiques" element={<Statistiques />} />
          <Route path="*" element={<PageIntrouvable />} />
        </Routes>
      </main>
    </>
  )
}

export default App