import { useState } from 'react'
import { modifierAlerte } from '../api'
import { LIBELLES_STATUT, STATUTS_CHOISIS, formaterDateCourte } from '../libelles'
import './SuiviAlerte.css'

// Carte « Suivi » de la page détail : l'analyste change le statut (carte 17)
// et voit l'historique des changements (table historique_statuts).
// `onModifiee` reçoit l'alerte à jour renvoyée par l'API.
function SuiviAlerte({ alerte, onModifiee }) {
  const [commentaire, setCommentaire] = useState('')
  const [envoiEnCours, setEnvoiEnCours] = useState(false)
  // { type: 'info' | 'erreur', texte }
  const [message, setMessage] = useState(null)

  async function choisirStatut(statut) {
    setEnvoiEnCours(true)
    setMessage(null)
    const changements = { statut }
    if (commentaire.trim()) changements.commentaire = commentaire.trim()
    try {
      const alerteAJour = await modifierAlerte(alerte.id, changements)
      onModifiee(alerteAJour)
      setCommentaire('')
      setMessage({
        type: 'info',
        texte: `Statut enregistré : ${LIBELLES_STATUT[statut]}`,
      })
    } catch (e) {
      setMessage({
        type: 'erreur',
        texte: `Statut non enregistré. ${e.message}`,
      })
    } finally {
      setEnvoiEnCours(false)
    }
  }

  // Le plus récent en haut
  const historique = [...(alerte.historique ?? [])].reverse()

  return (
    <section className="carte suivi">
      <h2>Suivi</h2>
      <div className="suivi-corps">
        <label className="suivi-champ">
          <span>Commentaire (facultatif)</span>
          <textarea
            rows={3}
            maxLength={2000}
            value={commentaire}
            onChange={(e) => setCommentaire(e.target.value)}
            placeholder="Ex. : utilisateur prévenu"
            disabled={envoiEnCours}
          />
        </label>

        <div className="suivi-boutons" role="group" aria-label="Changer le statut">
          {STATUTS_CHOISIS.map((statut) => {
            const actuel = alerte.statut === statut
            return (
              <button
                key={statut}
                type="button"
                className={actuel ? 'bouton bouton-principal' : 'bouton'}
                aria-pressed={actuel}
                disabled={envoiEnCours || actuel}
                onClick={() => choisirStatut(statut)}
              >
                {LIBELLES_STATUT[statut]}
              </button>
            )
          })}
        </div>

        {message && (
          <p
            className={`message ${message.type === 'erreur' ? 'message-erreur' : 'message-info'}`}
            role={message.type === 'erreur' ? 'alert' : 'status'}
          >
            {message.texte}
          </p>
        )}

        <div>
          <h3 className="suivi-sous-titre">Historique</h3>
          {historique.length === 0 ? (
            <p className="discret">Aucun changement pour l'instant.</p>
          ) : (
            <ol className="suivi-historique">
              {historique.map((h, i) => (
                <li key={`${h.modifie_le}-${i}`}>
                  <span className="mono discret">{formaterDateCourte(h.modifie_le)}</span>{' '}
                  {LIBELLES_STATUT[h.ancien_statut]} →{' '}
                  <strong>{LIBELLES_STATUT[h.nouveau_statut]}</strong>
                  {h.commentaire && <p className="suivi-commentaire">{h.commentaire}</p>}
                </li>
              ))}
            </ol>
          )}
        </div>
      </div>
    </section>
  )
}

export default SuiviAlerte
