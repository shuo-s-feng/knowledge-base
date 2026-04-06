# Harness design for long-running application development

Source: https://www.anthropic.com/engineering/harness-design-long-running-apps
Fetched: 2026-03-30
Publisher: Anthropic Engineering
Author: Prithvi Rajasekaran

## Why this matters
This article is a strong reference for designing long-running coding/app-building agents. It extends Anthropic's earlier harness work and describes a practical multi-agent architecture for multi-hour autonomous application development.

## Core ideas

### 1. Naive long-running agents degrade over time
Two main failure modes are highlighted:
- Context degradation: long tasks become incoherent as context grows.
- Weak self-evaluation: the same model that generated work tends to overrate it.

### 2. Separate generation from evaluation
A key pattern is to split responsibilities across agents:
- Generator: builds the artifact.
- Evaluator: independently checks quality, correctness, and usability.

Anthropic found this especially useful when quality is partly subjective, such as frontend design.

### 3. Make subjective quality gradable
For frontend design, they turned taste into explicit evaluation criteria:
- Design quality
- Originality
- Craft
- Functionality

This gave the evaluator concrete rubrics and let the generator iterate against real critiques instead of vague aesthetic goals.

### 4. Full-stack harness evolved into a 3-agent architecture
For autonomous app building, the harness used:
- Planner: expands a short prompt into a detailed product spec.
- Generator: implements features incrementally.
- Evaluator: runs QA with tools like Playwright and scores against thresholds.

A notable detail is the use of a sprint contract before implementation, so the generator and evaluator agree on what “done” means for each chunk of work.

### 5. File-based handoffs work well
Agents communicated through files rather than a shared continuous chat. This keeps handoffs structured and reduces hidden context coupling.

### 6. Harness complexity should be revisited as models improve
A major takeaway is that harness components are not sacred. They encode assumptions about model weaknesses, and those assumptions can go stale as stronger models arrive.

Anthropic removed or simplified parts of the harness over time:
- Context resets were essential with earlier models exhibiting “context anxiety”.
- With Opus 4.5/4.6 improvements, some resets and sprint decomposition became less necessary.
- The evaluator remained valuable for tasks near the edge of model capability.

## Practical design patterns to reuse
- Use a planner when the user prompt is too underspecified.
- Use an independent evaluator for QA, especially when the generator tends to approve incomplete work.
- Create explicit acceptance criteria before coding.
- Prefer structured artifact handoffs between runs or agents.
- Re-test whether older scaffolding is still necessary when models improve.
- Treat evaluator value as task-dependent, not universally mandatory.

## Notable examples from the article
- A frontend design harness with generator/evaluator loops for 5–15 iterations.
- A retro game maker built by a full harness vs a solo agent, where the harness version was much more complete and usable.
- A browser DAW built with a simplified later harness, still needing QA rounds to catch missing interactive depth and stubbed features.

## Good quotes / concepts to remember
- “context anxiety”
- generator/evaluator split inspired by GAN-style structure
- sprint contract before implementation
- harness components should be simplified when model capability improves

## My take
This is one of the clearest public writeups on when orchestration helps and when it becomes unnecessary overhead. The strongest reusable insight is not just “use more agents”, but “separate roles where judgment is weak, and remove scaffolding once the model no longer needs it.”

## Tags
#agents #harness #multi-agent #qa #planning #playwright #context-engineering #autonomous-coding #anthropic
