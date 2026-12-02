// Tests de src/db.js sur une vraie base MySQL/MariaDB (tables de db/init.sql).
// Ignorés par défaut. Ils ajoutent des lignes de test : à lancer sur une base de test, pas sur la base de démo.
//   DB_TEST=1 DB_HOST=127.0.0.1 npm test
import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
import { after, before, describe, it } from 'node:test'
import { creerBase } from '../src/db.js'

const actif = process.env.DB_TEST === '1'

function evenement(changements = {}) {
  return {
    id: randomUUID(),
    date: '2026-12-02T10:00:00Z',
    source: { poste: 'pc-test-base', module: 'M1' },
    site_ia: 'chatgpt.com',
    type_donnee: 'IBAN',
    regle: 'm1.iban',
    detecteur: 'regle',
    score: 0.95,
    etiquette: 'finance',
    explication: 'IBAN détecté dans le prompt.',
    action: 'bloquer',
    extrait_masque: 'FR78 **** **** **** **** **** 718',
    ...changements,
  }
}

describe('base MySQL (4 tables)', { skip: !actif && 'DB_TEST=1 pour lancer' }, () => {
  let base

  before(async () => {
    base = creerBase({
      host: process.env.DB_HOST ?? '127.0.0.1',
      port: Number(process.env.DB_PORT ?? 3306),
      user: process.env.DB_USER ?? 'cybersentinel',
      password: process.env.DB_PASSWORD ?? 'cybersentinel',
      database: process.env.DB_NAME ?? 'cybersentinel',
    })
  })

  after(async () => {
    await base?.fermer()
  })

  it('crée le poste et la règle inconnus au lieu de refuser l’alerte', async () => {
    const e = evenement({
      source: { poste: `pc-${randomUUID().slice(0, 8)}`, module: 'M1' },
      regle: `m1.test_${randomUUID().slice(0, 8)}`,
    })
    await base.ajouterEvenements([e])
    const alerte = await base.trouverAlerte(e.id)
    assert.equal(alerte.source.poste, e.source.poste)
    assert.equal(alerte.regle, e.regle)
    assert.equal(alerte.regle_libelle, null)
    assert.deepEqual(alerte.historique, [])
  })

  it('reprend le libellé des règles connues', async () => {
    const e = evenement()
    await base.ajouterEvenements([e])
    assert.equal((await base.trouverAlerte(e.id)).regle_libelle, 'IBAN')
  })

  it('refuse un id déjà enregistré (ER_DUP_ENTRY), sans rien garder du lot', async () => {
    const e = evenement()
    await base.ajouterEvenements([e])
    const nouveau = evenement()
    await assert.rejects(base.ajouterEvenements([nouveau, e]), { code: 'ER_DUP_ENTRY' })
    assert.equal(await base.trouverAlerte(nouveau.id), null)
  })

  it('note chaque changement de statut dans l’historique', async () => {
    const e = evenement()
    await base.ajouterEvenements([e])
    await base.modifierAlerte(e.id, { statut: 'en_cours' })
    await base.modifierAlerte(e.id, { statut: 'en_cours' }) // même statut, sans commentaire : rien
    const alerte = await base.modifierAlerte(e.id, { statut: 'traite', commentaire: 'Prévenu' })

    assert.equal(alerte.statut, 'traite')
    assert.equal(alerte.commentaire, 'Prévenu')
    assert.deepEqual(
      alerte.historique.map((h) => [h.ancien_statut, h.nouveau_statut, h.commentaire]),
      [
        ['nouveau', 'en_cours', null],
        ['en_cours', 'traite', 'Prévenu'],
      ],
    )
  })

  it('renvoie null pour une alerte inconnue', async () => {
    assert.equal(await base.modifierAlerte(randomUUID(), { statut: 'traite' }), null)
  })

  it('compte les alertes pour la page Statistiques (sans « laisser »)', async () => {
    // Un site inventé pour retrouver nos lignes parmi celles déjà dans la base
    const site = `stats-${randomUUID().slice(0, 8)}.test`
    const maintenant = new Date().toISOString()
    const requete = randomUUID()
    await base.ajouterEvenements([
      evenement({ requete_id: requete, date: maintenant, site_ia: site }),
      evenement({ requete_id: requete, date: maintenant, site_ia: site, action: 'masquer' }),
      evenement({ date: maintenant, site_ia: site, action: 'laisser' }),
    ])

    const stats = await base.statistiques(new Date(Date.now() - 60 * 60 * 1000))
    assert.deepEqual(
      stats.par_site_ia.find((l) => l.site_ia === site),
      { site_ia: site, total: 2 },
    )
    assert.ok(stats.totaux.alertes >= 2)
    assert.equal(typeof stats.totaux.requetes, 'number')
    const aujourdhui = maintenant.slice(0, 10)
    assert.ok(stats.par_jour.some((l) => l.jour === aujourdhui && l.action === 'masquer'))
  })
})