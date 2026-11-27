import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import {
  lireHistorique,
  listerFichiers,
  type FichierTickets,
  type HistoriqueResponse,
} from '../api'

const CLASSE_SEVERITE: Record<string, string> = {
  HIGH: 'haut',
  MEDIUM: 'moyen',
  LOW: 'bas',
  INCERTAIN: 'incertain',
}

const PERIODES = [
  { valeur: '7', libelle: '7 derniers jours' },
  { valeur: '30', libelle: '30 derniers jours' },
  { valeur: '90', libelle: '90 derniers jours' },
]

const LIMITE = 25

function formaterDate(valeur: string | null): string {
  if (!valeur) return '—'
  return new Date(valeur).toLocaleString('fr-FR', {
    dateStyle: 'short',
    timeStyle: 'short',
  })
}

function formaterDuree(millisecondes: number): string {
  if (!millisecondes) return '—'
  return millisecondes >= 1000
    ? `${(millisecondes / 1000).toFixed(1)} s`
    : `${millisecondes} ms`
}

export default function Historique() {
  const [recherche, setRecherche] = useState('')
  const [rechercheAppliquee, setRechercheAppliquee] = useState('')
  const [severite, setSeverite] = useState('')
  const [provider, setProvider] = useState('')
  const [fichier, setFichier] = useState('')
  const [statut, setStatut] = useState('')
  const [periode, setPeriode] = useState('')
  const [fichiers, setFichiers] = useState<FichierTickets[]>([])
  const [donnees, setDonnees] = useState<HistoriqueResponse | null>(null)
  const [limite, setLimite] = useState(LIMITE)
  const [chargement, setChargement] = useState(true)
  const [erreur, setErreur] = useState<string | null>(null)
  const [ouvert, setOuvert] = useState<number | null>(null)

  /* La recherche attend une pause de frappe : chaque frappe relancerait une requête. */
  useEffect(() => {
    const minuteur = setTimeout(() => setRechercheAppliquee(recherche.trim()), 300)
    return () => clearTimeout(minuteur)
  }, [recherche])

  useEffect(() => {
    let annule = false
    listerFichiers()
      .then((reponse) => {
        if (!annule) setFichiers(reponse.fichiers)
      })
      .catch(() => {
        /* Le filtre par fichier reste vide si la base ne répond pas. */
      })
    return () => {
      annule = true
    }
  }, [])

  useEffect(() => {
    let annule = false
    setChargement(true)
    const depuis = periode
      ? new Date(Date.now() - Number(periode) * 86_400_000).toISOString()
      : undefined

    lireHistorique({
      recherche: rechercheAppliquee || undefined,
      severite: severite || undefined,
      provider: provider || undefined,
      fichier: fichier || undefined,
      statut: statut || undefined,
      depuis,
      limite,
      offset: 0,
    })
      .then((reponse) => {
        if (annule) return
        setDonnees(reponse)
        setErreur(null)
      })
      .catch((probleme: unknown) => {
        if (annule) return
        setDonnees(null)
        setErreur(probleme instanceof Error ? probleme.message : String(probleme))
      })
      .finally(() => {
        if (!annule) setChargement(false)
      })

    return () => {
      annule = true
    }
  }, [rechercheAppliquee, severite, provider, fichier, statut, periode, limite])

  return (
    <section className="page-large">
      <header className="page-entete">
        <div>
          <h1>Historique des analyses</h1>
          <p className="sous-titre">
            Chaque ticket classé par un modèle, avec sa justification, ses actions et ses axes
            d’amélioration.
          </p>
        </div>
        <span className="pastille">
          {donnees === null ? '…' : `${donnees.total} ticket${donnees.total > 1 ? 's' : ''}`}
        </span>
      </header>

      <div className="filtres" role="search">
        <label className="filtre filtre-recherche">
          <span>Recherche</span>
          <input
            type="search"
            placeholder="Ticket, hôte, catégorie, explication…"
            value={recherche}
            onChange={(evenement) => setRecherche(evenement.target.value)}
          />
        </label>

        <label className="filtre">
          <span>Sévérité</span>
          <select value={severite} onChange={(evenement) => setSeverite(evenement.target.value)}>
            <option value="">Toutes</option>
            {Object.keys(CLASSE_SEVERITE).map((niveau) => (
              <option key={niveau} value={niveau}>
                {niveau}
              </option>
            ))}
          </select>
        </label>

        <label className="filtre">
          <span>Fournisseur</span>
          <select value={provider} onChange={(evenement) => setProvider(evenement.target.value)}>
            <option value="">Tous</option>
            <option value="ollama">phi4-mini (local)</option>
            <option value="gemini">Gemini</option>
          </select>
        </label>

        <label className="filtre">
          <span>Jeu de tickets</span>
          <select value={fichier} onChange={(evenement) => setFichier(evenement.target.value)}>
            <option value="">Tous</option>
            {fichiers.map((entree) => (
              <option key={entree.nom} value={entree.nom}>
                {entree.nom}
              </option>
            ))}
          </select>
        </label>

        <label className="filtre">
          <span>Statut</span>
          <select value={statut} onChange={(evenement) => setStatut(evenement.target.value)}>
            <option value="">Tous</option>
            <option value="ok">Sans erreur</option>
            <option value="erreur">En erreur</option>
          </select>
        </label>

        <label className="filtre">
          <span>Période</span>
          <select value={periode} onChange={(evenement) => setPeriode(evenement.target.value)}>
            <option value="">Tout l’historique</option>
            {PERIODES.map((entree) => (
              <option key={entree.valeur} value={entree.valeur}>
                {entree.libelle}
              </option>
            ))}
          </select>
        </label>
      </div>

      {erreur !== null && (
        <div id="erreur" role="alert">
          {erreur}
        </div>
      )}

      {chargement && <p className="indice">Chargement de l’historique…</p>}

      {!chargement && donnees !== null && donnees.resultats.length === 0 && (
        <div className="vide">
          <p>Aucune analyse ne correspond à ces filtres.</p>
          <Link to="/">Lancer une analyse</Link>
        </div>
      )}

      <div className="liste-analyses">
        {donnees?.resultats.map((item, index) => {
          const classe = CLASSE_SEVERITE[item.severite] ?? 'incertain'
          const deplie = ouvert === item.id
          return (
            <motion.article
              key={item.id}
              layout
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.2, delay: Math.min(index * 0.02, 0.2) }}
              className={`carte-ticket ${classe}`}
            >
              <button
                type="button"
                className="entete-ticket"
                aria-expanded={deplie}
                onClick={() => setOuvert(deplie ? null : item.id)}
              >
                <span className={`badge ${classe}`}>{item.severite}</span>
                <span className="titre-ticket">{item.ticket_id}</span>
                <span className="resume-ticket">
                  {item.hote ?? 'hôte inconnu'} · {item.categorie ?? 'catégorie inconnue'}
                </span>
                <span className="date-ticket">{formaterDate(item.date)}</span>
                <motion.span
                  className="chevron"
                  animate={{ rotate: deplie ? 180 : 0 }}
                  transition={{ duration: 0.18 }}
                  aria-hidden="true"
                >
                  ▾
                </motion.span>
              </button>

              <p className="evenement-ticket">{item.evenement ?? '—'}</p>

              <AnimatePresence initial={false}>
                {deplie && (
                  <motion.div
                    className="detail-ticket"
                    initial={{ height: 0, opacity: 0 }}
                    animate={{ height: 'auto', opacity: 1 }}
                    exit={{ height: 0, opacity: 0 }}
                    transition={{ duration: 0.22, ease: 'easeOut' }}
                  >
                    {item.erreur !== null && (
                      <p className="echec-analyse">Échec : {item.erreur}</p>
                    )}

                    <h3>Pourquoi ce classement</h3>
                    <p>{item.explication ?? 'Aucune justification fournie par le modèle.'}</p>

                    {item.actions.length > 0 && (
                      <>
                        <h3>Actions immédiates</h3>
                        <ol className="liste-actions">
                          {item.actions.map((action) => (
                            <li key={action}>{action}</li>
                          ))}
                        </ol>
                      </>
                    )}

                    {item.ameliorations.length > 0 && (
                      <>
                        <h3>Axes d’amélioration</h3>
                        <ul className="liste-ameliorations">
                          {item.ameliorations.map((amelioration) => (
                            <li key={amelioration}>{amelioration}</li>
                          ))}
                        </ul>
                      </>
                    )}

                    <dl className="metadonnees">
                      <div>
                        <dt>Modèle</dt>
                        <dd>{item.modele ?? '—'}</dd>
                      </div>
                      <div>
                        <dt>Fournisseur</dt>
                        <dd>{item.provider ?? '—'}</dd>
                      </div>
                      <div>
                        <dt>Confiance</dt>
                        <dd>
                          {item.confiance === null
                            ? '—'
                            : `${Math.round(item.confiance * 100)} %`}
                        </dd>
                      </div>
                      <div>
                        <dt>Durée</dt>
                        <dd>{formaterDuree(item.duree_ms)}</dd>
                      </div>
                      <div>
                        <dt>Tokens</dt>
                        <dd>
                          {item.tokens_in} entrée / {item.tokens_out} sortie
                        </dd>
                      </div>
                      <div>
                        <dt>Jeu</dt>
                        <dd>{item.fichier ?? '—'}</dd>
                      </div>
                      <div>
                        <dt>Analyse</dt>
                        <dd>{item.run_id}</dd>
                      </div>
                      <div>
                        <dt>Date</dt>
                        <dd>{formaterDate(item.date)}</dd>
                      </div>
                    </dl>

                    {item.reponse !== null && (
                      <details className="reponse-brute">
                        <summary>Réponse brute du modèle</summary>
                        <pre>{item.reponse}</pre>
                      </details>
                    )}
                  </motion.div>
                )}
              </AnimatePresence>
            </motion.article>
          )
        })}
      </div>

      {donnees !== null && donnees.resultats.length < donnees.total && (
        <button
          type="button"
          className="charger-plus"
          disabled={chargement}
          onClick={() => setLimite((valeur) => valeur + LIMITE)}
        >
          Afficher plus ({donnees.resultats.length} / {donnees.total})
        </button>
      )}
    </section>
  )
}
