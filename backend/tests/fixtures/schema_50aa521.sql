CREATE TABLE users (
	id INTEGER NOT NULL, 
	email VARCHAR NOT NULL, 
	hashed_password VARCHAR NOT NULL, 
	is_admin BOOLEAN, 
	mfa_enabled BOOLEAN, 
	mfa_secret VARCHAR, 
	mfa_last_step INTEGER, 
	business_sector VARCHAR, 
	created_at DATETIME DEFAULT (CURRENT_TIMESTAMP), 
	PRIMARY KEY (id)
);
CREATE INDEX ix_users_id ON users (id);
CREATE UNIQUE INDEX ix_users_email ON users (email);
CREATE TABLE revoked_tokens (
	jti VARCHAR NOT NULL, 
	expires_at DATETIME NOT NULL, 
	created_at DATETIME DEFAULT (CURRENT_TIMESTAMP), 
	PRIMARY KEY (jti)
);
CREATE INDEX ix_revoked_tokens_expires_at ON revoked_tokens (expires_at);
CREATE TABLE documents (
	id VARCHAR NOT NULL, 
	user_id INTEGER NOT NULL, 
	filename VARCHAR NOT NULL, 
	mime_type VARCHAR NOT NULL, 
	size INTEGER NOT NULL, 
	storage_path VARCHAR NOT NULL, 
	created_at DATETIME DEFAULT (CURRENT_TIMESTAMP), 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_documents_id ON documents (id);
CREATE TABLE audit_logs (
	id INTEGER NOT NULL, 
	user_id INTEGER NOT NULL, 
	action VARCHAR NOT NULL, 
	entity_type VARCHAR NOT NULL, 
	entity_id VARCHAR NOT NULL, 
	details VARCHAR, 
	created_at DATETIME DEFAULT (CURRENT_TIMESTAMP), 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_audit_logs_id ON audit_logs (id);
CREATE TABLE automations (
	id INTEGER NOT NULL, 
	user_id INTEGER NOT NULL, 
	template_id VARCHAR NOT NULL, 
	name VARCHAR NOT NULL, 
	description TEXT NOT NULL, 
	status VARCHAR NOT NULL, 
	answers TEXT, 
	"trigger" TEXT, 
	config_version INTEGER NOT NULL, 
	tested_version INTEGER, 
	approved_version INTEGER, 
	approved_at DATETIME, 
	activated_at DATETIME, 
	created_at DATETIME DEFAULT (CURRENT_TIMESTAMP), 
	updated_at DATETIME DEFAULT (CURRENT_TIMESTAMP), 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_automations_id ON automations (id);
CREATE INDEX ix_automations_user_id ON automations (user_id);
CREATE TABLE auth_challenges (
	id VARCHAR NOT NULL, 
	user_id INTEGER NOT NULL, 
	expires_at DATETIME NOT NULL, 
	attempts INTEGER NOT NULL, 
	consumed_at DATETIME, 
	created_at DATETIME DEFAULT (CURRENT_TIMESTAMP), 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_auth_challenges_user_id ON auth_challenges (user_id);
CREATE INDEX ix_auth_challenges_expires_at ON auth_challenges (expires_at);
CREATE TABLE automation_runs (
	id INTEGER NOT NULL, 
	automation_id INTEGER NOT NULL, 
	user_id INTEGER NOT NULL, 
	kind VARCHAR NOT NULL, 
	status VARCHAR NOT NULL, 
	config_version INTEGER NOT NULL, 
	input_excerpt VARCHAR, 
	input_hash VARCHAR, 
	output TEXT NOT NULL, 
	created_at DATETIME DEFAULT (CURRENT_TIMESTAMP), 
	PRIMARY KEY (id), 
	FOREIGN KEY(automation_id) REFERENCES automations (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_automation_runs_input_hash ON automation_runs (input_hash);
CREATE INDEX ix_automation_runs_automation_id ON automation_runs (automation_id);
CREATE INDEX ix_automation_runs_id ON automation_runs (id);
CREATE TABLE pending_actions (
	id INTEGER NOT NULL, 
	automation_id INTEGER NOT NULL, 
	run_id INTEGER NOT NULL, 
	user_id INTEGER NOT NULL, 
	action_type VARCHAR NOT NULL, 
	payload TEXT NOT NULL, 
	status VARCHAR NOT NULL, 
	execution VARCHAR NOT NULL, 
	decided_at DATETIME, 
	created_at DATETIME DEFAULT (CURRENT_TIMESTAMP), 
	PRIMARY KEY (id), 
	FOREIGN KEY(automation_id) REFERENCES automations (id), 
	FOREIGN KEY(run_id) REFERENCES automation_runs (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_pending_actions_user_id ON pending_actions (user_id);
CREATE INDEX ix_pending_actions_automation_id ON pending_actions (automation_id);
CREATE INDEX ix_pending_actions_id ON pending_actions (id);
