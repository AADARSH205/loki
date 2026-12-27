# Loki — Local AI Assistant Architecture Summary

## Current State (Post-Audit)

### Existing Components
- **Python Backend**: `src/loki/` package with CLI entry point
- **SQLite Store**: SQLite module with 10 tables defined in docs
- **Voice Tools**: `os_shell.py`, `web.py`, `screen.py`, `builder.py`
- **HUD App**: Swift `LokiApp/main.swift` (pure-Swift HUD)
- **Composio Support**: `@composio/core` installed, API routes defined

### Missing Components
- **Next.js 16**: Not installed
- **Three.js + Three-force-graph**: Not installed
- **Playwright Browser**: Not installed
- **5 AI Agents**: Not implemented
- **Workflow Engine**: Not implemented

## Phase 1 Requirements
Install Next.js 16, React 19, Tailwind CSS v4, lucide-react, zod, openai, better-sqlite3, @types/better-sqlite3, three, @types/three, 3d-force-graph, react-markdown, remark-gfm, sonner.

## Phase 2 Requirements
Install ffmpeg, unpdf, mammoth, exceljs, jszip, sharp. Install playwright-core and @composio/core.

## Phase 3 Requirements
Implement 5 AI agents (research, copywriter, image, publisher, assistant), background worker/scheduler, workflows UI with 4 tabs.

## Verification Gates
- `npm run build` must pass without errors
- All features must be wired end-to-end and verified with real commands
