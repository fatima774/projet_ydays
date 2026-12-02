import { Link } from 'react-router-dom'

function PageIntrouvable() {
  return (
    <section>
      <h1>Page introuvable</h1>
      <p className="discret">
        Cette adresse n'existe pas. <Link to="/alertes">Revenir à la liste des alertes</Link>
      </p>
    </section>
  )
}

export default PageIntrouvable
