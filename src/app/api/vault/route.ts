import { NextRequest, NextResponse } from 'next/server';

export async function GET(request: NextRequest) {
  try {
    // In production, this would connect to SQLite
    // For now, return a sample structure for the 3D Force-Graph

    const nodes = [
      { id: 'welcome', label: 'Welcome', group: 0, x: 0, y: 0 },
      { id: 'getting-started', label: 'Getting Started', group: 1 },
      { id: 'architecture', label: 'Architecture', group: 1 },
      { id: 'deployment', label: 'Deployment', group: 1 },
      { id: 'best-practices', label: 'Best Practices', group: 1 },
    ];

    const links = [
      { source: 'welcome', target: 'getting-started' },
      { source: 'welcome', target: 'architecture' },
      { source: 'architecture', target: 'deployment' },
      { source: 'architecture', target: 'best-practices' },
      { source: 'getting-started', target: 'deployment' },
    ];

    return NextResponse.json({ nodes, links });
  } catch (error: any) {
    return NextResponse.json(
      { error: error.message || 'Vault fetch failed' },
      { status: 500 }
    );
  }
}

export async function POST(request: NextRequest) {
  try {
    const { query, topK = 5 } = await request.json();

    // In production, search SQLite FTS5 index
    const results = [
      { id: 'getting-started', title: 'Getting Started', snippet: `Welcome to Loki. ${query}...` },
      { id: 'architecture', title: 'Architecture', snippet: `Loki's architecture. ${query}...` },
    ].filter(r => r.snippet.toLowerCase().includes(query.toLowerCase()));

    return NextResponse.json({ results: results.slice(0, topK) });
  } catch (error: any) {
    return NextResponse.json(
      { error: error.message || 'Vault search failed' },
      { status: 500 }
    );
  }
}
