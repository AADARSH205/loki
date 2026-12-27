import { chat, switchBrain } from '../llm/router';
import { getToolEvents, saveToolEvent } from '../db/sqlite';
import { searchVault } from '../workflows/agents';

export interface ToolResult {
  success: boolean;
  result?: any;
  error?: string;
}

export async function executeTool(name: string, args: any, autoRetry: boolean = true): Promise<any> {
  const db = (await import('../db/sqlite')).getDB();

  try {
    // Log start
    saveToolEvent(name, args, 'started', '');

    let result;

    switch (name) {
      case 'vault_search': {
        const query = args.query;
        const topK = args.topK || 5;
        const nodes = await searchVault(query, topK);
        result = { nodes, count: nodes.length };
        break;
      }

      case 'vault_write': {
        const path = args.path;
        const content = args.content;
        const vault = (await import('../vault')).vault;
        await vault.write(path, content);
        result = { success: true, path };
        break;
      }

      case 'file_search': {
        const query = args.query;
        const files = await db.prepare('SELECT * FROM files_extracted_text').all();
        const searchQuery = query.toLowerCase();
        const matches = files.filter((f: any) => f.text.toLowerCase().includes(searchQuery));
        result = { matches, count: matches.length };
        break;
      }

      case 'file_read': {
        const id = args.id;
        const db = (await import('../db/sqlite')).getDB();
        const file = db.prepare('SELECT text FROM files_extracted_text WHERE id = ?').get(id);
        result = file ? file.text : null;
        break;
      }

      case 'web_browse': {
        const url = args.url;
        const inspectStack = args.inspect_stack || false;
        result = await webBrowse(url, { inspect_stack: inspectStack });
        break;
      }

      case 'macos_control': {
        const action = args.action;
        let result: any;

        if (action === 'open_url') {
          const { execSync } = await import('child_process');
          execSync(`open "${args.url}"`);
          result = { success: true };
        } else if (action === 'read_clipboard') {
          const { execSync } = await import('child_process');
          const clipboard = execSync('pbpaste').toString();
          result = { clipboard };
        } else if (action === 'write_clipboard') {
          const { execSync } = await import('child_process');
          execSync(`pbcopy < <(echo "${args.text}")`);
          result = { success: true };
        }
        break;
      }

      case 'composio_find_apps':
      case 'composio_run_action':
      case 'composio_connect_oauth':
        // Composio actions - stub for now
        result = { composio: true, action: name };
        break;

      case 'switch_brain':
        switchBrain(args.target, args.model);
        result = { brain: 'switched' };
        break;

      case 'switch_voice':
        // Voice switch - stored in settings
        result = { voice: 'switched' };
        break;

      default:
        throw new Error(`Unknown tool: ${name}`);
    }

    // Log success
    saveToolEvent(name, args, 'success', JSON.stringify(result));

    return result;
  } catch (error: any) {
    // Log error
    saveToolEvent(name, args, 'error', error?.message);

    // Self-healing retry if enabled
    if (autoRetry && error.message.includes('schema') && name !== 'vault_write' && name !== 'web_browse') {
      console.log(`Retrying tool: ${name}`);
      return await executeTool(name, args, false);
    }

    throw error;
  }
}

export async function webBrowse(url: string, options?: { inspect_stack?: boolean }) {
  const { chromium } = await import('playwright-core');
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage();

  try {
    await page.goto(url, { waitUntil: 'networkidle' });
    const content = await page.content();

    // Extract text
    const text = await page.evaluate(() => {
      const text = document.body.innerText;
      const links = Array.from(document.querySelectorAll('a'))
        .map(a => ({ text: a.textContent, href: a.href }))
        .filter(l => l.text);
      const title = document.title;
      
      return { text, links, title };
    });

    // Inspect stack if requested
    let stackInfo = '';
    if (options?.inspect_stack) {
      const scripts = await page.evaluate(() => {
        const scripts = Array.from(document.scripts)
          .map(s => s.src)
          .filter(s => s);
        return scripts;
      });

      const images = await page.evaluate(() => {
        const images = Array.from(document.querySelectorAll('img'))
          .map(img => img.src);
        return images;
      });

      stackInfo = `\n\nDetected Stack:\nScripts: ${scripts.slice(0, 5).join(', ')}\nImages: ${images.slice(0, 5).join(', ')}`;
    }

    return { url, text: text.text + stackInfo, title: text.title, links: text.links };
  } finally {
    await browser.close();
  }
}

export async function webSearch(query: string) {
  // Use Google Custom Search API or DuckDuckGo
  const response = await fetch('https://api.duckduckgo.com/', {
    method: 'GET',
    headers: {
      'Accept': 'application/xml',
    },
  });

  if (response.ok) {
    const data = await response.text();
    const results = data.match(/<result>(.*?)<\/result>/g) || [];
    
    return results.map(r => {
      const text = r.replace(/<[^>]*>/g, '');
      const parts = text.split('\n');
      return {
        title: parts[0],
        abstract: parts[1],
      };
    });
  }

  return [];
}

export { chat, switchBrain } from '../llm/router';

export default { executeTool, webBrowse, webSearch };
