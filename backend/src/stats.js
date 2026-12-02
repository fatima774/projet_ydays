// Calculs pour GET /stats qui ne dépendent pas de la base.

export const JOURS_PAR_DEFAUT = 7
export const JOURS_MAX = 90

const UN_JOUR_MS = 24 * 60 * 60 * 1000

// Lit le paramètre ?jours=… : un entier entre 1 et JOURS_MAX, ou null s'il est invalide
export function lireJours(valeur) {
  if (valeur === undefined) return JOURS_PAR_DEFAUT
  if (!/^\d+$/.test(String(valeur))) return null
  const jours = Number(valeur)
  return jours >= 1 && jours <= JOURS_MAX ? jours : null
}

// "2026-11-28" pour une date (jour UTC)
export function jourUTC(date) {
  return date.toISOString().slice(0, 10)
}

// Début de la période : minuit UTC il y a (jours - 1) jours, aujourd'hui compris.
// Avec jours = 7 le 3 novembre, la période va du 28 octobre 00:00 au 3 novembre inclus.
export function debutPeriode(jours, maintenant = new Date()) {
  const minuit = Date.UTC(
    maintenant.getUTCFullYear(),
    maintenant.getUTCMonth(),
    maintenant.getUTCDate(),
  )
  return new Date(minuit - (jours - 1) * UN_JOUR_MS)
}

// Transforme les comptes renvoyés par la base ([{ jour, action, total }])
// en une ligne par jour de la période, y compris les jours sans détection.
export function completerJours(lignes, debut, jours) {
  const parJour = new Map()
  for (let i = 0; i < jours; i++) {
    const jour = jourUTC(new Date(debut.getTime() + i * UN_JOUR_MS))
    parJour.set(jour, { jour, bloquer: 0, masquer: 0, alerter: 0 })
  }
  for (const { jour, action, total } of lignes) {
    const ligne = parJour.get(jour)
    if (ligne && action in ligne) ligne[action] += Number(total)
  }
  return [...parJour.values()]
}