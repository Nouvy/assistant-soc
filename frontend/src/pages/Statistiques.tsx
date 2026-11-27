import { motion } from 'motion/react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { lireStatistiques, type Statistiques as Donnees } from '../api'

const COULEURS: Record<string, string> = {
  HIGH: '#a33a2a',
  MEDIUM: '#b07d1e',
  LOW: '#4b7a4b',
  INCERTAIN: '#8c8375',
  ollama: '#8a6d3b',
  gemini: '#3f5f7a',
}

const AXE = { fill: '#6b655c', fontSize: 12 }
const GRILLE = '#e2dcd1'
const INFOBULLE = {
  background: '#fffdf8',
  border: '1px solid #e2dcd1',
  borderRadius: 8,
  fontSize: 12,
  color: '#1f1d1a',
}

function formaterNombre(valeur: number): string {
  return new Intl.NumberFormat('fr-FR').format(valeur)
}

function formaterDate(valeur: string): string {
  const date = new Date(valeur)
  return Number.isNaN(date.getTime())
    ? valeur
    : date.toLocaleDateString('fr-FR', { day: '2-digit', month: 'short' })
}

export default function Statistiques() {
  const [donnees, setDonnees] = useState<Donnees | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const [chargement, setChargement] = useState(true)

  useEffect(() => {
    let annule = false
    lireStatistiques()
      .then((reponse) => {
        if (!annule) {
          setDonnees(reponse)
          setErreur(null)
        }
      })
      .catch((probleme: unknown) => {
        if (!annule) {
          setErreur(probleme instanceof Error ? probleme.message : String(probleme))
        }
      })
      .finally(() => {
        if (!annule) setChargement(false)
      })
    return () => {
      annule = true
    }
  }, [])

  const severites = donnees
    ? Object.entries(donnees.par_severite)
        .filter(([, valeur]) => valeur > 0)
        .map(([nom, valeur]) => ({ nom, valeur }))
    : []

  const fournisseurs = donnees
    ? Object.entries(donnees.par_provider).map(([nom, valeur]) => ({ nom, valeur }))
    : []

  const cartes = donnees
    ? [
        { libelle: 'Tickets analysés', valeur: formaterNombre(donnees.total_tickets) },
        { libelle: 'Analyses lancées', valeur: formaterNombre(donnees.analyses) },
        { libelle: 'Échecs', valeur: formaterNombre(donnees.echecs) },
        {
          libelle: 'Confiance moyenne',
          valeur:
            donnees.confiance_moyenne === null
              ? '—'
              : `${Math.round(donnees.confiance_moyenne * 100)} %`,
        },
        {
          libelle: 'Durée moyenne',
          valeur:
            donnees.duree_moyenne_ms === null
              ? '—'
              : `${(donnees.duree_moyenne_ms / 1000).toFixed(1)} s`,
        },
        {
          libelle: 'Tokens consommés',
          valeur: formaterNombre(donnees.tokens_in + donnees.tokens_out),
        },
      ]
    : []

  return (
    <section className="page-large">
      <header className="page-entete">
        <div>
          <h1>Statistiques</h1>
          <p className="sous-titre">
            Vue d’ensemble des tickets classés : sévérités, modèles, évolution et hôtes les plus
            exposés.
          </p>
        </div>
      </header>

      {erreur !== null && (
        <div id="erreur" role="alert">
          {erreur}
        </div>
      )}

      {chargement && <p className="indice">Calcul des statistiques…</p>}

      {!chargement && donnees !== null && donnees.total_tickets === 0 && (
        <div className="vide">
          <p>
            Aucun ticket analysé pour l’instant : les graphiques apparaîtront après une analyse.
          </p>
          <Link to="/">Lancer une analyse</Link>
        </div>
      )}

      {donnees !== null && donnees.total_tickets > 0 && (
        <>
          <div className="grille-chiffres">
            {cartes.map((carte, index) => (
              <motion.div
                key={carte.libelle}
                className="carte-chiffre"
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.25, delay: index * 0.04 }}
              >
                <span className="chiffre">{carte.valeur}</span>
                <span className="libelle-chiffre">{carte.libelle}</span>
              </motion.div>
            ))}
          </div>

          <div className="grille-graphiques">
            <motion.section
              className="panneau"
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.3, delay: 0.05 }}
            >
              <h2>Répartition par sévérité</h2>
              <ResponsiveContainer width="100%" height={260}>
                <PieChart>
                  <Pie
                    data={severites}
                    dataKey="valeur"
                    nameKey="nom"
                    innerRadius={58}
                    outerRadius={92}
                    paddingAngle={2}
                  >
                    {severites.map((entree) => (
                      <Cell key={entree.nom} fill={COULEURS[entree.nom] ?? '#8c8375'} />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={INFOBULLE} />
                </PieChart>
              </ResponsiveContainer>
              <ul className="legende">
                {severites.map((entree) => (
                  <li key={entree.nom}>
                    <span
                      className="pastille-couleur"
                      style={{ background: COULEURS[entree.nom] ?? '#8c8375' }}
                    />
                    {entree.nom}
                    <strong>{entree.valeur}</strong>
                  </li>
                ))}
              </ul>
            </motion.section>

            <motion.section
              className="panneau"
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.3, delay: 0.1 }}
            >
              <h2>Tickets par modèle</h2>
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={fournisseurs}>
                  <CartesianGrid stroke={GRILLE} vertical={false} />
                  <XAxis dataKey="nom" tick={AXE} axisLine={false} tickLine={false} />
                  <YAxis tick={AXE} axisLine={false} tickLine={false} allowDecimals={false} />
                  <Tooltip contentStyle={INFOBULLE} cursor={{ fill: '#f1ece1' }} />
                  <Bar dataKey="valeur" radius={[6, 6, 0, 0]} maxBarSize={70}>
                    {fournisseurs.map((entree) => (
                      <Cell key={entree.nom} fill={COULEURS[entree.nom] ?? '#8a6d3b'} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </motion.section>

            <motion.section
              className="panneau panneau-large"
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.3, delay: 0.15 }}
            >
              <h2>Évolution des analyses</h2>
              <ResponsiveContainer width="100%" height={280}>
                <AreaChart data={donnees.par_jour}>
                  <CartesianGrid stroke={GRILLE} vertical={false} />
                  <XAxis
                    dataKey="date"
                    tick={AXE}
                    axisLine={false}
                    tickLine={false}
                    tickFormatter={formaterDate}
                  />
                  <YAxis tick={AXE} axisLine={false} tickLine={false} allowDecimals={false} />
                  <Tooltip
                    contentStyle={INFOBULLE}
                    labelFormatter={(valeur) => formaterDate(String(valeur))}
                  />
                  <Area
                    type="monotone"
                    dataKey="HIGH"
                    name="HIGH"
                    stackId="1"
                    stroke={COULEURS.HIGH}
                    fill={COULEURS.HIGH}
                    fillOpacity={0.35}
                  />
                  <Area
                    type="monotone"
                    dataKey="MEDIUM"
                    name="MEDIUM"
                    stackId="1"
                    stroke={COULEURS.MEDIUM}
                    fill={COULEURS.MEDIUM}
                    fillOpacity={0.3}
                  />
                  <Area
                    type="monotone"
                    dataKey="LOW"
                    name="LOW"
                    stackId="1"
                    stroke={COULEURS.LOW}
                    fill={COULEURS.LOW}
                    fillOpacity={0.3}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </motion.section>

            <motion.section
              className="panneau"
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.3, delay: 0.2 }}
            >
              <h2>Hôtes les plus exposés</h2>
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={donnees.top_hotes} layout="vertical">
                  <CartesianGrid stroke={GRILLE} horizontal={false} />
                  <XAxis
                    type="number"
                    tick={AXE}
                    axisLine={false}
                    tickLine={false}
                    allowDecimals={false}
                  />
                  <YAxis
                    type="category"
                    dataKey="hote"
                    tick={AXE}
                    axisLine={false}
                    tickLine={false}
                    width={110}
                  />
                  <Tooltip contentStyle={INFOBULLE} cursor={{ fill: '#f1ece1' }} />
                  <Bar dataKey="tickets" radius={[0, 6, 6, 0]} fill="#8a6d3b" maxBarSize={18} />
                </BarChart>
              </ResponsiveContainer>
            </motion.section>

            <motion.section
              className="panneau"
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.3, delay: 0.25 }}
            >
              <h2>Catégories d’alerte</h2>
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={donnees.top_categories}>
                  <CartesianGrid stroke={GRILLE} vertical={false} />
                  <XAxis
                    dataKey="categorie"
                    tick={{ ...AXE, fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                    interval={0}
                    angle={-18}
                    textAnchor="end"
                    height={60}
                  />
                  <YAxis tick={AXE} axisLine={false} tickLine={false} allowDecimals={false} />
                  <Tooltip contentStyle={INFOBULLE} cursor={{ fill: '#f1ece1' }} />
                  <Bar dataKey="tickets" radius={[6, 6, 0, 0]} fill="#b07d1e" maxBarSize={48} />
                </BarChart>
              </ResponsiveContainer>
            </motion.section>
          </div>

          {donnees.par_fichier.length > 0 && (
            <section className="panneau panneau-large">
              <h2>Par jeu de tickets</h2>
              <div className="tableau-jeux">
                {donnees.par_fichier.map((entree) => (
                  <div key={entree.fichier} className="ligne-jeu">
                    <span>{entree.fichier}</span>
                    <strong>{formaterNombre(entree.tickets)} tickets</strong>
                  </div>
                ))}
              </div>
            </section>
          )}
        </>
      )}
    </section>
  )
}
