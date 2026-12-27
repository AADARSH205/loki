import { NextRequest, NextResponse } from 'next/server';

export async function POST(request: NextRequest) {
  try {
    const { messages } = await request.json();

    if (!messages || !Array.isArray(messages)) {
      return NextResponse.json({ error: 'Messages array required' }, { status: 400 });
    }

    // Get active brain from environment
    const activeBrain = process.env.ACTIVE_BRAIN || 'local';
    const model = process.env.LOCAL_MODEL || 'qwen3.5:9b';
    const ollamaUrl = process.env.OLLAMA_BASE_URL || 'http://localhost:11434';
    const nimUrl = process.env.NVIDIA_NIM_BASE_URL || 'https://integrate.api.nvidia.com/v1';
    const apiKey = process.env.NVIDIA_API_KEY || '';

    // System prompt (keep under 350 words for Ollama KV-cache efficiency)
    const systemPrompt = `You are Loki, a helpful local AI assistant. Respond concisely, stay in character, and avoid lengthy intros. Keep responses under 150 words unless requested otherwise. Strip any reasoning tags (</think>) from your output.`;

    const userMessage = messages[messages.length - 1];

    // Route to local or cloud
    if (activeBrain === 'local') {
      // Ollama local
      const response = await fetch(`${ollamaUrl}/api/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          model,
          messages: [
            { role: 'system', content: systemPrompt },
            ...messages.filter(m => m.role !== 'system'),
          ],
          stream: false,
          temperature: 0.7,
          top_p: 0.9,
          top_k: 50,
          seed: 42,
        }),
      });

      if (!response.ok) {
        throw new Error(`Ollama error: ${response.statusText}`);
      }

      const data = await response.json();
      let content = data.message.content;

      // Strip reasoning tags
      content = content.replace(/<think>[\s\S]*?<\/think>/g, '').trim();

      return NextResponse.json({
        messages: [...messages, { role: 'assistant', content }],
      });
    } else {
      // NVIDIA NIM cloud
      const response = await fetch(`${nimUrl}/chat/completions`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${apiKey}`,
        },
        body: JSON.stringify({
          model: 'meta/llama-3.3-70b-instruct',
          messages: [
            { role: 'system', content: systemPrompt },
            ...messages.filter(m => m.role !== 'system'),
          ],
          temperature: 0.7,
          top_p: 0.9,
          max_tokens: 1024,
        }),
      });

      if (!response.ok) {
        throw new Error(`NIM error: ${response.statusText}`);
      }

      const data = await response.json();
      const content = data.choices[0].message.content;

      return NextResponse.json({
        messages: [...messages, { role: 'assistant', content }],
      });
    }
  } catch (error: any) {
    console.error('Chat error:', error);
    return NextResponse.json(
      { error: error.message || 'Chat failed' },
      { status: 500 }
    );
  }
}
