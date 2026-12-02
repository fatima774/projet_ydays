// Textes et formats partagés par toutes les pages du tableau de bord.
// Les valeurs (clés) sont celles de l'API et de docs/format-evenement.md : ne pas les traduire.

export const LIBELLES_ACTION = {
  bloquer: 'Bloqué',
  masquer: 'Masqué',
  alerter: 'Alerté',
}

export const LIBELLES_STATUT = {
  nouveau: 'Nouveau',
  en_cours: 'En cours',
  traite: 'Traité',
  faux_positif: 'Faux positif',
}

// Les statuts que l'analyste peut choisir, dans l'ordre des boutons (« nouveau » est mis par l'API)
export const STATUTS_CHOISIS = ['en_cours', 'traite', 'faux_positif']

export const LIBELLES_DETECTEUR = {
  regle: 'Règle',
  modele: 'Modèle',
  les_deux: 'Règle et modèle',
}

// "2026-11-12T10:42:07.000Z" -> "12/11 10:42" (heure UTC, comme dans la base)
export function formaterDateCourte(iso) {
  const d = new Date(iso)
  const jour = String(d.getUTCDate()).padStart(2, '0')
  const mois = String(d.getUTCMonth() + 1).padStart(2, '0')
  const heure = String(d.getUTCHours()).padStart(2, '0')
  const minute = String(d.getUTCMinutes()).padStart(2, '0')
  return `${jour}/${mois} ${heure}:${minute}`
}

// "2026-11-12T10:42:07.000Z" -> "12/11/2026 à 10:42:07 UTC"
export function formaterDateLongue(iso) {
  const d = new Date(iso)
  const date = formaterDateCourte(iso).split(' ')[0]
  const heure = d.toISOString().slice(11, 19)
  return `${date}/${d.getUTCFullYear()} à ${heure} UTC`
}

// 0.95 -> "0,95"
export function formaterScore(score) {
  return score.toFixed(2).replace('.', ',')
}
