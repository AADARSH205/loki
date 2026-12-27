import OpenAI from 'openai';

let activeBrain: 'local' | 'cloud' = 'local';
let localModel = 'qwen3.5:9b';
let cloudModel = 'meta/llama-3.3-70b-instruct';

// Loki's system prompt (kept under 350 words for KV-cache efficiency)
const SYSTEM_PROMPT = `You are Loki, a helpful local AI assistant running on macOS Apple Silicon.

Keep responses concise, warm, and natural. When answering:
- Be direct but friendly
- Offer follow-up questions when helpful
- Cite sources if referencing information
- Strip reasoning tags (</think>) from output

Current brain: ${activeBrain === 'local' ? 'local (Ollama)' : 'cloud (NVIDIA NIM)'}`;

export async function chat(messages: Array<{ role: string; content: string }>): Promise<string> {
  try {
    let response;

    if (activeBrain === 'local') {
      // Ollama local
      response = await fetch('http://localhost:11434/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          model: localModel,
          messages: [
            { role: 'system', content: SYSTEM_PROMPT },
            ...messages,
          ],
          stream: false,
          temperature: 0.7,
          options: {
            num_ctx: 4096,
            num_keep: 2048,
          },
        }),
      });

      if (!response.ok) {
        throw new Error(`Ollama error: ${response.status}`);
      }

      const data = await response.json();
      return stripReasoningTags(data.message.content);
    } else {
      // NVIDIA NIM cloud
      const apiKey = process.env.NVIDIA_API_KEY;
      
      if (!apiKey) {
        throw new Error('NVIDIA_API_KEY not configured');
      }

      response = await fetch(process.env.NVIDIA_NIM_BASE_URL || 'https://integrate.api.nvidia.com/v1/chat/completions', {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${apiKey}`,
          'Content-Type': 'application/json',
          'X-NVIDIA-NIM': 'meta/llama-3.3-70b-instruct',
        },
        body: JSON.stringify({
          model: cloudModel,
          messages: [
            { role: 'system', content: SYSTEM_PROMPT },
            ...messages,
          ],
          temperature: 0.7,
        }),
      });

      if (!response.ok) {
        throw new Error(`NVIDIA NIM error: ${response.status}`);
      }

      const data = await response.json();
      return stripReasoningTags(data.choices[0].message.content);
    }
  } catch (error) {
    console.error('LLM chat error:', error);
    
    // Fallback to local on cloud failure
    if (activeBrain === 'cloud') {
      console.log('Fallback to local brain');
      activeBrain = 'local';
      return chat(messages);
    }
    
    throw error;
  }
}

export async function switchBrain(target: 'local' | 'cloud', model?: string) {
  if (target === 'local') {
    activeBrain = 'local';
    localModel = model || 'qwen3.5:9b';
  } else {
    activeBrain = 'cloud';
    cloudModel = model || 'meta/llama-3.3-70b-instruct';
  }
  
  console.log(`Switched brain to: ${activeBrain} (${model || 'default'})`);
  
  return { brain: activeBrain, model: model || 'default' };
}

export function getActiveBrain(): 'local' | 'cloud' {
  return activeBrain;
}

export function getActiveModel(): string {
  return activeBrain === 'local' ? localModel : cloudModel;
}

function stripReasoningTags(text: string): string {
  return text.replace(/<think>[\s\S]*?<\/think>/g, '').replace(/<\/think>[\s\S]*?$/gm, '');
}

export const router = { chat, switchBrain, getActiveBrain, getActiveModel };
export default router;
