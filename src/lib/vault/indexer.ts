import * as fs from 'fs';
import * as path from 'path';

export class VaultIndexer {
  private db: any;

  constructor() {
    this.db = null;
  }

  async index() {
    const vaultDir = path.join(process.cwd(), 'vault');

    if (!fs.existsSync(vaultDir)) {
      // Create vault directory if it doesn't exist
      fs.mkdirSync(vaultDir, { recursive: true } as any);
      // Seed starter notes
      await this.seedStarterNotes();
      return;
    }

    const files = fs.readdirSync(vaultDir, { recursive: true } as any) as string[];

    for (const file of files) {
      if (file.endsWith('.md')) {
        const filePath = path.join(vaultDir, file);
        const content = fs.readFileSync(filePath, 'utf-8');
        const folder = path.relative(vaultDir, filePath).replace(/\\/g, '/').replace(/\/$/, '');
        const title = file.replace(/\.md$/, '');

        // Check if already indexed
        const existing = this.db.prepare('SELECT id FROM vault_index WHERE path = ?').get(file);

        if (existing) {
          // Update existing
          this.db.prepare('UPDATE vault_index SET content = ?, folder = ? WHERE path = ?').run(content, folder, file);
        } else {
          // Insert new
          const id = `vault/${file.replace(/\.md$/, '')}`;
          this.db.prepare(`
            INSERT INTO vault_index (id, title, path, folder, content, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
          `).run(id, title, file, folder, content, new Date().toISOString());
        }
      }
    }
  }

  async seedStarterNotes() {
    const vaultDir = path.join(process.cwd(), 'vault');
    const starterNotes = [
      {
        title: 'Welcome',
        path: 'welcome.md',
        content: `# Welcome to Loki

## About
Loki is your local AI assistant running on macOS Apple Silicon.

## Core Features
- 🧠 Unified Brain Router (local Ollama + cloud NVIDIA NIM)
- 🎤 100% Local Voice Pipeline (Whisper STT + VoiceStudio TTS)
- 🌐 Local File Manager (PDF, DOCX, XLSX extraction)
- 🕸️ Playwright Browser (headless web browsing)
- 🎯 5-Agent Workflow Engine (research, copywriter, image, publisher, assistant)
- 🗄️ SQLite Local Brain (conversations, messages, files, vault)

## Quick Start
1. Chat with Ollama \`qwen3.5:9b\`
2. Upload files for extraction and search
3. Browse the web locally with Playwright
4. Create workflows with natural language
5. Connect your favorite apps (Gmail, Notion, etc.)

## Tips
- Press Cmd+K to quickly invoke the assistant
- Use the 3D orb to visualize the neural network
- Click vault notes to explore your Second Brain
`,
      },
      {
        title: 'Getting Started',
        path: 'getting-started.md',
        content: `# Getting Started with Loki

## Installation
Loki runs locally on macOS. No cloud required!

## First Steps
1. **Chat**: Open the Talk page and start chatting with \`qwen3.5:9b\`
2. **Voice**: Click the orb and start talking (Push-to-Talk or hands-free)
3. **Files**: Drag and drop PDF, DOCX, XLSX files for extraction
4. **Web**: Ask Loki to browse any website
5. **Workflows**: Type a natural language prompt to create a workflow

## Voice Studio
Loki uses VoiceStudio MLX for TTS. Download your voice profile here:
https://github.com/voicestudio-ai/voicestudio

## Ollama
Loki uses \`qwen3.5:9b\` for local AI. Install Ollama:
https://ollama.ai

## NVIDIA NIM
Optional cloud brain via NVIDIA NIM for larger models.

## Tips
- Check system preferences for orb style (ring/cube/face)
- Configure approval mode (ask_before_publish, ask_every_step, auto)
- Browse vault notes with wikilinks
`,
      },
      {
        title: 'Vault',
        path: 'vault.md',
        content: `# Second Brain Vault

This is your personal knowledge base. Create notes using \`[[wikilinks]]\` to connect ideas.

## Creating Notes
1. Navigate to the \`/network\` page
2. Click on the 3D Galaxy view
3. Create a new note or search existing ones
4. Use \`[[wikilink]]\` to connect to other notes

## Example Wikilinks
- \`[[Getting Started]]\` - Quick tips
- \`[[Vault]]\` - This note
- \`[[Welcome]]\` - About page

## Note Structure
Each note can contain:
- Plain text
- Tables
- Images
- Code blocks
- Wikilinks to other notes
`,
      },
      {
        title: 'Workflow Examples',
        path: 'workflows.md',
        content: `# Workflow Examples

## Research & Summarize
"Research the latest in AI safety and write a 500-word summary email to my inbox."

## Social Media Post
"Analyze this PDF file and create an Instagram post with hashtags."

## Meeting Prep
"Get my upcoming calendar events and pull relevant notes from the vault for meeting prep."

## Website Teardown
"Visit https://www.example.com and break down the tech stack used."

## YouTube Summary
"Summarize this YouTube video and save notes to my vault."

## Weekly Vault Review
"Review all my vault notes and create a weekly digest email."

## Tips
- Use natural language prompts
- Chain agents (research -> copywriter -> publisher)
- Approve steps or let it run automatically
`,
      },
      {
        title: 'Quick Notes',
        path: 'quick-notes.md',
        content: `# Quick Notes

## Meeting Notes
- [ ] Action items
- [ ] Decisions made
- [ ] Follow-ups

## Project Ideas
- [ ] Project name
- [ ] Description
- [ ] Status

## Bookmarks
- [ ] URL
- [ ] Notes

## Tags
Use \`#tags\` for categorization:
- \`#ai\`
- \`#productivity\`
- \`#design\`
- \`#code\`
`,
      },
      {
        title: 'Templates',
        path: 'templates.md',
        content: `# Templates

## Email Draft
Subject: {{subject}}
Hi {{name}},

{{body}}

Best,
{{signature}}

## Social Post
{{headline}}

{{body}}

#hashtags

## Meeting Agenda
1. Welcome
2. Review
3. Discussion
4. Action Items
5. Next Steps

## Project Brief
- **Name**: {{name}}
- **Goal**: {{goal}}
- **Timeline**: {{timeline}}
- **Deliverables**: {{deliverables}}
`,
      },
    ];

    for (const note of starterNotes) {
      const filePath = path.join(vaultDir, note.path);
      if (!fs.existsSync(filePath)) {
        fs.writeFileSync(filePath, String(note.content));
        console.log(`Seeded note: ${note.path}`);
      }
    }
  }

  async getNodes() {
    return this.db.prepare('SELECT * FROM vault_index ORDER BY created_at DESC').all();
  }

  async getLinks() {
    // Get wikilinks from content
    const nodes = await this.getNodes();
    const links: any[] = [];

    for (const node of nodes) {
      const wikilinks = node.content.match(/\[\[([^]]+)\]\]/g) || [];
      for (const link of wikilinks) {
        const target = link.replace(/\[\[|\]\]/g, '');
        links.push({
          from: node.path,
          to: target,
        });
      }
    }

    return links;
  }

  async searchVault(query: string, topK: number = 5) {
    const nodes = await this.getNodes();
    const queryLower = query.toLowerCase();

    const results = nodes.filter((node: any) => {
      const titleMatch = node.title.toLowerCase().includes(queryLower);
      const pathMatch = node.path.toLowerCase().includes(queryLower);
      const contentMatch = node.content.toLowerCase().includes(queryLower);
      return titleMatch || pathMatch || contentMatch;
    }).slice(0, topK);

    return results;
  }
}

export const indexer = new VaultIndexer();
export default indexer;
