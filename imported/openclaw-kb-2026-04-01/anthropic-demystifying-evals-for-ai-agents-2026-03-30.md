# Demystifying evals for AI agents

Source: https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents
Fetched: 2026-03-30
Publisher: Anthropic Engineering

## Why this matters
This article is a practical guide to evaluating agentic systems, especially multi-turn agents that use tools and modify state. It is important because agent evals are substantially harder than single-turn LLM evals: agents act over time, intermediate mistakes can compound, and outcomes are often determined by changes in the environment rather than final text alone.

In the context of the existing KB, this piece complements the harness articles by answering a different question: once you have an agent harness, how do you know whether it is actually getting better?

## Core ideas

### 1. Agent evals measure the harness + model together
Anthropic explicitly distinguishes:
- agent harness / scaffold: the system that orchestrates tools, inputs, and outputs
- evaluation harness: the system that runs tasks, captures traces, grades outcomes, and aggregates results

This is important because when an “agent” improves or regresses, the cause may be in prompting, tools, environment, grader design, or runtime structure—not just the base model.

### 2. Define the basic evaluation units clearly
Useful terms from the article:
- task: one test case with input and success criteria
- trial: one attempt at a task
- grader: logic that scores some aspect of performance
- transcript / trace / trajectory: the full multi-turn record
- outcome: final environment state after the run
- evaluation suite: a collection of tasks for a target behavior/capability

This vocabulary is worth standardizing in any internal eval system.

### 3. For agents, outcomes often matter more than final wording
A transcript might end with “Done,” but what matters is whether the environment actually changed correctly.

Examples:
- Was the flight really booked?
- Was the refund actually processed?
- Did the codebase really pass tests?
- Did the browser task really modify the target page state?

A major implication is that many strong agent evals should grade environment state, not just textual answers.

### 4. Use multiple grader types together
Anthropic recommends combining three grader families:

#### Code-based graders
Examples:
- exact / regex / fuzzy string match
- deterministic tests
- static analysis
- tool-call verification
- transcript metrics
- state verification

Strengths:
- fast
- cheap
- reproducible
- easy to debug

Weaknesses:
- brittle
- poor at nuance

#### Model-based graders
Examples:
- rubric scoring
- pairwise comparison
- reference-based judging
- multi-judge consensus

Strengths:
- handles nuance and open-ended outputs
- scalable compared with humans

Weaknesses:
- non-deterministic
- more expensive
- needs human calibration

#### Human graders
Examples:
- SME review
- spot checks
- A/B review

Strengths:
- highest quality judgment
- useful for calibration

Weaknesses:
- slow and expensive

The recurring pattern is: use deterministic graders where possible, LLM graders where needed, humans for calibration and validation.

### 5. Separate capability evals from regression evals
Anthropic makes an important distinction:
- capability / quality evals: “what can the agent do?”
- regression evals: “did the agent keep the abilities it already had?”

Good capability evals start hard and may have low pass rates.
Good regression evals should usually be near 100% pass.

As behaviors stabilize, capability tests can “graduate” into regression tests.

### 6. Different agent types need different eval strategies
The article gives patterns for:
- coding agents
- conversational agents
- research agents
- computer-use agents

#### Coding agents
Best suited to deterministic graders:
- unit/integration tests
- static analysis
- optional transcript/tool-use checks
- optional code-quality LLM rubric

#### Conversational agents
Need both:
- state/outcome checks
- quality/interaction rubrics
- often a user-simulator LLM

#### Research agents
Need mixed grading:
- groundedness against retrieved sources
- coverage of required facts
- source quality checks
- LLM rubric for synthesis quality
- periodic expert calibration

#### Computer-use agents
Need real/sandboxed environments and outcome verification:
- GUI state
- backend state
- file system or app state
- browser/OS task completion checks

### 7. Non-determinism is a first-class eval concern
Agent behavior varies from run to run, so a single attempt is often misleading.

Two useful metrics:
- pass@k: probability of at least one success in k attempts
- pass^k: probability that all k attempts succeed

Interpretation:
- pass@k is useful when “one valid solution is enough”
- pass^k is useful when reliability/consistency matters

This is one of the most important distinctions for product teams: some systems need occasional brilliance, others need boring reliability.

### 8. Start evals early, with a small dataset
Anthropic explicitly warns against waiting for hundreds of tasks.

Practical starting point:
- 20–50 tasks
- drawn from manual tests, common user flows, and real failures
- prioritize by user impact

This mirrors good product practice: start from the cases people actually care about.

### 9. Good tasks must be unambiguous and solvable
A strong eval task should be one where two experts would independently agree on pass/fail.

Anthropic recommends:
- writing clear task specs
- ensuring graders only test things explicit in the task
- creating reference solutions that pass all graders

A useful rule from the article:
If a frontier model gets 0% pass across many trials, the problem is often the task or grader—not the model.

### 10. Balanced problem sets matter
Don’t only test when a behavior should happen; also test when it should not happen.

Example:
- if you only test “agent should search,” the agent may over-search
- you also need tasks where the agent should answer without searching

This prevents one-sided optimization.

### 11. Stable environments are part of eval quality
Each trial should start from a clean, isolated environment.

Otherwise you risk:
- shared-state contamination
- flaky infrastructure causing correlated failures
- agents gaining unintended advantages from prior trial artifacts

This is especially important for coding and computer-use evals.

### 12. Grade outcomes more than paths
A subtle but important recommendation:
- don’t over-constrain the exact tool sequence
- avoid brittle path-based grading
- prefer judging what was achieved, not every step taken

This matters because strong agents may solve tasks in valid ways the eval designer did not anticipate.

### 13. LLM judges require calibration and structure
Anthropic recommends:
- explicit rubrics
- separate grading dimensions where possible
- “Unknown” escape hatches when evidence is insufficient
- periodic calibration against human experts

This is critical if you want model-based grading without fooling yourself.

### 14. Low scores may reflect bad evals, not bad agents
The article highlights cases where benchmark scores were artificially low because of:
- brittle graders
- impossible/ambiguous tasks
- hidden assumptions
- scaffold constraints
- thresholds that penalized correct instruction following

This is a strong reminder that eval quality itself needs continuous auditing.

## Practical design patterns to reuse
- Evaluate the full agent system, not just the model.
- Prefer environment-state verification for agent tasks.
- Combine deterministic, model-based, and human grading.
- Split capability and regression suites.
- Start with a small task set built from real failures.
- Build balanced datasets with positive and negative examples.
- Use clean, isolated environments for every trial.
- Prefer grading outcomes over exact trajectories.
- Calibrate LLM judges against humans.
- Suspect the eval before blaming the model when results look absurd.

## Relationship to the existing KB notes
This article extends the current harness knowledge base in a natural way:

- `claude-agent-sdk-agent-loop-2026-03-30.md`
  - explains the runtime loop and execution mechanics
- `anthropic-effective-harnesses-for-long-running-agents-2026-03-30.md`
  - explains continuity across context windows
- `anthropic-harness-design-long-running-apps-2026-03-30.md`
  - explains planner/generator/evaluator orchestration
- this article
  - explains how to measure whether those harnesses are actually improving, regressing, or becoming more reliable

A useful stack is now:
- runtime loop
- harness continuity
- multi-agent orchestration
- evaluation and measurement

## My take
The most reusable lesson here is that agent evals are not just “prompts with scores.” They are systems for measuring behavior over time, in environments, under non-determinism. If you do not explicitly design for outcomes, repeated trials, grader calibration, and environment isolation, your evals will tell you comforting but misleading stories.

## Tags
#agents #evals #agent-evals #grading #evaluation-harness #regression-testing #capability-evals #llm-judge #outcome-verification #anthropic
