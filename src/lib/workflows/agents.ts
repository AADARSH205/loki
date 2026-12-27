import { chat } from '../llm/router';
import { webBrowse } from '../tools/executor';

export interface Agent {
  name: string;
  description: string;
  tools: string[];
}

export interface AgentRunner {
  name: string;
  execute: (input: string, context?: any) => Promise<any>;
}

export const agents: Agent[] = [
  {
    name: 'research',
    description: 'Gathers facts and references using web browsing and vault search',
    tools: ['web_browse', 'vault_search', 'file_search'],
  },
  {
    name: 'copywriter',
    description: 'Writes emails, social posts, captions, articles, and tables',
    tools: ['vault_search', 'file_search'],
  },
  {
    name: 'image',
    description: 'Generates or edits images via local API',
    tools: ['image_generate'],
  },
  {
    name: 'publisher',
    description: 'Executes write actions via Composio or local tools',
    tools: ['vault_write', 'macos_control', 'gmail_write', 'calendar_create'],
  },
  {
    name: 'assistant',
    description: 'General analysis, inbox triage, and cross-step synthesis',
    tools: ['vault_search', 'file_search', 'web_browse'],
  },
] as const;

export const agentRunners: Record<string, AgentRunner> = {
  research: {
    name: 'research',
    async execute(input: string, context?: any) {
      // Gather facts using web browsing and vault search
      const webResults = await webBrowse(input, { inspect_stack: false });
      const vaultResults = await searchVault(input, 5);
      
      return {
        type: 'research',
        web: webResults?.text || '',
        vault: vaultResults?.map((r: any) => r.content).join('\n\n') || '',
      };
    },
  },
  copywriter: {
    name: 'copywriter',
    async execute(input: string, context?: any) {
      // Write content based on input
      const prompt = `Write a ${input}`;
      const response = await chat([{ role: 'user', content: prompt }]);
      return { type: 'copywriter', content: response };
    },
  },
  image: {
    name: 'image',
    async execute(input: string, context?: any) {
      // Generate image prompt
      const prompt = `Generate this image: ${input}`;
      // In production, call image API here
      return { type: 'image', prompt: prompt };
    },
  },
  publisher: {
    name: 'publisher',
    async execute(input: string, context?: any) {
      // Execute write action
      const response = await chat([{ role: 'user', content: input }]);
      return { type: 'publisher', response };
    },
  },
  assistant: {
    name: 'assistant',
    async execute(input: string, context?: any) {
      // Synthesize and analyze
      const prompt = `Analyze and synthesize: ${input}`;
      const response = await chat([{ role: 'user', content: prompt }]);
      return { type: 'assistant', response };
    },
  },
};

export function searchVault(query: string, topK: number = 5) {
  return fetch('/api/vault?query=' + encodeURIComponent(query), {
    method: 'GET',
  }).then(r => r.json());
}

export async function executeAgent(agentName: string, input: string, context?: any) {
  const runner = agentRunners[agentName];
  if (!runner) {
    throw new Error(`Unknown agent: ${agentName}`);
  }
  
  return runner.execute(input, context);
}

export default { agents, agentRunners, executeAgent };
