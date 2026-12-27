import { NextRequest, NextResponse } from 'next/server';

export async function GET(request: NextRequest) {
  try {
    // In production, fetch from SQLite tool_events table
    const events = [
      { id: 1, name: 'chat', started_at: new Date().toISOString(), result: 'User asked about weather' },
      { id: 2, name: 'web_browse', started_at: new Date(Date.now() - 1000 * 60 * 5).toISOString(), result: 'Loaded example.com' },
    ];

    return NextResponse.json(events);
  } catch (error: any) {
    return NextResponse.json(
      { error: error.message || 'Activity fetch failed' },
      { status: 500 }
    );
  }
}
