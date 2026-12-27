import { NextRequest, NextResponse } from 'next/server';

export async function GET(request: NextRequest) {
  try {
    // SSE stream for live activity updates
    const eventSource = new EventSource('/api/activity');
    // Return SSE headers
    return new Response(
      'data: {"type":"connected"}\n\n',
      {
        headers: {
          'Content-Type': 'text/event-stream',
          'Cache-Control': 'no-cache',
          Connection: 'keep-alive',
        },
      }
    );
  } catch (error: any) {
    return NextResponse.json(
      { error: error.message || 'Activity stream failed' },
      { status: 500 }
    );
  }
}
