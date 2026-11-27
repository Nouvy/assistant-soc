import { useEffect, useState } from 'react'

import {
  etatTriage,
  lancerTriage,
  listerFichiers,
  type FichierTickets,
  type Provider,
  type Rapport,
} from './api'

const FICHIER_DEFAUT = 'tickets.json'

const LIBELLES: Record<Provider, string> = {
  ollama: 'Lancer avec phi4-mini',
  gemini: 'Lancer avec Gemini',
}

const SEVERITES = [
  { cle: 'HIGH', libelle: 'HIGH', classe: 'haut' },
  { cle: 'MEDIUM', libelle: 'MEDIUM', classe: 'moyen' },
  { cle: 'LOW', libelle: 'LOW', classe: 'bas' },
  { cle: 'INCERTAIN', libelle: 'INCERTAIN', classe: 'incertain' },
]

interface RapportAffiche {
  rapport: Rapport
  secondes: string
  fichierTickets: string
}

export default function AnalyseLot({
  onErreur,
}: {
  onErreur: (message: string | null) => void
}) {
  const [fichiers, setFichiers] = useState<FichierTickets[] | null>(null)
  const [fichier, setFichier] = useState('')
  const [enCours, setEnCours] = useState<Provider | null>(null)
  const [lotEtat, setLotEtat] = useState('')
  const [affiche, setAffiche] = useState<RapportAffiche | null>(null)

  /* Les jeux de tickets présents dans `data/`, lus côté serveur. */
  useEffect(() => {
    let annule = false
    listerFichiers()
      .then((donnees) => {
        if (annule) return
        setFichiers(donnees.fichiers)
        setFichier(
          donnees.fichiers.some((entree) => entree.nom === donnees.defaut) ? donnees.defaut : '',
        )
      })
      .catch(() => {
        /* Sélecteur laissé vide : le serveur analysera son fichier par défaut. */
      })
    return () => {
      annule = true
    }
  }, [])

  async function suivre(jobId: string, provider: Provider) {
    const debut = performance.now()
    for (;;) {
      const donnees = await etatTriage(jobId)
      const ecoule = ((performance.now() - debut) / 1000).toFixed(0)

      if (donnees.etat === 'en_cours') {
        setLotEtat(
          donnees.total
            ? `${donnees.faits} / ${donnees.total} tickets de ${donnees.fichier_tickets} avec ${provider} — ${ecoule} s`
            : `Préparation de l'analyse de ${donnees.fichier_tickets} avec ${provider}… — ${ecoule} s`,
        )
      } else if (donnees.etat === 'echec') {
        setLotEtat('')
        throw new Error(donnees.erreur || 'analyse interrompue')
      } else {
        setLotEtat(`Analyse ${provider} sur ${donnees.fichier_tickets} terminée.`)
        if (donnees.rapport !== null) {
          setAffiche({
            rapport: donnees.rapport,
            secondes: ecoule,
            fichierTickets: donnees.fichier_tickets,
          })
        }
        return
      }
      await new Promise((resoudre) => setTimeout(resoudre, 2000))
    }
  }

  async function lancer(provider: Provider) {
    onErreur(null)
    setEnCours(provider)
    setAffiche(null)
    setLotEtat(`Démarrage de l'analyse ${provider} sur ${fichier || FICHIER_DEFAUT}…`)

    try {
      const job = await lancerTriage(fichier ? { provider, fichier } : { provider })
      await suivre(job.job_id, provider)
    } catch (probleme) {
      onErreur(probleme instanceof Error ? probleme.message : String(probleme))
      setLotEtat('')
    } finally {
      setEnCours(null)
    }
  }

  const detail = affiche
    ? [
        `${affiche.rapport.total} tickets parcourus`,
        `${affiche.rapport.echecs} échec(s)`,
        `${affiche.rapport.tokens_in} tokens entrée / ${affiche.rapport.tokens_out} sortie`,
        affiche.rapport.fichier ? `rapport : ${affiche.rapport.fichier}` : null,
      ]
        .filter((element): element is string => Boolean(element))
        .join(' · ')
    : ''

  return (
    <div className="lot">
      <h2>Analyse du jeu de tickets</h2>
      <p className="aide">
        Les 50 premiers tickets du fichier choisi dans <code>data/</code>, un <code>POST /chat</code>{' '}
        chacun, puis le compte par sévérité. L'avancement s'affiche ici.
      </p>
      <label htmlFor="fichier-lot">Fichier de tickets</label>
      <select
        id="fichier-lot"
        className="selecteur-fichier"
        value={fichier}
        disabled={enCours !== null}
        onChange={(evenement) => setFichier(evenement.target.value)}
      >
        {fichiers === null ? (
          <option value="">Chargement des fichiers…</option>
        ) : fichiers.length === 0 ? (
          <option value="">Aucun fichier de tickets dans data/</option>
        ) : (
          fichiers.map((entree) => (
            <option key={entree.nom} value={entree.nom}>
              {`${entree.nom} — ${entree.tickets} tickets`}
            </option>
          ))
        )}
      </select>
      <div className="boutons-lot">
        {(['ollama', 'gemini'] as Provider[]).map((valeur) => (
          <button
            key={valeur}
            type="button"
            className="lot-bouton"
            data-provider={valeur}
            disabled={enCours !== null}
            onClick={() => lancer(valeur)}
          >
            {enCours === valeur ? 'Analyse en cours…' : LIBELLES[valeur]}
          </button>
        ))}
      </div>
      <p id="lot-etat" role="status" aria-live="polite">
        {lotEtat}
      </p>
      {affiche !== null && (
        <section id="lot-resultat" aria-live="polite">
          <div className="meta">{`${affiche.rapport.provider} · ${affiche.rapport.model} · ${affiche.fichierTickets} · ${affiche.rapport.analyses} tickets analysés · ${affiche.secondes} s`}</div>
          <div className="comptes">
            {SEVERITES.map((niveau) => {
              const valeur = affiche.rapport.par_severite[niveau.cle] || 0
              const total = affiche.rapport.analyses || 0
              const part = total ? Math.round((valeur / total) * 100) : 0
              return (
                <div key={niveau.cle} className={`compte ${niveau.classe}`}>
                  <span className="nom">{niveau.libelle}</span>
                  <span className="piste">
                    <span style={{ width: `${part}%` }} />
                  </span>
                  <span className="valeur">{valeur}</span>
                </div>
              )
            })}
          </div>
          <p id="lot-detail">{detail}</p>
        </section>
      )}
    </div>
  )
}
