# UGSOT AI Agent System - Agent Registry

This document catalogs all specialized agents in the UGSOT Autonomous Academic Agent System.

## Agent Overview

| Agent | File | Purpose | Invocation |
|-------|------|---------|------------|
| **Master Orchestrator** | `.opencode/agents/ugsot-orchestrator.md` | Coordinates all agents, maintains global state, delegates tasks, enforces quality | Entry point for all workflows |
| **LMS Analyst** | `.opencode/agents/lms-analyst.md` | Analyzes app architecture, maps interface, documents IPC bridges | On app update, new automation needs |
| **Course Analyst** | `.opencode/agents/course-analyst.md` | Extracts course info, analyzes materials, builds knowledge base | New course, new materials, pre-assignment |
| **Assignment Discovery** | `.opencode/agents/assignment-discovery.md` | Finds assignments, extracts questions, tracks deadlines | Scheduled daily, on-demand |
| **Researcher** | `.opencode/agents/researcher.md` | Researches topics, provides citations, distinguishes sources | Per assignment, on solver request |
| **Assignment Solver** | `.opencode/agents/assignment-solver.md` | Prepares answers, follows rubric, verifies code/math | After research complete |
| **Document Generator** | `.opencode/agents/document-generator.md` | Creates DOCX, PDF, PPTX, XLSX deliverables | After solver + reviewer approve |
| **Quality Reviewer** | `.opencode/agents/quality-reviewer.md` | Independent review, finds errors, verifies claims | Before every submission |
| **LMS Automation** | `.opencode/agents/lms-automation.md` | Controls app via IPC, navigates, extracts, submits | All app interactions |
| **Recovery Monitor** | `.opencode/agents/recovery-monitor.md` | Failure detection, checkpoints, retry, recovery | Continuous background |

## 6-Layer Roadmap

The following 6-layer structure replaces the original 10-phase framework. Each layer builds upon the previous one, forming a complete system for autonomous academic agent operation.

### Layer 0: Mac Control & OS Integration
**Purpose**: Provides low-level macOS system control with safety gatekeeping.
- `src/loki/tools/os_shell.py` — `run_shell()`, `run_applescript()`, `run_python()`
- Permission gates blocking `sudo`, `rm -rf`, `mkfs`, `dd`, `killall`, and paths touching `~/.loki/.env`, `~/.ssh`, `~/.keychain`
- 1,500-character output cap with excess saved to `~/.loki/tmp/out_<id>.txt`
- Interactive [y/N] confirmation for blocked commands; non-TTY defaults to deny

### Layer 1: Guardrails & Tool Contract
**Purpose**: Enforces output limits, structured results, and permission checks for all tools.
- `src/loki/core/guardrails.py` — `ToolResult` dataclass with 1,500-char MAX_OUTPUT_CHARS cap
- `require_confirmation()` gate: blocks unsafe commands without explicit user approval
- `is_blocked()`: checks command names and resolved paths against BLOCKED_COMMANDS / BLOCKED_PATHS
- `cap_output()`: truncates output >1,500 chars and saves full text to `~/.loki/tmp/`
- `_state_hash()` / `_check_noop()`: state-hash no-op detection for agent loops

### Layer 2: Reliable Agent Loop
**Purpose**: Provides iterative agent execution with circuit breakers and state integrity checks.
- `src/loki/core/loop.py` — `AgentLoop` class with 8-step maximum
- 8-step circuit breaker: stops loops exceeding 8 steps without completion
- State-hash no-op guard: blocks after 2 identical (tool, args, output) repetitions
- Tool dispatch: `run_shell`, `run_python`, `run_applescript` via `_run_tool()`
- `_is_task_complete()`: heuristic for detecting task completion in output
- `loki do "<task>"` CLI subcommand with `--plan` flag for dry-run validation

### Layer 3: CLI Interface
**Purpose**: Command-line entry point for all Loki operations.
- `src/loki/cli.py` — clean usage output without agent subcommands
- Removed: `agent status`, `agent register`, `agent discover` subcommands
- `loki do "<task>"` — execute task through the agent loop
- `loki do --plan "<task>"` — dry-run plan validation
- `loki doctor`, `loki prefs`, `loki memory`, `loki voice`, `loki wake` subcommands
- Unknown command handling with "Unknown command: <name>" error message

### Layer 4: Testing & Verification
**Purpose**: Comprehensive test suite validating all layers and integration points.
- `tests/test_loop_and_layer0.py` — 9 test groups covering:
  - Blocked commands (sudo, rm -rf) without confirmation
  - Output truncation >1,500 chars with file dump
  - 8-step circuit breaker activation
  - No-op guard stopping after 2 repeated states
  - ToolResult field validity (ok, output, error_type, fix_hint)
  - run_shell, run_applescript, run_python returning valid ToolResult
  - `loki do --plan` returning plan dict
  - `loki do` task execution without crashing
- All 16 tests pass (7 original + 9 new)

### Layer 5: Recovery & Monitoring
**Purpose**: Continuous background health monitoring and failure recovery.
- `RecoveryMonitor` — checks agent health, creates scheduled checkpoints
- `monitoring.json` — health, alerts, failure history
- `checkpoints.json` — checkpoint index, validation status
- `execution.json` — current execution plan, task progress
- `automation_session.json` — app session, window, route, tabs
- `courses.json` — course catalog, metadata, index status
- `assignments.json` — assignment queue, status, history

## Invocation Patterns

### 1. Full Assignment Pipeline (Sequential with Parallelization)
```python
# Orchestrator coordinates:
# Phase 1: Discovery (can parallelize across courses)
assignments = await assignment_discovery.discover_all()

# Phase 2: For each assignment (parallel if independent)
for assignment in assignments:
    course_ctx = await course_analyst.analyze(assignment.courseId)
    research = await researcher.research(assignment, course_ctx)
    solution = await solver.solve(assignment, research, course_ctx)
    review = await reviewer.review(solution, assignment, research)
    if review.needs_revision:
        solution = await solver.revise(solution, review)
        review = await reviewer.review(solution, assignment, research)
    deliverable = await doc_generator.generate(solution, assignment)
    if await human_approve(deliverable):
        await lms_automation.submit(assignment, deliverable)
```

### 2. On-Demand Single Assignment
```python
# User requests: "Process assignment A3-CS101"
assignment = await assignment_discovery.get("A3-CS101")
course_ctx = await course_analyst.analyze(assignment.courseId)
research = await researcher.research(assignment, course_ctx)
solution = await solver.solve(assignment, research, course_ctx)
review = await reviewer.review(solution, assignment, research)
# ... continue
```

### 3. Background Monitoring (Continuous)
```python
# Recovery Monitor runs continuously:
while True:
    check_all_agents_healthy()
    create_scheduled_checkpoint()
    detect_stale_tasks()
    cleanup_old_checkpoints()
    sleep(30)
```

## State Files

All persistent state in `state/`:

| File | Owner | Description |
|------|-------|-------------|
| `courses.json` | Course Analyst | Course catalog, metadata, index status |
| `assignments.json` | Assignment Discovery | Assignment queue, status, history |
| `execution.json` | Orchestrator | Current execution plan, task progress |
| `checkpoints.json` | Recovery Monitor | Checkpoint index, validation status |
| `automation_session.json` | LMS Automation | App session, window, route, tabs |
| `monitoring.json` | Recovery Monitor | Health, alerts, failure history |

## Communication Protocol

All inter-agent communication via **structured JSON** passed through Orchestrator:

```json
{
  "taskId": "task-20261207-001",
  "fromAgent": "orchestrator",
  "toAgent": "researcher",
  "action": "research",
  "payload": { ... },
  "context": { "assignmentId": "A3-CS101", "courseId": "CS101" },
  "requirements": { "timeout": 300, "maxSources": 20 },
  "callback": "orchestrator.handle_research_complete"
}
```

## Error Handling

Each agent returns structured results:

```json
{
  "success": true,
  "result": { ... },
  "metadata": { "durationMs": 1234, "tokensUsed": 5678 }
}
```

```json
{
  "success": false,
  "error": {
    "category": "TRANSIENT|RESOURCE|LOGIC_ERROR|EXTERNAL_BLOCKER|CRITICAL",
    "message": "Human-readable description",
    "details": { ... },
    "recoverable": true,
    "suggestedRetry": { "delayMs": 2000, "maxRetries": 3 }
  },
  "partialResult": { ... }
}
```

## Model Assignment

| Agent | Recommended Model | Reason |
|-------|------------------|--------|
| Orchestrator | Nemotron 3 Ultra | Complex reasoning, coordination |
| LMS Analyst | Nemotron 3 Ultra | Technical analysis, reverse engineering |
| Course Analyst | Nemotron 3 Ultra | Large context, synthesis |
| Assignment Discovery | Nemotron 3 Ultra | Visual parsing, structured extraction |
| Researcher | Nemotron 3 Ultra | Web research, citation management |
| Assignment Solver | Nemotron 3 Ultra | Problem solving, code generation |
| Document Generator | Nemotron 3 Ultra | Format expertise, template application |
| Quality Reviewer | Nemotron 3 Ultra | Critical analysis, verification |
| LMS Automation | Nemotron 3 Ultra | IPC protocol, error recovery |
| Recovery Monitor | Nemotron 3 Ultra | Pattern recognition, diagnosis |

*Note: All agents currently use the primary configured model (nvidia/nemotron-3-ultra-550b-a55b). If additional models are configured, assign per above.*

## Adding New Agents

1. Create `.opencode/agents/<name>.md` following the template
2. Register in this AGENTS.md
3. Define input/output JSON schemas
4. Add to Orchestrator's delegation logic
5. Create integration tests

## Version History

| Version | Date | Changes |
|---------|------|---------|
| 1.0.0 | 2026-12-07 | Initial agent definitions. Replaces 10-phase structure with 6-layer roadmap. Phase 10 agent network integration removed entirely. |