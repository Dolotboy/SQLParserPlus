-- Voilocal : schéma relationnel pour SQLParserPlus (MySQL).
-- Instantané après migrations 1 à 9. auth_users représente auth.users de Supabase.
-- Les fonctions, déclencheurs, politiques RLS et index partiels sont hors du diagramme.
CREATE TABLE auth_users (
  id CHAR(36) NOT NULL,
  PRIMARY KEY (id)
);

CREATE TABLE profiles (
  id CHAR(36) NOT NULL,
  role ENUM('client','admin') NOT NULL DEFAULT 'client',
  locale ENUM('fr','en') NOT NULL DEFAULT 'fr',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  FOREIGN KEY (id) REFERENCES auth_users(id) ON DELETE CASCADE
);

CREATE TABLE categories (
  id VARCHAR(20) NOT NULL,
  label_fr VARCHAR(40) NOT NULL,
  label_en VARCHAR(40) NOT NULL,
  default_unit VARCHAR(20) NOT NULL,
  position SMALLINT NOT NULL DEFAULT 0,
  PRIMARY KEY (id)
);

CREATE TABLE catalog_products (
  id BIGINT NOT NULL AUTO_INCREMENT,
  category_id VARCHAR(20) NOT NULL,
  name_fr VARCHAR(60) NOT NULL,
  name_en VARCHAR(60),
  name_key VARCHAR(255) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE (name_key),
  FOREIGN KEY (category_id) REFERENCES categories(id)
);

CREATE TABLE providers (
  id BIGINT NOT NULL AUTO_INCREMENT,
  kind ENUM('producer','business') NOT NULL DEFAULT 'producer',
  status ENUM('draft','published') NOT NULL DEFAULT 'draft',
  name VARCHAR(60) NOT NULL,
  town VARCHAR(60) NOT NULL,
  phone VARCHAR(10) NOT NULL,
  description_fr VARCHAR(600) NOT NULL DEFAULT '',
  description_en VARCHAR(600) NOT NULL DEFAULT '',
  payment_methods SET('cash','interac','card') NOT NULL DEFAULT '',
  closed_on DATE,
  notice VARCHAR(120) NOT NULL DEFAULT '',
  self_pick BOOLEAN NOT NULL DEFAULT FALSE,
  name_key VARCHAR(255) NOT NULL,
  town_key VARCHAR(255) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE (name_key, town_key)
);

CREATE TABLE provider_private (
  provider_id BIGINT NOT NULL,
  owner_id CHAR(36),
  contact_email VARCHAR(254),
  contact_name VARCHAR(60),
  created_by CHAR(36),
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (provider_id),
  UNIQUE (owner_id),
  UNIQUE (contact_email),
  FOREIGN KEY (provider_id) REFERENCES providers(id) ON DELETE CASCADE,
  FOREIGN KEY (owner_id) REFERENCES profiles(id) ON DELETE SET NULL,
  FOREIGN KEY (created_by) REFERENCES profiles(id) ON DELETE SET NULL
);

CREATE TABLE sales_points (
  id BIGINT NOT NULL AUTO_INCREMENT,
  provider_id BIGINT NOT NULL,
  name VARCHAR(60) NOT NULL,
  town VARCHAR(60) NOT NULL,
  address VARCHAR(160),
  location POINT NOT NULL,
  always_open BOOLEAN NOT NULL DEFAULT FALSE,
  closed_weekdays SET('0','1','2','3','4','5','6') NOT NULL DEFAULT '',
  season_from SMALLINT,
  season_to SMALLINT,
  position SMALLINT NOT NULL DEFAULT 0,
  name_key VARCHAR(255) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE (provider_id, name_key),
  UNIQUE (id, provider_id),
  FOREIGN KEY (provider_id) REFERENCES providers(id) ON DELETE CASCADE
);

CREATE TABLE opening_hours (
  id BIGINT NOT NULL AUTO_INCREMENT,
  provider_id BIGINT NOT NULL,
  sales_point_id BIGINT NOT NULL,
  weekday SMALLINT NOT NULL,
  opens TIME NOT NULL,
  closes TIME NOT NULL,
  PRIMARY KEY (id),
  UNIQUE (sales_point_id, weekday, opens),
  FOREIGN KEY (provider_id) REFERENCES providers(id) ON DELETE CASCADE,
  FOREIGN KEY (sales_point_id, provider_id) REFERENCES sales_points(id, provider_id) ON DELETE CASCADE
);

CREATE TABLE closures (
  id BIGINT NOT NULL AUTO_INCREMENT,
  provider_id BIGINT NOT NULL,
  sales_point_id BIGINT,
  starts_on DATE NOT NULL,
  ends_on DATE NOT NULL,
  note VARCHAR(120) NOT NULL DEFAULT '',
  PRIMARY KEY (id),
  FOREIGN KEY (provider_id) REFERENCES providers(id) ON DELETE CASCADE,
  FOREIGN KEY (sales_point_id, provider_id) REFERENCES sales_points(id, provider_id) ON DELETE CASCADE
);

CREATE TABLE provider_products (
  id BIGINT NOT NULL AUTO_INCREMENT,
  provider_id BIGINT NOT NULL,
  catalog_product_id BIGINT NOT NULL,
  unit VARCHAR(20) NOT NULL,
  price DECIMAL(8,2),
  weight_g SMALLINT,
  in_stock BOOLEAN NOT NULL DEFAULT TRUE,
  position SMALLINT NOT NULL DEFAULT 0,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE (provider_id, catalog_product_id, unit),
  UNIQUE (id, provider_id),
  FOREIGN KEY (provider_id) REFERENCES providers(id) ON DELETE CASCADE,
  FOREIGN KEY (catalog_product_id) REFERENCES catalog_products(id)
);

CREATE TABLE favorites (
  user_id CHAR(36) NOT NULL,
  provider_id BIGINT NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (user_id, provider_id),
  FOREIGN KEY (user_id) REFERENCES profiles(id) ON DELETE CASCADE,
  FOREIGN KEY (provider_id) REFERENCES providers(id) ON DELETE CASCADE
);

CREATE TABLE product_proposals (
  id BIGINT NOT NULL AUTO_INCREMENT,
  provider_id BIGINT NOT NULL,
  proposed_by CHAR(36),
  name VARCHAR(60) NOT NULL,
  name_key VARCHAR(255) NOT NULL,
  category_id VARCHAR(20) NOT NULL,
  unit VARCHAR(20) NOT NULL DEFAULT 'unité',
  weight_g SMALLINT,
  price DECIMAL(8,2),
  lang ENUM('fr','en') NOT NULL DEFAULT 'fr',
  status ENUM('pending','approved','refused') NOT NULL DEFAULT 'pending',
  refusal_reason VARCHAR(200),
  catalog_product_id BIGINT,
  decided_by CHAR(36),
  decided_at DATETIME,
  seen_at DATETIME,
  dismissed_at DATETIME,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  FOREIGN KEY (provider_id) REFERENCES providers(id) ON DELETE CASCADE,
  FOREIGN KEY (proposed_by) REFERENCES profiles(id) ON DELETE SET NULL,
  FOREIGN KEY (category_id) REFERENCES categories(id),
  FOREIGN KEY (catalog_product_id) REFERENCES catalog_products(id) ON DELETE SET NULL,
  FOREIGN KEY (decided_by) REFERENCES profiles(id) ON DELETE SET NULL
);

CREATE TABLE error_reports (
  id BIGINT NOT NULL AUTO_INCREMENT,
  provider_id BIGINT NOT NULL,
  reporter_id CHAR(36),
  type ENUM('hours','price','stock','contact','other') NOT NULL,
  product_name VARCHAR(60) NOT NULL DEFAULT '',
  comment VARCHAR(300) NOT NULL DEFAULT '',
  status ENUM('open','done','ignored') NOT NULL DEFAULT 'open',
  created_on DATE NOT NULL,
  decided_at DATETIME,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE (provider_id, type, product_name, created_on),
  FOREIGN KEY (provider_id) REFERENCES providers(id) ON DELETE CASCADE,
  FOREIGN KEY (reporter_id) REFERENCES profiles(id) ON DELETE SET NULL
);

CREATE TABLE listing_requests (
  id BIGINT NOT NULL AUTO_INCREMENT,
  requester_id CHAR(36) NOT NULL,
  farm_name VARCHAR(60) NOT NULL,
  town VARCHAR(60) NOT NULL,
  phone VARCHAR(10) NOT NULL,
  email VARCHAR(254) NOT NULL,
  note VARCHAR(200) NOT NULL DEFAULT '',
  status ENUM('pending','approved','refused') NOT NULL DEFAULT 'pending',
  refusal_reason VARCHAR(120),
  provider_id BIGINT,
  decided_by CHAR(36),
  decided_at DATETIME,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  FOREIGN KEY (requester_id) REFERENCES profiles(id) ON DELETE CASCADE,
  FOREIGN KEY (provider_id) REFERENCES providers(id) ON DELETE SET NULL,
  FOREIGN KEY (decided_by) REFERENCES profiles(id) ON DELETE SET NULL
);

CREATE TABLE feed_events (
  id BIGINT NOT NULL AUTO_INCREMENT,
  provider_id BIGINT NOT NULL,
  catalog_product_id BIGINT NOT NULL,
  kind ENUM('new','restock') NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  FOREIGN KEY (provider_id) REFERENCES providers(id) ON DELETE CASCADE,
  FOREIGN KEY (catalog_product_id) REFERENCES catalog_products(id) ON DELETE CASCADE
);

CREATE TABLE audit_log (
  id BIGINT NOT NULL AUTO_INCREMENT,
  at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  actor_id CHAR(36),
  action VARCHAR(255) NOT NULL,
  table_name VARCHAR(255) NOT NULL,
  row_pk VARCHAR(255),
  changes JSON NOT NULL,
  PRIMARY KEY (id)
);

CREATE TABLE sales_point_prices (
  id BIGINT NOT NULL AUTO_INCREMENT,
  provider_id BIGINT NOT NULL,
  sales_point_id BIGINT NOT NULL,
  provider_product_id BIGINT NOT NULL,
  price DECIMAL(8,2) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE (sales_point_id, provider_product_id),
  FOREIGN KEY (provider_id) REFERENCES providers(id) ON DELETE CASCADE,
  FOREIGN KEY (sales_point_id, provider_id) REFERENCES sales_points(id, provider_id) ON DELETE CASCADE,
  FOREIGN KEY (provider_product_id, provider_id) REFERENCES provider_products(id, provider_id) ON DELETE CASCADE
);
