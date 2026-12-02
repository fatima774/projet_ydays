// Tous les appels à l'API CyberSentinel (backend/) passent par ce fichier.
// L'adresse se change dans un fichier frontend/.env : VITE_API_URL=http://...
const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:3000'

// Erreur renvoyée par l'API, avec son code HTTP (404, 400…)
export class ErreurApi extends Error {
  constructor(statut, message) {
    super(message)
    this.statut = statut
  }
}

async function appeler(chemin, options = {}) {
  const reponse = await fetch(`${API_URL}${chemin}`, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...options.headers },
  })
  const corps = await reponse.json().catch(() => ({}))
  if (!reponse.ok) {
    throw new ErreurApi(reponse.status, corps.erreur ?? `L'API a répondu ${reponse.status}`)
  }
  return corps
}

// Liste des alertes. `filtres` : { action, statut, type_donnee, site_ia, module, depuis }
export function recupererAlertes(filtres = {}) {
  const params = new URLSearchParams({ limite: '200' })
  for (const [cle, valeur] of Object.entries(filtres)) {
    if (valeur) params.set(cle, valeur)
  }
  return appeler(`/alerts?${params}`) // { total, alertes: [...] }
}

// Détail d'une alerte (ErreurApi 404 si elle n'existe pas)
export function recupererAlerte(id) {
  return appeler(`/alerts/${encodeURIComponent(id)}`)
}

// Change le statut et/ou le commentaire d'une alerte. Renvoie l'alerte à jour, avec son historique.
// `changements` : { statut: 'en_cours' | 'traite' | 'faux_positif' | 'nouveau', commentaire: '...' }
export function modifierAlerte(id, changements) {
  return appeler(`/alerts/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: JSON.stringify(changements),
  })
}

// Chiffres de la page Statistiques sur les `jours` derniers jours (1 à 90)
export function recupererStats(jours = 7) {
  return appeler(`/stats?jours=${jours}`)
  // { periode, totaux, par_jour, par_type_donnee, par_site_ia, par_detecteur }
}