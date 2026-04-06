# How the agent loop works

Source: https://platform.claude.com/docs/en/agent-sdk/agent-loop
Fetched: 2026-03-30
Publisher: Anthropic Claude Platform Docs

## Why this matters
This document explains the execution model behind the Claude Agent SDK. It is useful as a concrete runtime reference for harness design because it describes the actual control loop: prompt ingestion, tool calls, message streaming, compaction, permissions, sessions, and result handling.

Together with the two Anthropic engineering articles already in KB, this doc fills in the runtime mechanics layer: not just how to structure a harness conceptually, but how an SDK-driven agent loop actually behaves.

## Core ideas

### 1. The agent loop is turn-based
Each session follows a repeated cycle:
- receive prompt + system prompt + tools + history
- Claude evaluates current state
- Claude emits text and/or tool calls
- SDK executes tools
- tool results are fed back in
- repeat until Claude emits a final response with no tool calls

This means a harness should reason in turns, not just in “one prompt in, one answer out”.

### 2. Messages are first-class runtime state
The SDK emits a typed stream of messages, including:
- `SystemMessage`
- `AssistantMessage`
- `UserMessage`
- `StreamEvent`
- `ResultMessage`

This is important because a production harness can use message boundaries to:
- surface progress
- persist session IDs
- capture tool traces
- distinguish final success from interrupted execution

### 3. Tool execution is part of the loop, not an add-on
The agent loop treats tool usage as part of reasoning itself. Claude decides what to call, the SDK executes it, and the results become the next turn’s input.

That makes tool governance a core harness concern:
- what tools exist
- which are auto-approved
- which are denied
- which require approval
- whether they can run in parallel

### 4. Turn limits and budget limits are built-in safety rails
The SDK supports:
- `max_turns` / `maxTurns`
- `max_budget_usd` / `maxBudgetUsd`

These are essential harness controls for preventing runaway agents on vague or open-ended prompts.

### 5. Permission mode is a harness-level design choice
The SDK exposes permission modes such as:
- `default`
- `acceptEdits`
- `plan`
- `dontAsk` (TS only)
- `bypassPermissions`

This is a key harness design axis:
- planning agents may run in `plan`
- interactive dev agents may use `default`
- isolated autonomous agents may use stricter allowlists plus `acceptEdits`

### 6. Context grows continuously within a session
The context window includes:
- system prompt
- tool definitions
- CLAUDE.md and settings content
- conversation history
- tool inputs/outputs
- invoked skills

This reinforces a major harness principle: long sessions accumulate cost and noise. A harness should actively manage context pressure.

### 7. Compaction is helpful but not sufficient as a full continuity strategy
The SDK can compact older conversation history automatically. But compaction replaces detail with summaries, so not everything survives intact.

Important implication for harness design:
- durable rules belong in CLAUDE.md or equivalent persistent configuration
- critical working state should be written to files/artifacts, not left only in chat history

This aligns strongly with the earlier Anthropic harness articles.

### 8. Subagents help control context growth
Subagents start with fresh conversation state and only return their final response to the parent. This makes them useful for isolating subtasks and keeping the main loop lean.

Practical use cases:
- focused code search
- isolated QA runs
- side analyses
- specialized tool work

### 9. Hooks create a programmable control plane around the loop
Hooks such as:
- `PreToolUse`
- `PostToolUse`
- `UserPromptSubmit`
- `Stop`
- `SubagentStart` / `SubagentStop`
- `PreCompact`

allow a harness to intercept, validate, audit, archive, or transform execution at runtime.

This is one of the most important operational extensibility points in the SDK.

### 10. Sessions are resumable execution units
The SDK returns a session ID and allows later continuation. This makes session continuity an explicit runtime primitive rather than an ad hoc pattern.

## Practical design patterns to reuse
- Model the harness as a loop controller, not just a prompt wrapper.
- Treat tool permissions and tool scope as part of system design.
- Use turn and budget limits by default in production.
- Persist critical state outside the conversation, since compaction may summarize away details.
- Use subagents to isolate expensive or noisy subtasks.
- Use hooks to implement policy, auditing, approvals, and custom side effects.
- Persist session IDs so long tasks can resume instead of restarting.

## Relationship to the existing KB notes
This doc complements the other two Anthropic KB entries:

- `anthropic-effective-harnesses-for-long-running-agents-2026-03-30.md`
  - focuses on cross-context continuity via initializer/coding-agent patterns and artifacts
- `anthropic-harness-design-long-running-apps-2026-03-30.md`
  - focuses on planner/generator/evaluator role separation and richer QA loops
- this doc
  - explains the lower-level runtime mechanics that make those harnesses possible in an SDK

A useful stacked view is:
- runtime loop mechanics
- continuity and environment scaffolding
- multi-agent orchestration and evaluation

## My take
This document is the implementation-layer counterpart to the two engineering writeups. If the engineering articles explain what a good harness should do, this page explains what knobs the runtime actually gives you to build one: turns, message stream, permissions, compaction, hooks, sessions, and subagents.

## Tags
#agents #harness #agent-loop #claude-agent-sdk #runtime #tools #permissions #compaction #subagents #hooks #sessions #anthropic
