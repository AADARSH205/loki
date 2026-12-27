import { NextRequest, NextResponse } from 'next/server';

export async function POST(request: NextRequest) {
  try {
    const { text, voice } = await request.json();

    if (!text) {
      return NextResponse.json(
        { error: 'Text required' },
        { status: 400 }
      );
    }

    // Try VoiceStudio first
    const voicestudioUrl = process.env.VOICESTUDIO_URL || 'http://127.0.0.1:8000';
    const profileId = process.env.VOICESTUDIO_PROFILE_ID;

    let audioBuffer: ArrayBuffer;

    if (profileId) {
      // Call VoiceStudio
      const response = await fetch(`${voicestudioUrl}/v1/audio/speech`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'audio/wav',
        },
        body: JSON.stringify({
          model: 'tts-1',
          voice: profileId,
          input: text,
          language: 'en',
          response_format: 'wav',
        }),
      });

      if (!response.ok) {
        throw new Error(`VoiceStudio error: ${response.statusText}`);
      }

      audioBuffer = await response.arrayBuffer();
    } else {
      // macOS say fallback
      await import('child_process').then(async cp => {
        const { execSync } = cp;
        execSync(`say "${text.replace(/"/g, '\\"')}"`, { stdio: 'pipe' });
      });
      
      // Return empty WAV for now (can be improved)
      audioBuffer = new ArrayBuffer(0);
    }

    return new Response(audioBuffer, {
      headers: { 'Content-Type': 'audio/wav' },
    });
  } catch (error: any) {
    console.error('TTS error:', error);
    return NextResponse.json(
      { error: error.message || 'TTS failed' },
      { status: 500 }
    );
  }
}
