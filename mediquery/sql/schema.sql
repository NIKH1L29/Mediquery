-- ─────────────────────────────────────────────────────────────────────────────
-- MediQuery AI — Database Schema
-- Run: psql -U postgres -d mediquery -f sql/schema.sql
-- ─────────────────────────────────────────────────────────────────────────────

-- Enable pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ── Users ─────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS users (
  id          UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  email       VARCHAR(255) UNIQUE NOT NULL,
  password    VARCHAR(255) NOT NULL,
  name        VARCHAR(255) NOT NULL,
  role        VARCHAR(50) NOT NULL DEFAULT 'staff'
                CHECK (role IN ('admin', 'staff', 'viewer')),
  is_active   BOOLEAN DEFAULT TRUE,
  created_at  TIMESTAMPTZ DEFAULT NOW(),
  updated_at  TIMESTAMPTZ DEFAULT NOW()
);

-- ── Documents ─────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS documents (
  id           UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  filename     VARCHAR(500) NOT NULL,
  original_name VARCHAR(500) NOT NULL,
  file_size    INTEGER,
  mime_type    VARCHAR(100),
  category     VARCHAR(100) DEFAULT 'general'
                 CHECK (category IN ('clinical_guideline', 'discharge_summary',
                                     'drug_interaction', 'insurance_policy', 'general')),
  uploaded_by  UUID REFERENCES users(id) ON DELETE SET NULL,
  chunk_count  INTEGER DEFAULT 0,
  status       VARCHAR(50) DEFAULT 'processing'
                 CHECK (status IN ('processing', 'ready', 'failed')),
  created_at   TIMESTAMPTZ DEFAULT NOW(),
  updated_at   TIMESTAMPTZ DEFAULT NOW()
);

-- ── Document Chunks (with pgvector embeddings) ────────────────────────────────
CREATE TABLE IF NOT EXISTS document_chunks (
  id           UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  document_id  UUID REFERENCES documents(id) ON DELETE CASCADE,
  chunk_index  INTEGER NOT NULL,
  content      TEXT NOT NULL,
  page_number  INTEGER,
  embedding    vector(1536),          -- text-embedding-3-small dimension
  metadata     JSONB DEFAULT '{}',
  created_at   TIMESTAMPTZ DEFAULT NOW()
);

-- ── Conversations ─────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS conversations (
  id          UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  user_id     UUID REFERENCES users(id) ON DELETE CASCADE,
  title       VARCHAR(500),
  created_at  TIMESTAMPTZ DEFAULT NOW(),
  updated_at  TIMESTAMPTZ DEFAULT NOW()
);

-- ── Messages ──────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS messages (
  id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  conversation_id UUID REFERENCES conversations(id) ON DELETE CASCADE,
  role            VARCHAR(20) CHECK (role IN ('user', 'assistant')),
  content         TEXT NOT NULL,
  sources         JSONB DEFAULT '[]',   -- cited chunk ids + snippets
  confidence      FLOAT,
  created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- ── Audit Log ─────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS audit_log (
  id           UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  user_id      UUID REFERENCES users(id) ON DELETE SET NULL,
  action       VARCHAR(100) NOT NULL,
  resource     VARCHAR(100),
  resource_id  UUID,
  details      JSONB DEFAULT '{}',
  ip_address   INET,
  created_at   TIMESTAMPTZ DEFAULT NOW()
);

-- ── Indexes ───────────────────────────────────────────────────────────────────
-- Vector similarity search index (IVFFlat — fast approximate search)
CREATE INDEX IF NOT EXISTS idx_chunks_embedding
  ON document_chunks USING ivfflat (embedding vector_cosine_ops)
  WITH (lists = 100);

CREATE INDEX IF NOT EXISTS idx_chunks_document_id  ON document_chunks (document_id);
CREATE INDEX IF NOT EXISTS idx_messages_conversation ON messages (conversation_id);
CREATE INDEX IF NOT EXISTS idx_audit_user_id        ON audit_log (user_id);
CREATE INDEX IF NOT EXISTS idx_audit_created_at     ON audit_log (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_documents_status     ON documents (status);

-- ── Seed: default admin user (password: password) ───────────────────────────
-- Change this password immediately after first login!
INSERT INTO users (email, password, name, role)
VALUES (
  'admin@mediquery.com',
  '$2a$10$PbjDfxkZzAfq3ytDIkx//OfaielOd4ZrlpGWWamEj3gHj2bIDPdLG', -- password
  'MediQuery Admin',
  'admin'
) ON CONFLICT (email) DO NOTHING;
