import { NextRequest, NextResponse } from 'next/server';

export async function GET(request: NextRequest) {
  try {
    // In production, fetch from SQLite
    return NextResponse.json({
      conversations: 42,
      messages: 156,
      spokenMinutes: 12.5,
      voiceShare: 78,
      recentConversations: [
        { id: 1, name: 'Research Notes', local_model: 'qwen3.5:9b', last_message: new Date().toISOString() },
        { id: 2, name: 'Project Planning', local_model: 'qwen3.5:9b', last_message: new Date(Date.now() - 1000 * 60 * 30 * 5).toISOString() },
      ],
    });
  } catch (error: any) {
    return NextResponse.json(
      { error: error.message || 'Stats fetch failed' },
      { status: 500 }
    );
  }
}
