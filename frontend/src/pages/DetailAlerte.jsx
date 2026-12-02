import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { recupererAlerte } from '../api'
import SuiviAlerte from '../components/SuiviAlerte'
import {
  LIBELLES_ACTION,
  LIBELLES_DETECTEUR,
  LIBELLES_STATUT,
  formaterDateLongue,
  formaterScore,
} from '../libelles'
import './DetailAlerte.css'

// Ce que l'action a fait de la requête, en une phrase
const EFFET_ACTION = {
  bloquer: "La requête n'a pas été envoyée au site d'IA.",
  masquer: 'La requête est partie, avec la donnée remplacée par des ****.',
  alerter: 'La requête est partie telle quelle. Elle est seulement signalée ici.',
}

function DetailAlerte() {
  const { id } = useParams()

  // L'alerte affichée : null tant qu'elle n'est pas chargée
  const [alerte, setAlerte] = useState(null)
  // 'introuvable' (404) ou 'api' (API injoignable)
  const [erreur, setErreur] = useState(null)

  useEffect(() => {
    let annule = false // évite d'afficher une ancienne alerte si on change de page vite
    recupererAlerte(id)
      .then((a) => {
        if (!annule) {
          setAlerte(a)
          setErreur(null)
        }
      })
      .catch((e) => {
        if (!annule) setErreur(e.statut === 404 ? 'introuvable' : 'api')
      })
    return () => {
      annule = true
    }
  }, [id])

  const retour = (
    <Link to="/alertes" className="retour">
      ← Alertes
    </Link>
  )

  if (erreur === 'introuvable') {
    return (
      <section className="detail">
        {retour}
        <h1>Alerte introuvable</h1>
        <p className="discret">Aucune alerte ne correspond à cette adresse.</p>
      </section>
    )
  }

  if (erreur === 'api') {
    return (
      <section className="detail">
        {retour}
        <p className="message message-erreur" role="alert">
          Impossible de joindre l'API. Elle est peut-être arrêtée.
        </p>
      </section>
    )
  }

  if (!alerte) {
    return (
      <section className="detail">
        {retour}
        <p className="discret">Chargement…</p>
      </section>
    )
  }

  return (
    <section className="detail">
      {retour}

      {/* En-tête : décision, titre, quand et où */}
      <header className="carte detail-entete">
        <div className="detail-titre">
          <div className="detail-badges">
            <span className={`badge badge-${alerte.action}`}>{LIBELLES_ACTION[alerte.action]}</span>
            <span className="discret">{alerte.source.module}</span>
          </div>
          <h1>
            {alerte.type_donnee} envoyé à {alerte.site_ia}
          </h1>
          <p className="discret">
            {formaterDateLongue(alerte.date)} · {alerte.source.poste}
          </p>
        </div>
        <div className="detail-statut">
          <span className="discret">Statut</span>
          <strong>{LIBELLES_STATUT[alerte.statut] ?? alerte.statut}</strong>
        </div>
      </header>

      <div className="detail-colonnes">
        <div className="detail-principal">
          {/* Le message, toujours masqué : la donnée n'est jamais stockée en clair */}
          <section className="carte">
            <h2>Message intercepté</h2>
            <div className="detail-corps">
              <p className="extrait-masque">
                {alerte.extrait_masque || 'Aucun extrait (donnée repérée par le modèle).'}
              </p>
              <p className="discret">
                Extrait masqué de 200 caractères au plus : la donnée n'est jamais enregistrée en
                clair.
              </p>
            </div>
          </section>

          {/* Pourquoi l'alerte a été déclenchée */}
          <section className="carte">
            <h2>Pourquoi cette alerte ?</h2>
            <table className="detail-table">
              <tbody>
                <tr>
                  <th scope="row">Règle</th>
                  <td className="mono">{alerte.regle}</td>
                </tr>
                <tr>
                  <th scope="row">Détecté par</th>
                  <td>{LIBELLES_DETECTEUR[alerte.detecteur] ?? alerte.detecteur}</td>
                </tr>
                <tr>
                  <th scope="row">Score</th>
                  <td>
                    <div className="score">
                      <span className="mono">{formaterScore(alerte.score)}</span>
                      <span className="score-barre" aria-hidden="true">
                        <span style={{ width: `${alerte.score * 100}%` }} />
                      </span>
                    </div>
                  </td>
                </tr>
                <tr>
                  <th scope="row">Explication</th>
                  <td>{alerte.explication}</td>
                </tr>
                <tr>
                  <th scope="row">Action</th>
                  <td>
                    <strong>{LIBELLES_ACTION[alerte.action]}</strong> ·{' '}
                    {EFFET_ACTION[alerte.action]}
                  </td>
                </tr>
              </tbody>
            </table>
          </section>
        </div>

        <div className="detail-infos">
          {/* Changer le statut + historique (carte 17) */}
          <SuiviAlerte alerte={alerte} onModifiee={setAlerte} />

          {/* Les informations techniques */}
          <aside className="carte">
            <h2>Informations</h2>
            <dl>
              <dt>Poste</dt>
              <dd>{alerte.source.poste}</dd>
              <dt>Site d'IA</dt>
              <dd>{alerte.site_ia}</dd>
              <dt>Type de donnée</dt>
              <dd>{alerte.type_donnee}</dd>
              <dt>Catégorie</dt>
              <dd>{alerte.etiquette ?? '—'}</dd>
              <dt>Module</dt>
              <dd>{alerte.source.module}</dd>
              <dt>Version de la détection</dt>
              <dd>{alerte.version_modele ?? '—'}</dd>
              <dt>Temps d'analyse</dt>
              <dd>{alerte.latence_ms != null ? `${alerte.latence_ms} ms` : '—'}</dd>
              <dt>Reçue par l'API</dt>
              <dd>{formaterDateLongue(alerte.recu_le)}</dd>
              <dt>Identifiant</dt>
              <dd className="identifiant">{alerte.id}</dd>
            </dl>
          </aside>
        </div>
      </div>
    </section>
  )
}

export default DetailAlerte
