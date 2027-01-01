-- Schema iniziale MySQL, equivalente alle migrazioni Alembic 0001-0011.
-- Generato dai modelli SQLAlchemy e adattato a mano (docs/07 §6, fetta 1):
-- LONGTEXT per JSON e CSV, DATETIME(6), collation binaria come SQLite,
-- colonna calcolata per l'indice parziale della Confettura attuale.
SET NAMES utf8mb4;

CREATE TABLE confetture (
	id INTEGER NOT NULL AUTO_INCREMENT,
	name VARCHAR(200) NOT NULL,
	event_date DATE NOT NULL,
	form_url TEXT,
	playlist_url TEXT,
	is_public_current BOOL NOT NULL DEFAULT false,
	voting_open BOOL NOT NULL DEFAULT true,
	created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
	-- Una sola Confettura attuale: in SQLite è un indice parziale
	-- (WHERE is_public_current = 1); in MySQL si usa una colonna calcolata
	-- che vale 1 solo per quella attuale (i NULL non collidono).
	public_current_key TINYINT GENERATED ALWAYS AS (IF(is_public_current, 1, NULL)) STORED,
	PRIMARY KEY (id),
	UNIQUE (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE UNIQUE INDEX uq_confetture_single_public_current ON confetture (public_current_key);

CREATE TABLE site_users (
	id INTEGER NOT NULL AUTO_INCREMENT,
	username VARCHAR(100) NOT NULL,
	created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
	PRIMARY KEY (id),
	UNIQUE (username)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE users (
	id INTEGER NOT NULL AUTO_INCREMENT,
	username VARCHAR(100) NOT NULL,
	password_hash VARCHAR(255) NOT NULL,
	created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
	last_login_at DATETIME(6),
	is_active BOOL NOT NULL DEFAULT true,
	PRIMARY KEY (id),
	UNIQUE (username)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE admin_access_logs (
	id INTEGER NOT NULL AUTO_INCREMENT,
	user_id INTEGER,
	username_attempted VARCHAR(100) NOT NULL,
	event VARCHAR(20) NOT NULL,
	at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
	ip_address VARCHAR(45),
	PRIMARY KEY (id),
	CONSTRAINT ck_admin_access_logs_event CHECK (event IN ('login_ok', 'login_fail', 'logout')),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE imports (
	id INTEGER NOT NULL AUTO_INCREMENT,
	confettura_id INTEGER NOT NULL,
	form_structure_json LONGTEXT,
	structure_imported_at DATETIME(6),
	csv_filename TEXT,
	csv_sha256 VARCHAR(64),
	original_csv_text LONGTEXT,
	working_csv_text LONGTEXT,
	mapping_json LONGTEXT,
	csv_imported_at DATETIME(6),
	validated_at DATETIME(6),
	PRIMARY KEY (id),
	UNIQUE (confettura_id),
	FOREIGN KEY(confettura_id) REFERENCES confetture (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE published_snapshots (
	id INTEGER NOT NULL AUTO_INCREMENT,
	confettura_id INTEGER NOT NULL,
	kind VARCHAR(20) NOT NULL,
	schema_version INTEGER NOT NULL,
	snapshot_json LONGTEXT NOT NULL,
	published_at DATETIME(6) NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT ck_published_snapshots_kind CHECK (kind IN ('provisional', 'official')),
	FOREIGN KEY(confettura_id) REFERENCES confetture (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE INDEX ix_published_snapshots_confettura_id ON published_snapshots (confettura_id);

CREATE TABLE undo_states (
	id INTEGER NOT NULL AUTO_INCREMENT,
	confettura_id INTEGER NOT NULL,
	action_type VARCHAR(100) NOT NULL,
	state_json LONGTEXT NOT NULL,
	created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
	PRIMARY KEY (id),
	FOREIGN KEY(confettura_id) REFERENCES confetture (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE INDEX ix_undo_states_confettura_id ON undo_states (confettura_id);

CREATE TABLE musicians (
	id INTEGER NOT NULL AUTO_INCREMENT,
	confettura_id INTEGER NOT NULL,
	csv_import_id INTEGER,
	site_user_id INTEGER,
	full_name VARCHAR(255) NOT NULL,
	short_name TEXT,
	email TEXT,
	declared_instruments_raw TEXT NOT NULL,
	max_songs INTEGER,
	suggested_song_limit INTEGER,
	is_organizer BOOL NOT NULL DEFAULT false,
	admin_notes TEXT NOT NULL,
	general_comment TEXT NOT NULL,
	voted_at DATETIME(6),
	created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
	PRIMARY KEY (id),
	CONSTRAINT uq_musicians_confettura_full_name UNIQUE (confettura_id, full_name),
	FOREIGN KEY(confettura_id) REFERENCES confetture (id) ON DELETE CASCADE,
	FOREIGN KEY(csv_import_id) REFERENCES imports (id) ON DELETE SET NULL,
	FOREIGN KEY(site_user_id) REFERENCES site_users (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE INDEX ix_musicians_confettura_id ON musicians (confettura_id);

CREATE INDEX ix_musicians_csv_import_id ON musicians (csv_import_id);

CREATE INDEX ix_musicians_site_user_id ON musicians (site_user_id);

CREATE TABLE admin_notifications (
	id INTEGER NOT NULL AUTO_INCREMENT,
	confettura_id INTEGER NOT NULL,
	musician_id INTEGER NOT NULL,
	kind VARCHAR(20) NOT NULL,
	details LONGTEXT NOT NULL,
	created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
	read_at DATETIME(6),
	PRIMARY KEY (id),
	FOREIGN KEY(confettura_id) REFERENCES confetture (id) ON DELETE CASCADE,
	FOREIGN KEY(musician_id) REFERENCES musicians (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE INDEX ix_admin_notifications_confettura_id ON admin_notifications (confettura_id);

CREATE INDEX ix_admin_notifications_musician_id ON admin_notifications (musician_id);

CREATE INDEX ix_admin_notifications_read_at ON admin_notifications (read_at);

CREATE TABLE songs (
	id INTEGER NOT NULL AUTO_INCREMENT,
	confettura_id INTEGER NOT NULL,
	source_item_id VARCHAR(200),
	title TEXT NOT NULL,
	position INTEGER NOT NULL,
	tonality VARCHAR(50),
	public_notes TEXT NOT NULL,
	admin_notes TEXT NOT NULL,
	almost_rule VARCHAR(10) NOT NULL DEFAULT 'auto',
	is_hidden BOOL NOT NULL,
	is_admin_validated BOOL NOT NULL,
	proposal_status VARCHAR(10),
	proposed_by_musician_id INTEGER,
	link VARCHAR(500),
	created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
	PRIMARY KEY (id),
	CONSTRAINT ck_songs_almost_rule CHECK (almost_rule IN ('auto', 'strict')),
	FOREIGN KEY(confettura_id) REFERENCES confetture (id) ON DELETE CASCADE,
	FOREIGN KEY(proposed_by_musician_id) REFERENCES musicians (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE INDEX ix_songs_confettura_id ON songs (confettura_id);

CREATE TABLE admin_notification_songs (
	notification_id INTEGER NOT NULL,
	song_id INTEGER NOT NULL,
	read_at DATETIME(6),
	PRIMARY KEY (notification_id, song_id),
	FOREIGN KEY(notification_id) REFERENCES admin_notifications (id) ON DELETE CASCADE,
	FOREIGN KEY(song_id) REFERENCES songs (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE INDEX ix_admin_notification_songs_song_id ON admin_notification_songs (song_id);

CREATE TABLE admin_preferences (
	id INTEGER NOT NULL AUTO_INCREMENT,
	musician_id INTEGER NOT NULL,
	song_id INTEGER NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_admin_preferences_musician_song UNIQUE (musician_id, song_id),
	FOREIGN KEY(musician_id) REFERENCES musicians (id) ON DELETE CASCADE,
	FOREIGN KEY(song_id) REFERENCES songs (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE INDEX ix_admin_preferences_musician_id ON admin_preferences (musician_id);

CREATE INDEX ix_admin_preferences_song_id ON admin_preferences (song_id);

CREATE TABLE application_comments (
	id INTEGER NOT NULL AUTO_INCREMENT,
	musician_id INTEGER NOT NULL,
	song_id INTEGER NOT NULL,
	text TEXT NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_application_comments_musician_song UNIQUE (musician_id, song_id),
	FOREIGN KEY(musician_id) REFERENCES musicians (id) ON DELETE CASCADE,
	FOREIGN KEY(song_id) REFERENCES songs (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE INDEX ix_application_comments_musician_id ON application_comments (musician_id);

CREATE INDEX ix_application_comments_song_id ON application_comments (song_id);

CREATE TABLE instrument_slots (
	id INTEGER NOT NULL AUTO_INCREMENT,
	song_id INTEGER NOT NULL,
	source_option_label TEXT,
	display_name TEXT NOT NULL,
	family VARCHAR(100) NOT NULL,
	is_vocal BOOL NOT NULL,
	is_required BOOL NOT NULL,
	position INTEGER NOT NULL,
	admin_notes TEXT NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(song_id) REFERENCES songs (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE INDEX ix_instrument_slots_song_id ON instrument_slots (song_id);

CREATE TABLE musician_favorite_songs (
	id INTEGER NOT NULL AUTO_INCREMENT,
	musician_id INTEGER NOT NULL,
	song_id INTEGER NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_musician_favorite_songs_musician_song UNIQUE (musician_id, song_id),
	FOREIGN KEY(musician_id) REFERENCES musicians (id) ON DELETE CASCADE,
	FOREIGN KEY(song_id) REFERENCES songs (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE INDEX ix_musician_favorite_songs_musician_id ON musician_favorite_songs (musician_id);

CREATE INDEX ix_musician_favorite_songs_song_id ON musician_favorite_songs (song_id);

CREATE TABLE applications (
	id INTEGER NOT NULL AUTO_INCREMENT,
	musician_id INTEGER NOT NULL,
	instrument_slot_id INTEGER NOT NULL,
	source VARCHAR(10) NOT NULL,
	created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
	PRIMARY KEY (id),
	CONSTRAINT uq_applications_musician_instrument_slot UNIQUE (musician_id, instrument_slot_id),
	CONSTRAINT ck_applications_source CHECK (source IN ('csv', 'admin', 'form')),
	FOREIGN KEY(musician_id) REFERENCES musicians (id) ON DELETE CASCADE,
	FOREIGN KEY(instrument_slot_id) REFERENCES instrument_slots (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE INDEX ix_applications_instrument_slot_id ON applications (instrument_slot_id);

CREATE INDEX ix_applications_musician_id ON applications (musician_id);

CREATE TABLE assignments (
	id INTEGER NOT NULL AUTO_INCREMENT,
	instrument_slot_id INTEGER NOT NULL,
	musician_id INTEGER NOT NULL,
	is_locked BOOL NOT NULL DEFAULT false,
	reason TEXT,
	created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
	PRIMARY KEY (id),
	UNIQUE (instrument_slot_id),
	FOREIGN KEY(instrument_slot_id) REFERENCES instrument_slots (id) ON DELETE CASCADE,
	FOREIGN KEY(musician_id) REFERENCES musicians (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE INDEX ix_assignments_musician_id ON assignments (musician_id);


