import { useEffect, useState } from 'react'
import { ErreurApi, recupererStats } from '../api'
import { LIBELLES_ACTION, LIBELLES_DETECTEUR } from '../libelles'
import './Statistiques.css'

// Périodes proposées dans la liste déroulante (l'API accepte de 1 à 90 jours)
const PERIODES = [
  { jours: 7, libelle: '7 derniers jours' },
  { jours: 30, libelle: '30 derniers jours' },
  { jours: 90, libelle: '90 derniers jours' },
]

// Ordre d'affichage des décisions dans l'histogramme et sa légende
const ACTIONS = ['bloquer', 'masquer', 'alerter']

const nombre = (n) => n.toLocaleString('fr-FR')

// "2026-11-28" -> "Ven. 28" (jour UTC, comme dans la base)
function libelleJour(jour) {
  const texte = new Date(`${jour}T00:00:00Z`).toLocaleDateString('fr-FR', {
    weekday: 'short',
    day: 'numeric',
    timeZone: 'UTC',
  })
  return texte.charAt(0).toUpperCase() + texte.slice(1)
}

// "2026-11-26T00:00:00.000Z" -> "26 nov. 2026" (UTC)
function libelleDate(iso) {
  return new Date(iso).toLocaleDateString('fr-FR', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  })
}

// Un chiffre clé en haut de la page
function Chiffre({ titre, valeur, detail, action }) {
  return (
    <div className="stats-chiffre">
      <span className="stats-chiffre-titre">
        {action && <span className={`stats-pastille stats-${action}`} aria-hidden="true" />}
        {titre}
      </span>
      <strong className="stats-chiffre-valeur mono">{valeur}</strong>
      <span className="discret">{detail}</span>
    </div>
  )
}

// Liste de barres horizontales : [{ libelle, total }]
function Barres({ lignes }) {
  if (lignes.length === 0) return <p className="discret">Aucune alerte sur la période.</p>
  const max = Math.max(...lignes.map((l) => l.total))
  return (
    <ul className="stats-barres">
      {lignes.map((l) => (
        <li key={l.libelle}>
          <div className="stats-barre-ligne">
            <span>{l.libelle}</span>
            <strong className="mono">{nombre(l.total)}</strong>
          </div>
          <div className="stats-barre-fond">
            <div className="stats-barre-remplie" style={{ width: `${(l.total / max) * 100}%` }} />
          </div>
        </li>
      ))}
    </ul>
  )
}

// Histogramme empilé : une colonne par jour, découpée par décision
function DetectionsParJour({ jours }) {
  const total = (j) => ACTIONS.reduce((somme, a) => somme + j[a], 0)
  const max = Math.max(1, ...jours.map(total))
  // Avec 30 ou 90 jours, on n'écrit qu'une partie des dates sous les barres
  const pas = Math.ceil(jours.length / 10)
  return (
    <>
      <div className="stats-legende">
        {ACTIONS.map((a) => (
          <span key={a}>
            <span className={`stats-pastille stats-${a}`} aria-hidden="true" />
            {LIBELLES_ACTION[a]}
          </span>
        ))}
      </div>
      <div className="stats-histogramme" role="img" aria-label="Détections par jour">
        {jours.map((j, i) => (
          <div className="stats-colonne" key={j.jour} title={`${j.jour} : ${total(j)} alerte(s)`}>
            <div className="stats-colonne-zone">
              <span className="stats-colonne-total mono">{total(j) > 0 ? total(j) : ''}</span>
              {/* 20px réservés au nombre au-dessus de la barre */}
              <div
                className="stats-colonne-pile"
                style={{ height: `calc((100% - 20px) * ${total(j) / max})` }}
              >
                {[...ACTIONS].reverse().map((a) => (
                  <div key={a} className={`stats-segment stats-${a}`} style={{ flexGrow: j[a] }} />
                ))}
              </div>
            </div>
            <span className="stats-colonne-jour">{i % pas === 0 ? libelleJour(j.jour) : ''}</span>
          </div>
        ))}
      </div>
    </>
  )
}

// Qui a détecté : une barre découpée + la légende
function QuiADetecte({ parDetecteur }) {
  const lignes = Object.entries(LIBELLES_DETECTEUR).map(([cle, libelle]) => ({
    cle,
    libelle,
    total: parDetecteur[cle] ?? 0,
  }))
  const total = lignes.reduce((somme, l) => somme + l.total, 0)
  return (
    <>
      <div className="stats-repartition">
        {total > 0 &&
          lignes.map((l) => (
            <div key={l.cle} className={`stats-part stats-${l.cle}`} style={{ flexGrow: l.total }} />
          ))}
      </div>
      <ul className="stats-detecteurs">
        {lignes.map((l) => (
          <li key={l.cle}>
            <span>
              <span className={`stats-pastille stats-${l.cle}`} aria-hidden="true" />
              {l.libelle}
            </span>
            <strong className="mono">{nombre(l.total)}</strong>
          </li>
        ))}
      </ul>
    </>
  )
}

function Statistiques() {
  const [jours, setJours] = useState(7)
  const [stats, setStats] = useState(null)
  const [erreur, setErreur] = useState(null)
  // Augmente à chaque clic sur « Actualiser » pour relancer le chargement
  const [actualisation, setActualisation] = useState(0)

  // Demande les chiffres à l'API quand la période change ou sur « Actualiser ».
  // Si la période change avant la réponse, l'ancienne réponse est ignorée.
  useEffect(() => {
    let ignorer = false
    recupererStats(jours)
      .then((resultat) => {
        if (ignorer) return
        setStats(resultat)
        setErreur(null)
      })
      .catch((e) => {
        if (ignorer) return
        if (e instanceof ErreurApi && e.statut === 404) {
          // L'API répond mais ne connaît pas /stats : elle tourne avec un ancien code
          setErreur(
            "L'API ne connaît pas encore GET /stats : relancez-la avec le dernier code " +
              '(git pull, puis Ctrl+C et npm start, ou docker compose up -d --build).',
          )
        } else if (e instanceof ErreurApi) {
          setErreur(`Erreur de l'API (${e.statut}) : ${e.message}`)
        } else {
          setErreur("Impossible de joindre l'API. Elle est peut-être arrêtée.")
        }
      })
    return () => {
      ignorer = true
    }
  }, [jours, actualisation])

  const t = stats?.totaux
  const partBloquees = t && t.alertes > 0 ? Math.round((t.bloquees / t.alertes) * 100) : 0

  return (
    <section className="stats">
      <div className="stats-entete">
        <div>
          <h1>Statistiques</h1>
          <p className="discret">
            {stats
              ? `Du ${libelleDate(stats.periode.depuis)} au ${libelleDate(stats.periode.jusqua)} (UTC)`
              : 'Chargement…'}
          </p>
        </div>
        <div className="stats-actions">
          <label htmlFor="periode">Période</label>
          <select id="periode" value={jours} onChange={(e) => setJours(Number(e.target.value))}>
            {PERIODES.map((p) => (
              <option key={p.jours} value={p.jours}>
                {p.libelle}
              </option>
            ))}
          </select>
          <button type="button" className="bouton" onClick={() => setActualisation((n) => n + 1)}>
            Actualiser
          </button>
        </div>
      </div>

      {erreur && (
        <p className="message message-erreur" role="alert">
          {erreur}
        </p>
      )}

      {stats && (
        <>
          <div className="carte stats-chiffres">
            <Chiffre
              titre="Requêtes avec alerte"
              valeur={nombre(t.requetes)}
              detail={`vers ${stats.par_site_ia.length} assistant(s) IA`}
            />
            <Chiffre
              titre="Bloquées"
              action="bloquer"
              valeur={nombre(t.bloquees)}
              detail={`${partBloquees} % des alertes`}
            />
            <Chiffre
              titre="Masquées"
              action="masquer"
              valeur={nombre(t.masquees)}
              detail="envoyées sans la donnée"
            />
            <Chiffre
              titre="Fausses alertes"
              valeur={nombre(t.faux_positifs)}
              detail="signalées par les analystes"
            />
            <Chiffre
              titre="Temps d'analyse moyen"
              valeur={t.latence_moyenne_ms === null ? '–' : `${nombre(t.latence_moyenne_ms)} ms`}
              detail="par requête"
            />
          </div>

          <div className="stats-grille stats-grille-haut">
            <div className="carte">
              <h2>Détections par jour</h2>
              <div className="stats-corps">
                <DetectionsParJour jours={stats.par_jour} />
              </div>
            </div>
            <div className="carte">
              <h2>Par type de donnée</h2>
              <div className="stats-corps">
                <Barres
                  lignes={stats.par_type_donnee.map((l) => ({
                    libelle: l.type_donnee,
                    total: l.total,
                  }))}
                />
              </div>
            </div>
          </div>

          <div className="stats-grille stats-grille-bas">
            <div className="carte">
              <h2>Par assistant IA</h2>
              <div className="stats-corps">
                <Barres
                  lignes={stats.par_site_ia.map((l) => ({ libelle: l.site_ia, total: l.total }))}
                />
              </div>
            </div>
            <div className="carte">
              <h2>Qui a détecté ?</h2>
              <div className="stats-corps">
                <QuiADetecte parDetecteur={stats.par_detecteur} />
              </div>
            </div>
          </div>
        </>
      )}
    </section>
  )
}

export default Statistiques