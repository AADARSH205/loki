import * as fs from 'fs';
import * as path from 'path';
import { indexer } from './indexer';

export interface VaultNode {
  id: string;
  title: string;
  path: string;
  folder: string;
  content: string;
  created_at: string;
}

export interface VaultLink {
  from: string;
  to: string;
}

export interface VaultResult {
  nodes: VaultNode[];
  links: VaultLink[];
}

export class Vault {
  async init() {
    await indexer.index();
  }

  async getNodes(): Promise<VaultNode[]> {
    return indexer.getNodes();
  }

  async getLinks(): Promise<VaultLink[]> {
    return indexer.getLinks();
  }

  async search(query: string, topK: number = 5): Promise<VaultNode[]> {
    return indexer.searchVault(query, topK);
  }

  async write(notePath: string, content: string) {
    const vaultDir = path.join(process.cwd(), 'vault');
    const fullPath = path.join(vaultDir, notePath);
    const folder = path.relative(vaultDir, fullPath).replace(/\\/g, '/').replace(/\/$/, '');
    const title = path.relative(vaultDir, fullPath).split('/').pop()?.replace(/\.md$/, '') || '';
    
    const id = `vault/${notePath.replace(/\.md$/, '')}`;
    
    // Insert or update
    const db = (await import('../db/sqlite')).getDB();
    db.prepare(`
      INSERT INTO vault_index (id, title, path, folder, content, created_at)
      VALUES (?, ?, ?, ?, ?, ?)
      ON CONFLICT(id) DO UPDATE SET
        title = excluded.title,
        path = excluded.path,
        folder = excluded.folder,
        content = excluded.content
    `).run(id, title, notePath, folder, content, new Date().toISOString());
  }

  async delete(notePath: string) {
    const vaultDir = path.join(process.cwd(), 'vault');
    const fullPath = path.join(vaultDir, notePath);
    const db = (await import('../db/sqlite')).getDB();
    
    db.prepare('DELETE FROM vault_index WHERE path = ?').run(notePath);
    
    // Also delete from FTS
    db.prepare('DELETE FROM vault_index_fts WHERE vault_index_fts MATCH ?').run(notePath);
  }
}

export const vault = new Vault();
export default vault;
