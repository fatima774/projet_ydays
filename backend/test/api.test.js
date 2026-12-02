// Tests des routes avec une fausse base en mémoire (pas besoin de MySQL).
// Lancer : npm test
import assert from 'node:assert/strict'
import { after, before, beforeEach, describe, it } from 'node:test'
import { creerApp } from '../src/app.js'

function fausseBase() {
  let lignes = []
  return {
    vider() {
      lignes = []
    },
    async verifier() {},
    async ajouterEvenements(evenements) {
      for (const e of evenements) {
        if (lignes.some((l) => l.id === e.id)) {
          const erreur = new Error('doublon')
          erreur.code = 'ER_DUP_ENTRY'
          throw erreur
        }
      }
      for (const e of evenements) lignes.push({ ...e, statut: 'nouveau', commentaire: null })
    },
    async listerAlertes(filtres, limite, decalage) {
      const alertes = lignes
        .filter((l) => l.action !== 'laisser')
        .filter((l) => !filtres.action || l.action === filtres.action)
        .filter((l) => !filtres.statut || l.statut === filtres.statut)
        .sort((a, b) => b.date.localeCompare(a.date))
      return { total: alertes.length, alertes: alertes.slice(decalage, decalage + limite) }
    },
    async trouverAlerte(id) {
      return lignes.find((l) => l.id === id) ?? null
    },
    async modifierAlerte(id, { statut, commentaire }) {
      const ligne = lignes.find((l) => l.id === id)
      if (!ligne) return null
      if (statut !== undefined) ligne.statut = statut
      if (commentaire !== undefined) ligne.commentaire = commentaire
      return ligne
    },
    // Même résultat que db.js, calculé en JavaScript sur les lignes en mémoire
    async statistiques(depuis) {
      const alertes = lignes.filter((l) => l.action !== 'laisser' && new Date(l.date) >= depuis)
      const compter = (cle) => {
        const comptes = new Map()
        for (const l of alertes) comptes.set(cle(l), (comptes.get(cle(l)) ?? 0) + 1)
        return [...comptes.entries()]
      }
      const latences = alertes.map((l) => l.latence_ms).filter((v) => v != null)
      return {
        totaux: {
          alertes: alertes.length,
          requetes: new Set(alertes.map((l) => l.requete_id ?? l.id)).size,
          bloquees: alertes.filter((l) => l.action === 'bloquer').length,
          masquees: alertes.filter((l) => l.action === 'masquer').length,
          alertees: alertes.filter((l) => l.action === 'alerter').length,
          faux_positifs: alertes.filter((l) => l.statut === 'faux_positif').length,
          latence_moyenne_ms: latences.length
            ? Math.round(latences.reduce((a, b) => a + b, 0) / latences.length)
            : null,
        },
        par_jour: compter((l) => `${l.date.slice(0, 10)}|${l.action}`).map(([cle, total]) => {
          const [jour, action] = cle.split('|')
          return { jour, action, total }
        }),
        par_type_donnee: compter((l) => l.type_donnee)
          .map(([type_donnee, total]) => ({ type_donnee, total }))
          .sort((a, b) => b.total - a.total),
        par_site_ia: compter((l) => l.site_ia)
          .map(([site_ia, total]) => ({ site_ia, total }))
          .sort((a, b) => b.total - a.total),
        par_detecteur: compter((l) => l.detecteur).map(([detecteur, total]) => ({
          detecteur,
          total,
        })),
      }
    },
  }
}

function evenement(changements = {}) {
  return {
    id: '6f1c2b0e-8a4d-4c1e-9f3a-2d7b5e0c9a11',
    date: '2026-11-12T10:42:07Z',
    source: { poste: 'pc-test-01', module: 'M1' },
    site_ia: 'chatgpt.com',
    type_donnee: 'IBAN',
    regle: 'm1.iban',
    detecteur: 'regle',
    score: 1.0,
    etiquette: 'finance',
    explication: 'IBAN français valide détecté dans le prompt.',
    action: 'bloquer',
    extrait_masque: '…sur FR76 **** **** **** **** **** 189 avant…',
    version_modele: null,
    latence_ms: 4,
    ...changements,
  }
}

const base = fausseBase()
let serveur
let url

before(async () => {
  serveur = creerApp(base).listen(0)
  await new Promise((ok) => serveur.once('listening', ok))
  url = `http://localhost:${serveur.address().port}`
})
after(() => serveur.close())
beforeEach(() => base.vider())

async function appel(methode, chemin, corps) {
  const reponse = await fetch(url + chemin, {
    method: methode,
    headers: { 'Content-Type': 'application/json' },
    body: corps === undefined ? undefined : JSON.stringify(corps),
  })
  return { statut: reponse.status, json: await reponse.json() }
}

describe('POST /events', () => {
  it('enregistre un événement valide', async () => {
    const r = await appel('POST', '/events', evenement())
    assert.equal(r.statut, 201)
    assert.equal(r.json.enregistres, 1)
  })

  it('accepte une liste d’événements', async () => {
    const r = await appel('POST', '/events', [
      evenement(),
      evenement({ id: '7a1c2b0e-8a4d-4c1e-9f3a-2d7b5e0c9a12', action: 'masquer' }),
    ])
    assert.equal(r.statut, 201)
    assert.equal(r.json.enregistres, 2)
  })

  it('refuse un événement incomplet et dit pourquoi', async () => {
    const r = await appel('POST', '/events', evenement({ score: 3, action: 'supprimer' }))
    assert.equal(r.statut, 400)
    assert.ok(r.json.details.some((d) => d.startsWith('score')))
    assert.ok(r.json.details.some((d) => d.startsWith('action')))
  })

  it("exige l'étiquette pour M1 mais pas pour M2", async () => {
    const m1 = await appel('POST', '/events', evenement({ etiquette: undefined }))
    assert.equal(m1.statut, 400)
    const m2 = await appel(
      'POST',
      '/events',
      evenement({ etiquette: undefined, source: { poste: 'pc-test-02', module: 'M2' } }),
    )
    assert.equal(m2.statut, 201)
  })

  it('refuse un extrait trop long', async () => {
    const r = await appel('POST', '/events', evenement({ extrait_masque: 'x'.repeat(201) }))
    assert.equal(r.statut, 400)
  })

  it('refuse un id déjà enregistré', async () => {
    await appel('POST', '/events', evenement())
    const r = await appel('POST', '/events', evenement())
    assert.equal(r.statut, 409)
  })

  it('répond 400 à un JSON cassé', async () => {
    const reponse = await fetch(url + '/events', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: '{pas du json',
    })
    assert.equal(reponse.status, 400)
  })
})

describe('GET /alerts', () => {
  it("renvoie les alertes, sans les événements « laisser »", async () => {
    await appel('POST', '/events', [
      evenement(),
      evenement({ id: '7a1c2b0e-8a4d-4c1e-9f3a-2d7b5e0c9a12', action: 'laisser' }),
    ])
    const r = await appel('GET', '/alerts')
    assert.equal(r.statut, 200)
    assert.equal(r.json.total, 1)
    assert.equal(r.json.alertes[0].type_donnee, 'IBAN')
  })

  it('filtre par action', async () => {
    await appel('POST', '/events', [
      evenement(),
      evenement({ id: '7a1c2b0e-8a4d-4c1e-9f3a-2d7b5e0c9a12', action: 'masquer' }),
    ])
    const r = await appel('GET', '/alerts?action=masquer')
    assert.equal(r.json.total, 1)
    assert.equal(r.json.alertes[0].action, 'masquer')
  })

  it('refuse un filtre inconnu', async () => {
    const r = await appel('GET', '/alerts?statut=perdu')
    assert.equal(r.statut, 400)
  })
})

describe('GET et PATCH /alerts/:id', () => {
  it("renvoie le détail d'une alerte", async () => {
    await appel('POST', '/events', evenement())
    const r = await appel('GET', '/alerts/6f1c2b0e-8a4d-4c1e-9f3a-2d7b5e0c9a11')
    assert.equal(r.statut, 200)
    assert.equal(r.json.regle, 'm1.iban')
  })

  it('répond 404 pour une alerte inconnue', async () => {
    const r = await appel('GET', '/alerts/00000000-0000-0000-0000-000000000000')
    assert.equal(r.statut, 404)
  })

  it('change le statut et ajoute un commentaire', async () => {
    await appel('POST', '/events', evenement())
    const r = await appel('PATCH', '/alerts/6f1c2b0e-8a4d-4c1e-9f3a-2d7b5e0c9a11', {
      statut: 'traite',
      commentaire: 'Utilisateur prévenu',
    })
    assert.equal(r.statut, 200)
    assert.equal(r.json.statut, 'traite')
    assert.equal(r.json.commentaire, 'Utilisateur prévenu')
  })

  it('refuse un statut inconnu', async () => {
    await appel('POST', '/events', evenement())
    const r = await appel('PATCH', '/alerts/6f1c2b0e-8a4d-4c1e-9f3a-2d7b5e0c9a11', {
      statut: 'perdu',
    })
    assert.equal(r.statut, 400)
  })
})

describe('GET /stats', () => {
  const UN_JOUR_MS = 24 * 60 * 60 * 1000
  const ilYa = (jours) => new Date(Date.now() - jours * UN_JOUR_MS).toISOString()
  const id = (n) => `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`
  const requete = 'aaaaaaaa-0000-4000-8000-000000000001'

  it('renvoie des zéros et 7 jours vides quand il n’y a rien', async () => {
    const r = await appel('GET', '/stats')
    assert.equal(r.statut, 200)
    assert.equal(r.json.periode.jours, 7)
    assert.equal(r.json.totaux.alertes, 0)
    assert.equal(r.json.totaux.latence_moyenne_ms, null)
    assert.equal(r.json.par_jour.length, 7)
    assert.ok(r.json.par_jour.every((j) => j.bloquer + j.masquer + j.alerter === 0))
    assert.deepEqual(r.json.par_detecteur, { regle: 0, modele: 0, les_deux: 0 })
  })

  it('compte les alertes de la période, sans « laisser » ni les anciennes', async () => {
    await appel('POST', '/events', [
      // une requête avec deux données : IBAN bloqué + e-mail masqué
      evenement({ id: id(1), requete_id: requete, date: ilYa(0), latence_ms: 4 }),
      evenement({
        id: id(2),
        requete_id: requete,
        date: ilYa(0),
        type_donnee: 'E-mail',
        action: 'masquer',
        latence_ms: 4,
      }),
      evenement({
        id: id(3),
        date: ilYa(2),
        site_ia: 'gemini.google.com',
        detecteur: 'modele',
        action: 'alerter',
        latence_ms: 10,
      }),
      evenement({ id: id(4), date: ilYa(1), action: 'laisser' }), // pas une alerte
      evenement({ id: id(5), date: ilYa(10) }), // hors des 7 jours
    ])
    await appel('PATCH', `/alerts/${id(3)}`, { statut: 'faux_positif' })

    const r = await appel('GET', '/stats?jours=7')
    assert.equal(r.statut, 200)
    assert.deepEqual(r.json.totaux, {
      alertes: 3,
      requetes: 2,
      bloquees: 1,
      masquees: 1,
      alertees: 1,
      faux_positifs: 1,
      latence_moyenne_ms: 6,
    })
    assert.deepEqual(r.json.par_type_donnee[0], { type_donnee: 'IBAN', total: 2 })
    assert.deepEqual(r.json.par_site_ia[0], { site_ia: 'chatgpt.com', total: 2 })
    assert.deepEqual(r.json.par_detecteur, { regle: 2, modele: 1, les_deux: 0 })

    const aujourdhui = r.json.par_jour.at(-1)
    assert.equal(aujourdhui.jour, new Date().toISOString().slice(0, 10))
    assert.equal(aujourdhui.bloquer, 1)
    assert.equal(aujourdhui.masquer, 1)
    assert.equal(r.json.par_jour.at(-3).alerter, 1)
  })

  it('accepte une autre période', async () => {
    const r = await appel('GET', '/stats?jours=30')
    assert.equal(r.statut, 200)
    assert.equal(r.json.par_jour.length, 30)
  })

  it('refuse une période invalide', async () => {
    for (const jours of ['0', '91', 'abc', '7.5']) {
      const r = await appel('GET', `/stats?jours=${jours}`)
      assert.equal(r.statut, 400, `jours=${jours}`)
    }
  })
})