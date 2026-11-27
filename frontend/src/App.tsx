import { AnimatePresence, motion } from 'motion/react'
import { NavLink, Route, Routes, useLocation } from 'react-router-dom'

import Analyse from './pages/Analyse'
import Historique from './pages/Historique'
import Statistiques from './pages/Statistiques'

const LIENS = [
  { chemin: '/', libelle: 'Analyse' },
  { chemin: '/historique', libelle: 'Historique' },
  { chemin: '/statistiques', libelle: 'Statistiques' },
]

export default function App() {
  const location = useLocation()
  const { pathname } = location

  return (
    <div className="application">
      <header className="entete">
        <div className="entete-contenu">
          <NavLink to="/" className="marque" aria-label="assistant-soc, accueil">
            assistant<span>-soc</span>
          </NavLink>

          <nav className="navigation" aria-label="Navigation principale">
            {LIENS.map((lien) => {
              const actif =
                lien.chemin === '/' ? pathname === '/' : pathname.startsWith(lien.chemin)
              return (
                <NavLink
                  key={lien.chemin}
                  to={lien.chemin}
                  className={`lien-nav${actif ? ' actif' : ''}`}
                  aria-current={actif ? 'page' : undefined}
                >
                  {lien.libelle}
                  {actif && (
                    <motion.span
                      layoutId="soulignement-navigation"
                      className="soulignement"
                      transition={{ type: 'spring', stiffness: 420, damping: 34 }}
                    />
                  )}
                </NavLink>
              )
            })}
          </nav>
        </div>
      </header>

      <AnimatePresence mode="wait">
        <motion.main
          key={pathname}
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -8 }}
          transition={{ duration: 0.22, ease: 'easeOut' }}
        >
          <Routes location={location}>
            <Route path="/" element={<Analyse />} />
            <Route path="/historique" element={<Historique />} />
            <Route path="/statistiques" element={<Statistiques />} />
          </Routes>
        </motion.main>
      </AnimatePresence>
    </div>
  )
}
