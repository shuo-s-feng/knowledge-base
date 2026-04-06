# Effective harnesses for long-running agents

Source: https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents
Fetched: 2026-03-30
Publisher: Anthropic Engineering
Author: Justin Young

## Why this matters
This article focuses on a practical harness pattern for getting long-running coding agents to make steady progress across multiple context windows. Compared with the newer planner/generator/evaluator article, this one is more foundational and operational: it explains how to keep work coherent when each fresh agent session starts with no memory.

## Core ideas

### 1. Compaction alone is not enough
Anthropic found that even with context compaction, long-running coding agents still fail in predictable ways:
- trying to do too much in one session
- leaving half-finished, poorly documented work
- prematurely deciding the whole project is complete

### 2. Use two distinct roles across sessions
The harness separates work into:
- Initializer agent: runs once at the beginning to scaffold the environment
- Coding agent: runs repeatedly, each time making incremental progress and leaving clean handoff artifacts

The distinction is prompt-level, not a fundamentally different runtime.

### 3. Create explicit artifacts for cross-session continuity
The initializer sets up several key files:
- `init.sh`: reproducible environment start-up script
- `claude-progress.txt`: progress log for future sessions
- feature list file (preferably JSON): a structured list of end-to-end requirements/tests
- initial git commit: baseline state for recovery and history

The main insight is that these artifacts substitute for persistent memory across context windows.

### 4. Prefer JSON for feature tracking
Anthropic found JSON more robust than Markdown for a feature/test list because the model was less likely to casually rewrite or corrupt it.

Each feature is represented with steps and a `passes` field, and agents are instructed to only toggle pass/fail status rather than rewrite the spec.

### 5. Force incremental progress
A crucial harness instruction is: work on one feature at a time.

This prevents the agent from trying to one-shot the whole app and makes each session end in a mergeable state.

### 6. End every session in a clean state
The coding agent should:
- read progress notes and git logs at the start
- run the app and verify basic functionality first
- implement one feature
- test it end-to-end
- commit changes with a descriptive message
- update progress notes

This mirrors good human engineering practice and makes handoffs much more reliable.

### 7. End-to-end testing matters more than code-only checks
Anthropic observed that agents often mark features complete too early if they only rely on code inspection, unit tests, or curl. Browser automation tools improved results significantly because they let the model verify functionality from a user perspective.

## Practical design patterns to reuse
- Separate first-run setup from repeated coding sessions.
- Generate a structured feature/test inventory early.
- Store session continuity in files, not just chat context.
- Have agents verify the app starts and core flows still work before touching new code.
- Ask for one-feature-at-a-time progress.
- Use git commits plus progress logs as the handoff protocol.
- Prefer E2E verification over shallow success signals.

## Failure modes and fixes from the article
- Premature “done” → maintain a feature list with failing items still visible.
- Broken handoffs → require progress notes + git history + startup verification.
- False completion of features → only mark as passing after real testing.
- Wasted time rediscovering how to run the app → keep a reusable `init.sh`.

## Relationship to the newer Anthropic article
This article is the earlier, simpler harness pattern.

A useful mental model:
- This article: initializer + coding agent + artifacts across context windows
- Newer article: planner + generator + evaluator, with stronger role separation and more explicit QA/evaluation loops

So this piece is the operational baseline, while the newer one extends the pattern toward richer multi-agent orchestration.

## My take
The strongest lesson here is that long-running agent reliability often comes less from “more intelligence” and more from disciplined environment design: explicit artifacts, incremental scope, clean session boundaries, and verifiable handoffs.

## Tags
#agents #harness #long-running-agents #context-engineering #autonomous-coding #git #e2e-testing #anthropic
