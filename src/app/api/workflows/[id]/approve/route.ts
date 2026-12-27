import { NextRequest, NextResponse } from 'next/server';

export async function POST(
  request: NextRequest,
  { params }: { params: Promise<{ id: string }> }
) {
  try {
    const { id } = await params;

    // In production, this would update the workflow status to 'running'
    // and notify the background worker

    return NextResponse.json({
      success: true,
      message: 'Workflow approved and started',
      workflowId: id,
    });
  } catch (error: any) {
    return NextResponse.json(
      { error: error.message || 'Workflow approval failed' },
      { status: 500 }
    );
  }
}
