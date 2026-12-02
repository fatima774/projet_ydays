// Accès à la base MySQL. Toutes les requêtes SQL du projet sont ici.
import mysql from 'mysql2/promise'

// Colonnes renvoyées au tableau de bord (e = evenements, p = postes, r = regles)
const COLONNES = `e.id, e.requete_id, e.date_detection, p.nom AS poste, e.module, e.site_ia,
  e.type_donnee, r.code AS regle, r.libelle AS regle_libelle, e.detecteur, e.score,
  e.etiquette, e.explication, e.action, e.extrait_masque, e.version_modele, e.latence_ms,
  e.statut, e.commentaire, e.recu_le`

const JOINTURES = `evenements e
  JOIN postes p ON p.id = e.poste_id
  JOIN regles r ON r.id = e.regle_id`

// Transforme une ligne de la base en événement au format commun (docs/format-evenement.md)
function versEvenement(ligne) {
  return {
    id: ligne.id,
    requete_id: ligne.requete_id,
    date: ligne.date_detection.toISOString(),
    source: { poste: ligne.poste, module: ligne.module },
    site_ia: ligne.site_ia,
    type_donnee: ligne.type_donnee,
    regle: ligne.regle,
    regle_libelle: ligne.regle_libelle,
    detecteur: ligne.detecteur,
    score: ligne.score,
    etiquette: ligne.etiquette,
    explication: ligne.explication,
    action: ligne.action,
    extrait_masque: ligne.extrait_masque,
    version_modele: ligne.version_modele,
    latence_ms: ligne.latence_ms,
    statut: ligne.statut,
    commentaire: ligne.commentaire,
    recu_le: ligne.recu_le.toISOString(),
  }
}

export function creerBase(config) {
  const pool = mysql.createPool({
    ...config,
    timezone: 'Z', // toutes les dates sont en UTC
    decimalNumbers: true, // le score revient comme un nombre, pas un texte
    waitForConnections: true,
    connectionLimit: 10,
  })

  return {
    async verifier() {
      await pool.query('SELECT 1')
    },

    // Enregistre une liste d'événements. Lève une erreur ER_DUP_ENTRY si un id existe déjà.
    async ajouterEvenements(evenements) {
      // 1. Les postes et les règles : créés s'ils n'existent pas encore, pour ne jamais
      //    refuser une alerte venant d'un nouveau PC ou d'une nouvelle règle.
      //    LAST_INSERT_ID(id) renvoie l'id de la ligne, qu'elle soit nouvelle ou non.
      const postes = new Map() // nom -> id
      for (const nom of new Set(evenements.map((e) => e.source.poste))) {
        const dates = evenements.filter((e) => e.source.poste === nom).map((e) => new Date(e.date))
        const premier = new Date(Math.min(...dates))
        const dernier = new Date(Math.max(...dates))
        const [resultat] = await pool.query(
          `INSERT INTO postes (nom, premier_evenement, dernier_evenement) VALUES (?, ?, ?)
           ON DUPLICATE KEY UPDATE id = LAST_INSERT_ID(id),
             premier_evenement = LEAST(premier_evenement, VALUES(premier_evenement)),
             dernier_evenement = GREATEST(dernier_evenement, VALUES(dernier_evenement))`,
          [nom, premier, dernier],
        )
        postes.set(nom, resultat.insertId)
      }

      const regles = new Map() // code -> id
      for (const code of new Set(evenements.map((e) => e.regle))) {
        const [resultat] = await pool.query(
          `INSERT INTO regles (code) VALUES (?)
           ON DUPLICATE KEY UPDATE id = LAST_INSERT_ID(id)`,
          [code],
        )
        regles.set(code, resultat.insertId)
      }

      // 2. Les événements : tous ou aucun (transaction)
      const connexion = await pool.getConnection()
      try {
        await connexion.beginTransaction()
        const recuLe = new Date() // date de réception, en UTC comme les autres dates
        for (const e of evenements) {
          await connexion.execute(
            `INSERT INTO evenements (id, requete_id, date_detection, poste_id, regle_id,
               module, site_ia, type_donnee, detecteur, score, etiquette, explication,
               action, extrait_masque, version_modele, latence_ms, recu_le)
             VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
            [
              e.id,
              e.requete_id ?? null,
              new Date(e.date),
              postes.get(e.source.poste),
              regles.get(e.regle),
              e.source.module,
              e.site_ia,
              e.type_donnee,
              e.detecteur,
              e.score,
              e.etiquette ?? null,
              e.explication,
              e.action,
              e.extrait_masque,
              e.version_modele ?? null,
              e.latence_ms ?? null,
              recuLe,
            ],
          )
        }
        await connexion.commit()
      } catch (erreur) {
        await connexion.rollback()
        throw erreur
      } finally {
        connexion.release()
      }
    },

    // Liste les alertes (tous les événements sauf action = laisser), les plus récentes d'abord
    async listerAlertes(filtres, limite, decalage) {
      const conditions = ["e.action <> 'laisser'"]
      const valeurs = []
      for (const [champ, colonne] of [
        ['action', 'e.action'],
        ['type_donnee', 'e.type_donnee'],
        ['site_ia', 'e.site_ia'],
        ['module', 'e.module'],
        ['statut', 'e.statut'],
      ]) {
        if (filtres[champ]) {
          conditions.push(`${colonne} = ?`)
          valeurs.push(filtres[champ])
        }
      }
      if (filtres.depuis) {
        conditions.push('e.date_detection >= ?')
        valeurs.push(new Date(filtres.depuis))
      }
      const where = conditions.join(' AND ')

      const [[{ total }]] = await pool.query(
        `SELECT COUNT(*) AS total FROM evenements e WHERE ${where}`,
        valeurs,
      )
      const [lignes] = await pool.query(
        `SELECT ${COLONNES} FROM ${JOINTURES} WHERE ${where}
         ORDER BY e.date_detection DESC LIMIT ? OFFSET ?`,
        [...valeurs, limite, decalage],
      )
      return { total, alertes: lignes.map(versEvenement) }
    },

    // Une alerte, avec l'historique de ses changements de statut (le plus ancien d'abord)
    async trouverAlerte(id) {
      const [lignes] = await pool.query(`SELECT ${COLONNES} FROM ${JOINTURES} WHERE e.id = ?`, [id])
      if (!lignes.length) return null
      const [historique] = await pool.query(
        `SELECT ancien_statut, nouveau_statut, commentaire, modifie_le
         FROM historique_statuts WHERE evenement_id = ? ORDER BY modifie_le, id`,
        [id],
      )
      return {
        ...versEvenement(lignes[0]),
        historique: historique.map((h) => ({ ...h, modifie_le: h.modifie_le.toISOString() })),
      }
    },

    // Met à jour le statut et/ou le commentaire, et le note dans historique_statuts.
    // Renvoie l'alerte modifiée, ou null si elle n'existe pas.
    async modifierAlerte(id, { statut, commentaire }) {
      const connexion = await pool.getConnection()
      try {
        await connexion.beginTransaction()
        // FOR UPDATE : bloque la ligne pour que deux analystes ne se marchent pas dessus
        const [lignes] = await connexion.query(
          'SELECT statut FROM evenements WHERE id = ? FOR UPDATE',
          [id],
        )
        if (!lignes.length) {
          await connexion.rollback()
          return null
        }
        const ancien = lignes[0].statut
        const nouveau = statut ?? ancien

        const champs = ['statut = ?']
        const valeurs = [nouveau]
        if (commentaire !== undefined) {
          champs.push('commentaire = ?')
          valeurs.push(commentaire)
        }
        await connexion.query(`UPDATE evenements SET ${champs.join(', ')} WHERE id = ?`, [
          ...valeurs,
          id,
        ])

        // Rien à noter si on renvoie le même statut sans commentaire
        if (nouveau !== ancien || commentaire !== undefined) {
          await connexion.query(
            `INSERT INTO historique_statuts (evenement_id, ancien_statut, nouveau_statut, commentaire, modifie_le)
             VALUES (?, ?, ?, ?, ?)`,
            [id, ancien, nouveau, commentaire ?? null, new Date()],
          )
        }
        await connexion.commit()
      } catch (erreur) {
        await connexion.rollback()
        throw erreur
      } finally {
        connexion.release()
      }
      return this.trouverAlerte(id)
    },

    // Chiffres de la page Statistiques depuis une date (alertes seulement : action <> 'laisser').
    // Les jours sont comptés en UTC, comme toutes les dates de la base.
    async statistiques(depuis) {
      const where = "action <> 'laisser' AND date_detection >= ?"

      const [[totaux]] = await pool.query(
        `SELECT COUNT(*) AS alertes,
           COUNT(DISTINCT COALESCE(requete_id, id)) AS requetes,
           COALESCE(SUM(action = 'bloquer'), 0) AS bloquees,
           COALESCE(SUM(action = 'masquer'), 0) AS masquees,
           COALESCE(SUM(action = 'alerter'), 0) AS alertees,
           COALESCE(SUM(statut = 'faux_positif'), 0) AS faux_positifs,
           ROUND(AVG(latence_ms)) AS latence_moyenne_ms
         FROM evenements WHERE ${where}`,
        [depuis],
      )
      const [parJour] = await pool.query(
        `SELECT DATE_FORMAT(date_detection, '%Y-%m-%d') AS jour, action, COUNT(*) AS total
         FROM evenements WHERE ${where}
         GROUP BY jour, action`,
        [depuis],
      )
      const [parType] = await pool.query(
        `SELECT type_donnee, COUNT(*) AS total FROM evenements WHERE ${where}
         GROUP BY type_donnee ORDER BY total DESC, type_donnee`,
        [depuis],
      )
      const [parSite] = await pool.query(
        `SELECT site_ia, COUNT(*) AS total FROM evenements WHERE ${where}
         GROUP BY site_ia ORDER BY total DESC, site_ia`,
        [depuis],
      )
      const [parDetecteur] = await pool.query(
        `SELECT detecteur, COUNT(*) AS total FROM evenements WHERE ${where}
         GROUP BY detecteur`,
        [depuis],
      )

      return {
        totaux: {
          alertes: Number(totaux.alertes),
          requetes: Number(totaux.requetes),
          bloquees: Number(totaux.bloquees),
          masquees: Number(totaux.masquees),
          alertees: Number(totaux.alertees),
          faux_positifs: Number(totaux.faux_positifs),
          latence_moyenne_ms:
            totaux.latence_moyenne_ms === null ? null : Number(totaux.latence_moyenne_ms),
        },
        par_jour: parJour,
        par_type_donnee: parType.map((l) => ({ type_donnee: l.type_donnee, total: Number(l.total) })),
        par_site_ia: parSite.map((l) => ({ site_ia: l.site_ia, total: Number(l.total) })),
        par_detecteur: parDetecteur,
      }
    },

    async fermer() {
      await pool.end()
    },
  }
}