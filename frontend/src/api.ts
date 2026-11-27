/** Client HTTP de l'API FastAPI (`api/`). Chemins relatifs : Vite les relaie. */

export type Provider = 'gemini' | 'ollama'

export interface ChatResponse {
  reply: string
  provider: string
  model: string
  tokens_in: number
  tokens_out: number
}

export interface FichierTickets {
  nom: string
  tickets: number
}

export interface FichiersResponse {
  fichiers: FichierTickets[]
  defaut: string
}

export interface Rapport {
  provider: string
  model: string
  fichier: string | null
  total: number
  analyses: number
  echecs: number
  tokens_in: number
  tokens_out: number
  par_severite: Record<string, number>
}

export interface TriageResponse {
  job_id: string
  provider: string
  fichier_tickets: string
  etat: 'en_cours' | 'termine' | 'echec'
  faits: number
  total: number
  rapport: Rapport | null
  erreur: string | null
}

async function lire<T>(url: string, init?: RequestInit): Promise<T> {
  const reponse = await fetch(url, init)
  const donnees = (await reponse.json().catch(() => null)) as (T & { detail?: string }) | null
  if (!reponse.ok) {
    throw new Error(donnees?.detail || `HTTP ${reponse.status}`)
  }
  return donnees as T
}

export function envoyerChat(corps: {
  message: string
  system?: string
  provider: Provider
}): Promise<ChatResponse> {
  return lire<ChatResponse>('/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(corps),
  })
}

export function listerFichiers(): Promise<FichiersResponse> {
  return lire<FichiersResponse>('/tickets/fichiers')
}

export interface TicketAnalyse {
  id: number
  ticket_id: string
  severite: string
  explication: string | null
  actions: string[]
  ameliorations: string[]
  confiance: number | null
  modele: string | null
  tokens_in: number
  tokens_out: number
  duree_ms: number
  erreur: string | null
  fichier: string | null
  hote: string | null
  categorie: string | null
  evenement: string | null
  reponse: string | null
  ticket: Record<string, unknown> | null
  run_id: string
  provider: string | null
  date: string | null
}

export interface HistoriqueResponse {
  resultats: TicketAnalyse[]
  total: number
  limite: number
  offset: number
}

export interface JourStatistiques {
  date: string
  tickets: number
  HIGH: number
  MEDIUM: number
  LOW: number
  INCERTAIN: number
}

export interface Statistiques {
  total_tickets: number
  echecs: number
  analyses: number
  par_severite: Record<string, number>
  par_provider: Record<string, number>
  par_fichier: { fichier: string; tickets: number }[]
  par_jour: JourStatistiques[]
  top_hotes: { hote: string; tickets: number }[]
  top_categories: { categorie: string; tickets: number }[]
  tokens_in: number
  tokens_out: number
  confiance_moyenne: number | null
  duree_moyenne_ms: number | null
}

function avecParametres(params: Record<string, string | number | undefined>): string {
  const query = new URLSearchParams()
  for (const [cle, valeur] of Object.entries(params)) {
    if (valeur !== undefined && valeur !== '') query.set(cle, String(valeur))
  }
  const texte = query.toString()
  return texte ? `?${texte}` : ''
}

export function lireHistorique(
  params: Record<string, string | number | undefined>,
): Promise<HistoriqueResponse> {
  return lire<HistoriqueResponse>(`/triage/historique${avecParametres(params)}`)
}

export function lireStatistiques(): Promise<Statistiques> {
  return lire<Statistiques>('/triage/statistiques')
}

export function lancerTriage(corps: {
  provider: Provider
  fichier?: string
}): Promise<TriageResponse> {
  return lire<TriageResponse>('/triage', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(corps),
  })
}

export function etatTriage(jobId: string): Promise<TriageResponse> {
  return lire<TriageResponse>(`/triage/${jobId}`)
}
