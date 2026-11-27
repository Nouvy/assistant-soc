import { useState, type FormEvent } from 'react'

import AnalyseLot from '../AnalyseLot'
import { envoyerChat, type Provider } from '../api'

const FOURNISSEURS: { valeur: Provider; modele: string; nature: string }[] = [
  { valeur: 'ollama', modele: 'phi4-mini', nature: 'local · Ollama' },
  { valeur: 'gemini', modele: 'gemini-3.5-flash-lite', nature: 'cloud · Gemini' },
]

interface Resultat {
  provider: string
  model: string
  tokens_in: number
  tokens_out: number
  duree: string
  reply: string
}

export default function Analyse() {
  const [message, setMessage] = useState('')
  const [system, setSystem] = useState('')
  const [provider, setProvider] = useState<Provider>('ollama')
  const [enCours, setEnCours] = useState(false)
  const [etat, setEtat] = useState('')
  const [erreur, setErreur] = useState<string | null>(null)
  const [resultat, setResultat] = useState<Resultat | null>(null)

  async function soumettre(evenement: FormEvent<HTMLFormElement>) {
    evenement.preventDefault()

    const question = message.trim()
    const instruction = system.trim()
    if (!question) return

    setEnCours(true)
    setEtat(`Interrogation de ${provider}…`)
    setErreur(null)
    setResultat(null)

    const debut = performance.now()
    try {
      const donnees = await envoyerChat(
        instruction
          ? { message: question, system: instruction, provider }
          : { message: question, provider },
      )
      setResultat({
        ...donnees,
        duree: ((performance.now() - debut) / 1000).toFixed(1),
      })
      setEtat('')
    } catch (probleme) {
      setErreur(probleme instanceof Error ? probleme.message : String(probleme))
      setEtat('')
    } finally {
      setEnCours(false)
    }
  }

  return (
    <section className="analyse">
      <h1>Analyse de tickets</h1>
      <p className="sous-titre">
        Interroge un modèle (<code>POST /chat</code>) ou classe un jeu de tickets par lot.
      </p>

      <form id="formulaire" onSubmit={soumettre}>
        <fieldset className="fournisseur">
          <legend>Fournisseur</legend>
          {FOURNISSEURS.map((entree) => (
            <label key={entree.valeur}>
              <input
                type="radio"
                name="provider"
                value={entree.valeur}
                checked={provider === entree.valeur}
                onChange={() => setProvider(entree.valeur)}
              />
              {entree.modele}
              <span className="nature">{entree.nature}</span>
            </label>
          ))}
        </fieldset>

        <label htmlFor="message">Votre question</label>
        <textarea
          id="message"
          name="message"
          rows={4}
          required
          placeholder="Ex. : Un utilisateur signale un courriel demandant ses identifiants. Que vérifier en premier ?"
          value={message}
          onChange={(evenement) => setMessage(evenement.target.value)}
        />

        <details>
          <summary>Remplacer le prompt système (optionnel)</summary>
          <label htmlFor="system" hidden>
            Instruction système
          </label>
          <input
            id="system"
            name="system"
            type="text"
            placeholder="Laisser vide pour appliquer les règles analyste SOC."
            value={system}
            onChange={(evenement) => setSystem(evenement.target.value)}
          />
        </details>

        <div className="barre">
          <button id="envoyer" type="submit" disabled={enCours}>
            Envoyer
          </button>
          <span id="etat" role="status" aria-live="polite">
            {etat}
          </span>
        </div>

        <AnalyseLot onErreur={setErreur} />
      </form>

      {erreur !== null && (
        <div id="erreur" role="alert">
          {erreur}
        </div>
      )}

      {resultat !== null && (
        <section id="resultat" aria-live="polite">
          <div className="meta" id="meta">
            <span>{resultat.provider}</span>
            <span>{resultat.model}</span>
            <span>{`${resultat.tokens_in} tokens entrée`}</span>
            <span>{`${resultat.tokens_out} tokens sortie`}</span>
            <span>{`${resultat.duree} s`}</span>
          </div>
          <pre id="reponse">{resultat.reply}</pre>
        </section>
      )}

      <p className="note">
        Les deux modèles reçoivent le prompt système analyste SOC (rôle, contexte, contraintes, format),
        à température 0.1 ; le champ ci-dessus le remplace. <strong>phi4-mini</strong> tourne en local via
        Ollama sur <code>127.0.0.1:11434</code> — rapide, gratuit, aucune donnée ne sort de la machine.{' '}
        <strong>gemini-3.5-flash-lite</strong> passe par le cloud et exige la clé du <code>.env</code>.
        En cas de 502, le fournisseur est saturé (Gemini) ou arrêté (Ollama) — réessaie.
      </p>
    </section>
  )
}
