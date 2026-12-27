import Database from 'better-sqlite3';
import path from 'path';

const dbPath = path.join(process.cwd(), 'data', 'loki.db');

let db: Database.Database | null = null;

export function getDB(): Database.Database {
  if (!db) {
    db = new Database(dbPath);
    db.pragma('journal_mode = WAL');
    db.pragma('foreign_keys = ON');

    // Enable FTS5
    db.exec(`
      CREATE VIRTUAL TABLE IF NOT EXISTS vault_index_fts USING fts5(
        title, path, folder, content,
        tokenize='unicode61'
      )
    `);

    // Create tables
    db.exec(`
      CREATE TABLE IF NOT EXISTS assistant_settings (
        name TEXT PRIMARY KEY,
        value TEXT
      )
    `);

    db.exec(`
      CREATE TABLE IF NOT EXISTS conversations (
        id TEXT PRIMARY KEY,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        active INTEGER DEFAULT 1
      )
    `);

    db.exec(`
      CREATE TABLE IF NOT EXISTS messages (
        id TEXT PRIMARY KEY,
        conversation_id TEXT NOT NULL,
        role TEXT NOT NULL,
        content TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY (conversation_id) REFERENCES conversations(id)
      )
    `);

    db.exec(`
      CREATE TABLE IF NOT EXISTS files (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        path TEXT NOT NULL,
        mime_type TEXT,
        size INTEGER,
        created_at TEXT NOT NULL
      )
    `);

    db.exec(`
      CREATE TABLE IF NOT EXISTS files_extracted_text (
        id TEXT PRIMARY KEY,
        file_id TEXT NOT NULL,
        text TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY (file_id) REFERENCES files(id)
      )
    `);

    db.exec(`
      CREATE TABLE IF NOT EXISTS tool_events (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        args TEXT,
        status TEXT NOT NULL,
        result TEXT,
        created_at TEXT NOT NULL
      )
    `);

    db.exec(`
      CREATE TABLE IF NOT EXISTS app_snapshots (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        data TEXT,
        created_at TEXT NOT NULL
      )
    `);

    db.exec(`
      CREATE TABLE IF NOT EXISTS workflows (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        steps TEXT,
        status TEXT NOT NULL,
        approval_mode TEXT,
        created_at TEXT NOT NULL
      )
    `);

    db.exec(`
      CREATE TABLE IF NOT EXISTS workflow_steps (
        id TEXT PRIMARY KEY,
        workflow_id TEXT NOT NULL,
        step_order INTEGER NOT NULL,
        agent TEXT NOT NULL,
        input TEXT NOT NULL,
        output TEXT,
        status TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY (workflow_id) REFERENCES workflows(id)
      )
    `);

    db.exec(`
      CREATE TABLE IF NOT EXISTS workflow_schedules (
        id TEXT PRIMARY KEY,
        workflow_id TEXT NOT NULL,
        cron TEXT NOT NULL,
        enabled INTEGER DEFAULT 1,
        created_at TEXT NOT NULL,
        FOREIGN KEY (workflow_id) REFERENCES workflows(id)
      )
    `);

    db.exec(`
      CREATE TABLE IF NOT EXISTS vault_index (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        path TEXT NOT NULL,
        folder TEXT NOT NULL,
        content TEXT,
        created_at TEXT NOT NULL
      )
    `);

    // Seed assistant_settings
    const settings = [
      ['name', 'Loki'],
      ['active_brain', 'local'],
      ['local_model', 'qwen3.5:9b'],
      ['cloud_model', 'meta/llama-3.3-70b-instruct'],
      ['approval_mode', 'ask_before_publish'],
      ['orb_style', 'ring'],
    ];

    for (const [key, value] of settings) {
      db.prepare('INSERT OR REPLACE INTO assistant_settings (name, value) VALUES (?, ?)').run(key, JSON.stringify(value));
    }
  }

  return db;
}

export function closeDB() {
  if (db) {
    db.close();
    db = null;
  }
}

// Get assistant settings
export function getAssistantSettings() {
  const db = getDB();
  const settings: Record<string, any> = {};

  const rows = db.prepare('SELECT name, value FROM assistant_settings').all();
  for (const row of rows) {
    settings[row.name] = JSON.parse(row.value);
  }

  return settings;
}

// Save assistant settings
export function saveAssistantSettings(key: string, value: any) {
  const db = getDB();
  db.prepare('INSERT OR REPLACE INTO assistant_settings (name, value) VALUES (?, ?)').run(key, JSON.stringify(value));
}

// Get messages
export function getMessages(conversationId: string) {
  const db = getDB();
  return db.prepare(`
    SELECT m.*, c.active
    FROM messages m
    JOIN conversations c ON c.id = m.conversation_id
    WHERE m.conversation_id = ?
    ORDER BY m.created_at ASC
  `).all(conversationId);
}

// Save message
export function saveMessage(conversationId: string, role: string, content: string) {
  const db = getDB();
  const id = `msg_${Date.now()}_${Math.random().toString(36).slice(2)}`;
  const now = new Date().toISOString();

  db.prepare('INSERT INTO messages (id, conversation_id, role, content, created_at) VALUES (?, ?, ?, ?, ?)').run(
    id, conversationId, role, content, now
  );

  return id;
}

// Save conversation
export function saveConversation(id: string, active: boolean) {
  const db = getDB();
  db.prepare('UPDATE conversations SET active = ?, updated_at = ? WHERE id = ?').run(active, new Date().toISOString(), id);
}

// Get active conversation
export function getActiveConversation() {
  const db = getDB();
  return db.prepare('SELECT * FROM conversations WHERE active = 1 ORDER BY updated_at DESC LIMIT 1').get();
}

// Get tool events
export function getToolEvents(limit: number = 50) {
  const db = getDB();
  return db.prepare(`
    SELECT id, name, args, status, result, created_at
    FROM tool_events
    ORDER BY created_at DESC
    LIMIT ?
  `).all(limit);
}

// Save tool event
export function saveToolEvent(name: string, args: any, status: string, result: string) {
  const db = getDB();
  const id = `tool_${Date.now()}_${Math.random().toString(36).slice(2)}`;
  const now = new Date().toISOString();

  db.prepare(`
    INSERT INTO tool_events (id, name, args, status, result, created_at)
    VALUES (?, ?, ?, ?, ?, ?)
  `).run(id, name, JSON.stringify(args), status, result, now);

  return id;
}

// Get vault nodes
export function getVaultNodes() {
  const db = getDB();
  return db.prepare('SELECT * FROM vault_index ORDER BY created_at DESC').all();
}

// Get vault links (from FTS)
export function getVaultLinks(query: string) {
  const db = getDB();
  return db.prepare('SELECT * FROM vault_index_fts WHERE vault_index_fts MATCH ?').all(query);
}
