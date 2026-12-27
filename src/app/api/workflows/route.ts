import { NextRequest, NextResponse } from 'next/server';

export async function GET(request: NextRequest) {
  try {
    const { searchParams } = new URL(request.url);
    const type = searchParams.get('type');

    if (type === 'templates') {
      return NextResponse.json({
        templates: [
          { id: 'social-media', name: 'Social Media Post', category: 'Social Media', description: 'Generate posts for social platforms' },
          { id: 'news-digest', name: 'News Digest', category: 'Research', description: 'Summarize news sources' },
          { id: 'email-draft', name: 'Email Draft', category: 'Email & Productivity', description: 'Draft professional emails' },
          { id: 'meeting-prep', name: 'Meeting Prep', category: 'Email & Productivity', description: 'Prepare for meetings from calendar' },
        ],
      });
    }

    return NextResponse.json({ workflows: [] });
  } catch (error: any) {
    return NextResponse.json(
      { error: error.message || 'Workflows fetch failed' },
      { status: 500 }
    );
  }
}
