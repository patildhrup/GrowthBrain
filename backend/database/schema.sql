-- GrowthBrain PostgreSQL / Supabase schema.
-- Generated from the SQLAlchemy models; safe to apply to an empty database.

CREATE TABLE analytics (
	id VARCHAR(32) NOT NULL, 
	workflow_id VARCHAR(32) NOT NULL, 
	campaign_id VARCHAR(32), 
	platform VARCHAR(40), 
	metrics JSONB NOT NULL, 
	insights JSONB NOT NULL, 
	is_mock BOOLEAN NOT NULL, 
	collected_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	metadata JSONB NOT NULL, 
	PRIMARY KEY (id)
);

CREATE TABLE approvals (
	id VARCHAR(32) NOT NULL, 
	workflow_id VARCHAR(32) NOT NULL, 
	campaign_id VARCHAR(32), 
	draft_ids JSONB NOT NULL, 
	content_hash VARCHAR(64) NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	requested_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	decided_at TIMESTAMP WITH TIME ZONE, 
	decided_by VARCHAR(120), 
	decision_reason TEXT, 
	metadata JSONB NOT NULL, 
	PRIMARY KEY (id)
);

CREATE TABLE content_drafts (
	id VARCHAR(32) NOT NULL, 
	workflow_id VARCHAR(32) NOT NULL, 
	campaign_id VARCHAR(32), 
	platform VARCHAR(40) NOT NULL, 
	title VARCHAR(500), 
	body TEXT NOT NULL, 
	hashtags JSONB NOT NULL, 
	cta VARCHAR(500), 
	status VARCHAR(24) NOT NULL, 
	revision INTEGER NOT NULL, 
	content_hash VARCHAR(64) NOT NULL, 
	scheduled_for TIMESTAMP WITH TIME ZONE, 
	published_at TIMESTAMP WITH TIME ZONE, 
	metadata JSONB NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);

CREATE TABLE long_term_memory (
	id VARCHAR(32) NOT NULL, 
	user_id VARCHAR(32) NOT NULL, 
	brand_profile_id VARCHAR(32), 
	namespace VARCHAR(60) NOT NULL, 
	kind VARCHAR(60) NOT NULL, 
	key VARCHAR(500) NOT NULL, 
	content TEXT NOT NULL, 
	content_hash VARCHAR(64) NOT NULL, 
	metadata JSONB NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);

CREATE TABLE publications (
	id VARCHAR(32) NOT NULL, 
	workflow_id VARCHAR(32) NOT NULL, 
	draft_id VARCHAR(32) NOT NULL, 
	platform VARCHAR(40) NOT NULL, 
	adapter VARCHAR(40) NOT NULL, 
	mode VARCHAR(16) NOT NULL, 
	external_id VARCHAR(255), 
	status VARCHAR(24) NOT NULL, 
	published_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	metadata JSONB NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_publications_draft UNIQUE (draft_id)
);

CREATE TABLE research_history (
	id VARCHAR(32) NOT NULL, 
	workflow_id VARCHAR(32) NOT NULL, 
	user_id VARCHAR(32) NOT NULL, 
	query TEXT NOT NULL, 
	depth INTEGER NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	summary TEXT, 
	source_count INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	completed_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id)
);

CREATE TABLE research_reports (
	id VARCHAR(32) NOT NULL, 
	workflow_id VARCHAR(32) NOT NULL, 
	user_id VARCHAR(32) NOT NULL, 
	query TEXT NOT NULL, 
	title VARCHAR(500) NOT NULL, 
	executive_summary TEXT NOT NULL, 
	report_markdown TEXT NOT NULL, 
	verified_facts JSONB NOT NULL, 
	analysis JSONB NOT NULL, 
	limitations JSONB NOT NULL, 
	sources JSONB NOT NULL, 
	source_count INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);

CREATE TABLE research_sources (
	id VARCHAR(32) NOT NULL, 
	workflow_id VARCHAR(32) NOT NULL, 
	agent VARCHAR(80) NOT NULL, 
	url TEXT NOT NULL, 
	canonical_url TEXT NOT NULL, 
	title VARCHAR(600), 
	snippet TEXT, 
	content_hash VARCHAR(64), 
	source_type VARCHAR(32) NOT NULL, 
	is_verified BOOLEAN NOT NULL, 
	is_mock BOOLEAN NOT NULL, 
	published_at TIMESTAMP WITH TIME ZONE, 
	fetched_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	metadata JSONB NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);

CREATE TABLE tool_executions (
	id SERIAL NOT NULL, 
	workflow_id VARCHAR(32), 
	agent VARCHAR(80), 
	actor VARCHAR(80), 
	tool_name VARCHAR(80) NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	args JSONB NOT NULL, 
	result_preview TEXT, 
	error TEXT, 
	latency_ms FLOAT, 
	is_mock BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);

CREATE TABLE users (
	id VARCHAR(32) NOT NULL, 
	email VARCHAR(255) NOT NULL, 
	name VARCHAR(255) NOT NULL, 
	is_demo BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);

CREATE TABLE brand_profiles (
	id VARCHAR(32) NOT NULL, 
	user_id VARCHAR(32) NOT NULL, 
	name VARCHAR(255) NOT NULL, 
	product_name VARCHAR(255), 
	product_description TEXT, 
	target_audience TEXT, 
	brand_voice TEXT, 
	website VARCHAR(500), 
	metadata JSONB NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE campaigns (
	id VARCHAR(32) NOT NULL, 
	user_id VARCHAR(32) NOT NULL, 
	workflow_id VARCHAR(32) NOT NULL, 
	brand_profile_id VARCHAR(32), 
	name VARCHAR(255) NOT NULL, 
	objective TEXT, 
	strategy JSONB NOT NULL, 
	platforms JSONB NOT NULL, 
	status VARCHAR(32) NOT NULL, 
	metadata JSONB NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE llm_settings (
	id VARCHAR(32) NOT NULL, 
	user_id VARCHAR(32) NOT NULL, 
	provider VARCHAR(32) NOT NULL, 
	model VARCHAR(255) NOT NULL, 
	base_url VARCHAR(500), 
	temperature FLOAT NOT NULL, 
	max_tokens INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE workflow_runs (
	id VARCHAR(32) NOT NULL, 
	user_id VARCHAR(32) NOT NULL, 
	kind VARCHAR(16) NOT NULL, 
	status VARCHAR(32) NOT NULL, 
	title VARCHAR(500) NOT NULL, 
	goal TEXT NOT NULL, 
	input JSONB NOT NULL, 
	current_agent VARCHAR(80), 
	current_task VARCHAR(500), 
	iteration INTEGER NOT NULL, 
	max_iterations INTEGER NOT NULL, 
	result_summary TEXT, 
	error TEXT, 
	approval_status VARCHAR(32), 
	started_at TIMESTAMP WITH TIME ZONE, 
	completed_at TIMESTAMP WITH TIME ZONE, 
	metadata JSONB NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE agent_outputs (
	id VARCHAR(32) NOT NULL, 
	workflow_id VARCHAR(32) NOT NULL, 
	task_id VARCHAR(32), 
	agent VARCHAR(80) NOT NULL, 
	content TEXT NOT NULL, 
	summary TEXT, 
	content_type VARCHAR(40) NOT NULL, 
	content_hash VARCHAR(64), 
	metadata JSONB NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workflow_id) REFERENCES workflow_runs (id) ON DELETE CASCADE
);

CREATE TABLE tasks (
	id VARCHAR(32) NOT NULL, 
	workflow_id VARCHAR(32) NOT NULL, 
	key VARCHAR(80) NOT NULL, 
	title VARCHAR(500) NOT NULL, 
	description TEXT, 
	agent VARCHAR(80) NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	priority INTEGER NOT NULL, 
	iteration INTEGER NOT NULL, 
	result_ref VARCHAR(32), 
	summary TEXT, 
	error TEXT, 
	started_at TIMESTAMP WITH TIME ZONE, 
	completed_at TIMESTAMP WITH TIME ZONE, 
	metadata JSONB NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_task_workflow_key UNIQUE (workflow_id, key), 
	FOREIGN KEY(workflow_id) REFERENCES workflow_runs (id) ON DELETE CASCADE
);

CREATE TABLE workflow_events (
	id SERIAL NOT NULL, 
	workflow_id VARCHAR(32) NOT NULL, 
	type VARCHAR(60) NOT NULL, 
	agent VARCHAR(80), 
	task_key VARCHAR(80), 
	message TEXT, 
	data JSONB NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workflow_id) REFERENCES workflow_runs (id) ON DELETE CASCADE
);

CREATE INDEX ix_analytics_workflow_id ON analytics (workflow_id);
CREATE INDEX ix_analytics_campaign_id ON analytics (campaign_id);
CREATE INDEX ix_approvals_workflow_id ON approvals (workflow_id);
CREATE INDEX ix_approvals_campaign_id ON approvals (campaign_id);
CREATE INDEX ix_approvals_status ON approvals (status);
CREATE INDEX ix_approvals_workflow_status ON approvals (workflow_id, status);
CREATE INDEX ix_content_drafts_campaign_id ON content_drafts (campaign_id);
CREATE INDEX ix_content_drafts_status ON content_drafts (status);
CREATE INDEX ix_content_drafts_content_hash ON content_drafts (content_hash);
CREATE INDEX ix_content_drafts_workflow_status ON content_drafts (workflow_id, status);
CREATE INDEX ix_content_drafts_workflow_id ON content_drafts (workflow_id);
CREATE INDEX ix_long_term_memory_user_id ON long_term_memory (user_id);
CREATE INDEX ix_ltm_scope ON long_term_memory (user_id, namespace, kind);
CREATE INDEX ix_long_term_memory_brand_profile_id ON long_term_memory (brand_profile_id);
CREATE INDEX ix_long_term_memory_content_hash ON long_term_memory (content_hash);
CREATE INDEX ix_ltm_content_hash ON long_term_memory (content_hash);
CREATE INDEX ix_publications_workflow_id ON publications (workflow_id);
CREATE INDEX ix_publications_draft_id ON publications (draft_id);
CREATE INDEX ix_research_history_user_id ON research_history (user_id);
CREATE INDEX ix_research_history_status ON research_history (status);
CREATE UNIQUE INDEX ix_research_history_workflow_id ON research_history (workflow_id);
CREATE INDEX ix_research_reports_user_id ON research_reports (user_id);
CREATE UNIQUE INDEX ix_research_reports_workflow_id ON research_reports (workflow_id);
CREATE INDEX ix_research_sources_hash ON research_sources (content_hash);
CREATE INDEX ix_research_sources_workflow_id ON research_sources (workflow_id);
CREATE INDEX ix_research_sources_canonical ON research_sources (canonical_url);
CREATE INDEX ix_tool_exec_workflow ON tool_executions (workflow_id, id);
CREATE INDEX ix_tool_executions_workflow_id ON tool_executions (workflow_id);
CREATE UNIQUE INDEX ix_users_email ON users (email);
CREATE INDEX ix_brand_profiles_user_id ON brand_profiles (user_id);
CREATE INDEX ix_campaigns_workflow_id ON campaigns (workflow_id);
CREATE INDEX ix_campaigns_status ON campaigns (status);
CREATE INDEX ix_campaigns_user_id ON campaigns (user_id);
CREATE INDEX ix_workflow_runs_kind ON workflow_runs (kind);
CREATE INDEX ix_workflow_runs_user_id ON workflow_runs (user_id);
CREATE INDEX ix_workflow_runs_status ON workflow_runs (status);
CREATE INDEX ix_agent_outputs_workflow_id ON agent_outputs (workflow_id);
CREATE INDEX ix_agent_outputs_task_id ON agent_outputs (task_id);
CREATE INDEX ix_agent_outputs_workflow_agent ON agent_outputs (workflow_id, agent);
CREATE INDEX ix_agent_outputs_content_hash ON agent_outputs (content_hash);
CREATE INDEX ix_tasks_status ON tasks (status);
CREATE INDEX ix_tasks_workflow_status ON tasks (workflow_id, status);
CREATE INDEX ix_workflow_events_workflow_id ON workflow_events (workflow_id, id);
