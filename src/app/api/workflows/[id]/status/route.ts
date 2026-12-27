import { NextRequest, NextResponse } from 'next/server';

export async function GET(
  request: NextRequest,
  { params }: { params: Promise<{ id: string }> }
) {
  try {
    const { id } = await params;

    // In production, fetch from SQLite
    return NextResponse.json({
      id,
      name: 'Research & Write',
      status: 'running',
      current_step: 1,
      total_steps: 2,
      steps: [
        { id: 'step-1', status: 'completed', agent: 'research', output: 'Gathered 5 sources' },
        { id: 'step-2', status: 'running', agent: 'copywriter', output: null },
      ],
      created_at: new Date(Date.now() - 1000 * 60 * 5).toISOString(),
      updated_at: new Date().toISOString(),
    });
  } catch (error: any) {
    return NextResponse.json(
      { error: error.message || 'Workflow status fetch failed' },
      { status: 500 }
    );
  }
}
