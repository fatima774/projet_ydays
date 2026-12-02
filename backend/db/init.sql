-- Encodage des accents, quel que soit l'outil d'import (phpMyAdmin, ligne de commande, Docker)
SET NAMES utf8mb4;

-- Base CyberSentinel, version 2 : 4 tables (schéma dans docs/base-de-donnees.md).
-- Créée automatiquement au premier `docker compose up`, ou importée dans phpMyAdmin (XAMPP).
--
--   postes              les PC surveillés (créés automatiquement à leur premier événement)
--   regles              les règles de détection (créées automatiquement à leur première détection)
--   evenements          une ligne = une décision du proxy sur une donnée détectée
--   historique_statuts  chaque changement de statut fait par un analyste

CREATE TABLE IF NOT EXISTS postes (
  id                 INT UNSIGNED  NOT NULL AUTO_INCREMENT,
  nom                VARCHAR(64)   NOT NULL,          -- nom du PC (socket.gethostname() côté proxy)
  premier_evenement  DATETIME(3)   NOT NULL,
  dernier_evenement  DATETIME(3)   NOT NULL,

  PRIMARY KEY (id),
  UNIQUE KEY uq_postes_nom (nom)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS regles (
  id                  INT UNSIGNED  NOT NULL AUTO_INCREMENT,
  code                VARCHAR(128)  NOT NULL,         -- « m1.iban », « m2.typosquatting », ou « modele »
  libelle             VARCHAR(128)  NULL,             -- nom lisible (rules/m1.yaml), vide si inconnu
  premiere_detection  DATETIME(3)   NOT NULL DEFAULT CURRENT_TIMESTAMP(3),

  PRIMARY KEY (id),
  UNIQUE KEY uq_regles_code (code)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS evenements (
  id              CHAR(36)      NOT NULL,             -- UUID fourni par le proxy
  requete_id      CHAR(36)      NULL,                 -- même valeur pour les données d'une même requête
  date_detection  DATETIME(3)   NOT NULL,
  poste_id        INT UNSIGNED  NOT NULL,
  regle_id        INT UNSIGNED  NOT NULL,
  module          ENUM('M1', 'M2', 'M3') NOT NULL,
  site_ia         VARCHAR(255)  NOT NULL,
  type_donnee     VARCHAR(64)   NOT NULL,             -- ici et pas dans regles : la règle « modele » trouve plusieurs types
  detecteur       ENUM('regle', 'modele', 'les_deux') NOT NULL,
  score           DECIMAL(4, 3) NOT NULL,
  etiquette       ENUM('non_sensible', 'identite', 'finance', 'sante',
                       'secret_technique', 'donnees_clients') NULL,
  explication     VARCHAR(500)  NOT NULL,             -- ici et pas dans regles : elle cite le site, le contexte…
  action          ENUM('bloquer', 'masquer', 'alerter', 'laisser') NOT NULL,
  extrait_masque  VARCHAR(200)  NOT NULL,             -- jamais la donnée en clair
  version_modele  VARCHAR(64)   NULL,
  latence_ms      INT UNSIGNED  NULL,

  -- État actuel du suivi (l'historique complet est dans historique_statuts)
  statut          ENUM('nouveau', 'en_cours', 'traite', 'faux_positif')
                  NOT NULL DEFAULT 'nouveau',
  commentaire     TEXT          NULL,
  recu_le         DATETIME(3)   NOT NULL DEFAULT CURRENT_TIMESTAMP(3),

  PRIMARY KEY (id),
  INDEX idx_evenements_date (date_detection),
  INDEX idx_evenements_action (action),
  INDEX idx_evenements_requete (requete_id),
  CONSTRAINT fk_evenements_poste FOREIGN KEY (poste_id) REFERENCES postes (id),
  CONSTRAINT fk_evenements_regle FOREIGN KEY (regle_id) REFERENCES regles (id)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS historique_statuts (
  id              INT UNSIGNED  NOT NULL AUTO_INCREMENT,
  evenement_id    CHAR(36)      NOT NULL,
  ancien_statut   ENUM('nouveau', 'en_cours', 'traite', 'faux_positif') NOT NULL,
  nouveau_statut  ENUM('nouveau', 'en_cours', 'traite', 'faux_positif') NOT NULL,
  commentaire     TEXT          NULL,
  modifie_le      DATETIME(3)   NOT NULL DEFAULT CURRENT_TIMESTAMP(3),

  PRIMARY KEY (id),
  INDEX idx_historique_evenement (evenement_id, modifie_le),
  CONSTRAINT fk_historique_evenement FOREIGN KEY (evenement_id)
    REFERENCES evenements (id) ON DELETE CASCADE
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci;

-- Les règles M1 connues aujourd'hui (rules/m1.yaml), pour avoir leur libellé.
-- Une règle absente d'ici est créée quand même à sa première détection, sans libellé.
INSERT IGNORE INTO regles (code, libelle) VALUES
  ('m1.iban', 'IBAN'),
  ('m1.carte_bancaire', 'Carte bancaire'),
  ('m1.nir', 'Numéro de sécurité sociale (NIR)'),
  ('m1.cle_api', 'Clé API / secret technique'),
  ('m1.mot_de_passe', 'Mot de passe'),
  ('m1.piece_identite', 'Pièce d''identité / immatriculation'),
  ('m1.adresse_postale', 'Adresse postale'),
  ('m1.date_naissance', 'Date de naissance'),
  ('m1.telephone', 'Téléphone (France)'),
  ('m1.email', 'Adresse e-mail'),
  ('m1.siret', 'SIRET'),
  ('modele', 'Modèle de détection (sans règle)');
