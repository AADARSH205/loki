import { NextRequest, NextResponse } from 'next/server';

export async function POST(request: NextRequest) {
  try {
    const { prompt } = await request.json();

    // In production, this would generate a workflow plan from the natural language prompt
    // and save to SQLite workflow_schedules table

    const plan = {
      id: crypto.randomUUID(),
      name: 'Research & Write',
      steps: [
        { id: 'step-1', agent: 'research', description: 'Gather facts and references' },
        { id: 'step-2', agent: 'copywriter', description: 'Draft content' },
      ],
      status: 'queued',
      created_at: new Date().toISOString(),
    };

    return NextResponse.json(plan);
  } catch (error: any) {
    return NextResponse.json(
      { error: error.message || 'Workflow plan failed' },
      { status: 500 }
    );
  }
}
