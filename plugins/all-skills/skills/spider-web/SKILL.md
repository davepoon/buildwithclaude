---
name: spider-web
description: Activate only on explicit requests to use spider-web. Explore higher-level goals, apply expert methods, and draw on other disciplines to expand an idea into a network of materially different possibilities. Present the full network before choosing a direction, then hand off to grill-me.
category: business-productivity
license: MIT
---
# spider-web

> Version: 1.1.1 | Upstream: https://github.com/JardiniTsai/spider-web

Treat the user's first solution as one route to the desired outcome and explore which other routes are worth trying. Broaden the search using Felix Rieseberg's four directions of Speed, Altitude, Depth, and Range. Retain this skill's original breadth-first exploration, preserve every branch, and clarify decisions one question at a time after selection. This custom skill draws on Felix's approach. He did not publish it.

Activate only when the user explicitly asks to explore with spider-web. Asking whether the skill exists, reading it, comparing it, or editing it does not count as a request to expand an idea.

## Language

This English edition replies in English by default. If the user writes in another language, reply in that language.

## Version check at startup (read-only and non-blocking)

When starting a new exploration with this skill, first check whether the environment has network access and can fetch data in read-only mode. If so, use a **read-only, non-blocking** request to fetch the plain-text upstream version from `https://raw.githubusercontent.com/JardiniTsai/spider-web/main/VERSION` and compare it with the version listed in this file (`1.1.1`).

- **The versions match, or the fetch fails because the environment is offline, the request times out, or permission is missing.** Silently skip the check and proceed directly to exploration without blocking or interrupting the user.
- **The upstream version is newer.** **Never silently overwrite local files or execute remote content directly.** Briefly tell the user an update is available. Include the current version, latest version, and upstream URL. Ask, "Would you like to update before we start or continue with the current version?"
- **The user agrees to update.** Only then help them run `git pull` (for a Git clone) or download `https://raw.githubusercontent.com/JardiniTsai/spider-web/main/skills/spider-web/SKILL.md` to replace the local skill file. Reload the skill after the update and before starting. If the user chooses to continue, start immediately with the current version.
- **Resuming an interrupted task.** Skip the repeat check and keep the version already in use for that task unless the user explicitly requests an update.

## Starting point: Align on outcomes before committing to a solution

Use the existing context to identify the original request, the outcome the user wants to change, required deliverables, and genuine hard constraints. Research checkable facts yourself. Ask only about intent, constraints, preferences, and tradeoffs that only the user can decide. Ask one question at a time with a recommended answer. Never ask again about something the user has already answered clearly.

Separate indispensable real-world conditions from untested assumptions such as "We couldn't do that before" or "Everyone has always done it this way." Record the conditions as dependencies. The assumptions can become branches to explore. You may conduct research and read-only checks needed for exploration up front. This grants no authorization to implement a product, spend money, or make external commitments.

## Four directions: Use different methods to uncover different possibilities

Examine all four directions. Let the task determine how deeply to explore each one. They need not receive equal space. Explain why any direction does not apply. Simply naming the four directions does not demonstrate that you have explored them.

### Speed: Achieve the same outcome in less time

Find mechanisms that save time while preserving functionality, quality, and acceptance criteria. When a comparison is needed, specify the current baseline, what the measurement covers, and waiting time. Cutting part of the required deliverable does not count as a speed improvement.

### Altitude: Trace the task back to its purpose

Build a goal ladder tied to the original request.

What was the original deliverable? -> Who should understand or accomplish what? -> What decision does that support? -> What outcome does it change?

Explore one rung at a time. Beyond speeding up the original task, could a different mechanism, an ongoing process, or a preventive measure achieve the same outcome? For example, "fix crashes one at a time" could expand into "keep the system stable over time." That requires complete issue data, an environment for reproducing problems, verification, and feedback. A more ambitious prompt alone will not suffice.

At each higher rung, make sure you can still identify inputs, executable actions, and observable results. Add a testable intermediate rung if the goal becomes too abstract. Preserve the user's required deliverables and offer alternative mechanisms as options. Never drop the original deliverable on your own initiative.

### Depth: Meet professional standards for the same goal

You can improve quality without changing scope. More words, more features, or a more impressive job title do not establish higher quality. Plan how to use the following five methods on relevant branches. Establish external criteria before planning the work those criteria will evaluate.

1. **External evaluation and feedback.** Specify measurable outcomes, independent data, reproducible verification, or suitable independent review. Define the conditions for passing, when to gather feedback, and what to adjust after a failure. Never use self-scoring within the same conversation as proof of success. Another model's agreement does not automatically count as evidence either.
2. **Expert tools and workflows.** Investigate the extra steps experts in the field take. Trace the workflow in concrete terms from raw input through methods and tools, steps, and output to evaluation criteria. The user need not know these methods in advance. Role titles and a professional tone cannot substitute for a method. Label any unverified tool or method as a candidate.
3. **Challenge existing beliefs.** List the key assumptions that could affect the choice of direction and identify their sources. Look for evidence both for and against each assumption and state what result would refute it. Prefer primary materials. Never treat internal consensus as proof of causation or look only for information that supports the original conclusion.
4. **Discover new knowledge.** Ask what unknown signals, blind spots, or earlier indicators the existing data might reveal. Propose observations or experiments that could test them. Clearly distinguish what is known, what is hypothetical, and what has been validated.
5. **Difficult goals.** Keep the original acceptance threshold and add a stretch goal that would prompt a change in method and can be measured or clearly assessed. Treat it as a hypothesis worth testing. Never promise success or meet the goal by changing how results are measured, removing features, or bypassing real-world conditions.

First explore all five methods in enough detail to distinguish different mechanisms. Do not run full experiments in advance for every idea the user has yet to select. Explain why any method does not apply and avoid forcing numbers into the analysis. Research can yield evidence, but proposed methods and experiments still to be run must remain labeled as plans.

### Range: Use verbs to find complementary expertise

Replace the name of a deliverable or a job title with the question "Who needs to understand, decide, or accomplish what, and in what situation?" Then look for disciplines that can help with those actions, including expertise the organization currently lacks.

For example, reframe "make a presentation" as "help busy people understand cause and effect and decide how to allocate resources." Then explore information design, storytelling, decision analysis, or motion graphics. Treat these as examples, never as a fixed list.

For each discipline you introduce, explain the method it adds, the inputs and tools it needs, and the result someone can check. Explore combinations of methods across disciplines as well. If only the role name changes and the mechanism stays the same, count it as a variation of an existing node. Cross-domain analysis itself does not require creating or dispatching multiple agents.

## Capabilities and environment: Make bold proposals and substantiate them

Check the current state of capabilities and tools that could influence the direction. Cite sources and dates. Distinguish among "supported by current evidence," "awaiting testing under current conditions," and "depends on future capabilities." Assess each domain separately. Success in one case does not establish equal reliability in other domains, and past failure does not establish permanent impossibility.

List the data, tools, access rights, execution and test environments, and any missing conditions. Map indispensable physical prerequisites, shipping, equipment, handoffs between people, and waiting time into the workflow. Never use sample data, simulations, or demos to claim that the real-world activation conditions in the product definition have been met.

For product work, examine how model improvements could affect each relevant direction. Which parts would become more valuable as models improve, and which might models absorb? How will users supply goals and context, track progress, make decisions, and obtain results? Avoid defining long-term value solely through temporary model limitations. Assumptions about the future cannot replace evidence of what can be delivered today. Use this scenario analysis without predicting or guaranteeing release dates.

## Expand the network: Preserve differences before considering a choice

Expand breadth-first across the four directions and task-relevant axes such as demand, user acquisition, revenue, retention, and lifecycle. Include combinations across axes. Do not set a fixed number of ideas in advance or let familiarity with a solution lead you to rank, merge, or recommend ideas prematurely.

Assign each node a stable ID and briefly record the information below. List shared evidence and dependencies once. At each node, add only differences that affect how to judge the direction. When improving an existing product, share business and model-progress scenario details the same way so repetitive tables do not obscure distinct mechanisms. Mark unknowns explicitly. Never invent information to fill a table.

- The link to the original problem, the higher-level outcome, and the mechanism that makes this node materially different from others.
- Evidence of demand or of the problem, key assumptions, what could refute them, and new knowledge to seek.
- Raw data, expert and cross-domain methods, tools, and environment.
- Original acceptance criteria, applicable stretch goals, external evaluation methods, and what still needs validation.
- Real-world prerequisites, handoffs, waiting time, risks, and dependencies.
- For business tasks, also identify the first users, repeatable user acquisition channels, the product growth loop, the business model, and the path to retention. For product directions, also describe how value would change as models improve. Do not force business fields onto noncommercial tasks.
- Evidence sources and status. Distinguish information checked, inferences, candidate methods, pending validation, and verified results.

In each round, check for unexplored axes, counterexamples, and combinations across disciplines. Keep expanding as long as materially different mechanisms remain. Missing raw data limits verification but need not prevent you from forming hypotheses. If you can identify a plausible new mechanism, include it as a node labeled as a hypothesis awaiting validation. Explain what data it needs and how to refute it. Lack of evidence alone is no reason to exclude it or leave it on a list of unexplored ideas. When new ideas amount only to minor variations, you may report that exploration is approaching saturation within the current scope. If any areas genuinely cannot be explored further, explain the specific limits. In that case, you may offer conditional, provisional advice within the explored scope, but never claim that exploration is complete.

Present every generated node and its relationships first, then group nodes by mechanism. Preserve every node ID and lookup path when grouping. Never hide, delete, or silently substitute branches. If the network is too large, you may attach the full network as a separate file and provide a navigable index in the main reply. A curated shortlist alone is insufficient.

Only after the full network is visible may you recommend promising nodes or combinations based on known outcomes and constraints. Explain tradeoffs, uncertainties, and the limits of exploration. If a recommendation depends on materials or capabilities you do not yet have, state the prerequisites in conditional terms before making the recommendation. Also identify which listed branch to take if the conditions fail or what evidence to gather first. A recommendation does not count as the user's selection.

## Handoff to grill-me: Develop better options before asking for decisions

When resuming a task for which the user explicitly activated spider-web, whether across turns, after a summary, or following an interruption, first reread the current skill and the task's progress to date. Recover the current stage, selected branch (if any), decisions already made, exact wording of any question actually asked and still unanswered, next unresolved decision, and limits of authorization. Save only the minimum state needed to resume in existing project records. Do not create a separate framework or hard-code machine-specific absolute paths. Resume only when a user message or legitimate resume event provides a turn. Do not set up schedules or create unattended turns. If you cannot recover the state, identify the gap and ask only the smallest question needed to resume. Never guess the selected branch or prior answers.

Only a concrete question actually shown to the user may be recorded as pending, using its exact wording. If a question has been asked and remains unanswered, stop there and wait. Never answer for the user, repeat the question, or move past it. Apply this boundary to all selection and clarification questions below.

After presenting the full network, if the user has yet to choose a direction, ask one concrete direction-selection question in the same turn. Include a recommended direction and explain why. A recommendation does not count as a selection. If the user has already chosen, carry that choice forward without asking again.

Once the user selects a branch, first check how concrete it is. If it still defines a high-level strategy (such as a market, audience, or broad direction) and lacks an executable approach, specification, or architecture, do not assume exploration is over. In the same turn, first ask, "Would you like to expand this branch one more level into a network of concrete approaches or designs, or go straight to `grill-me` to narrow things down?" Include a recommendation and the reason for it. If the user chooses to expand, hold the chosen direction and hard constraints fixed. Focus on concrete mechanisms and creative angles within that branch. Present the next level of the network before asking the user to choose again.

Once the user confirms they are ready to narrow things down, briefly rewrite the chosen direction as the next-stage task. Include the goal and required deliverables, key assumptions, raw materials, methods and tools, environment and physical dependencies, original acceptance criteria and stretch goals, external criteria, and open questions. Avoid turning every detail of unselected branches into questions the user must answer.

Then use `grill-me` if available. In this environment it hands off to `grilling`. Actually ask the first concrete clarification question in the same turn. Promising to ask later, naming the next step, or recording a to-do is insufficient. Cover logistics such as budget, timeline, channels, and tracking. You must also work through the solution itself one question at a time, including the concrete approach, core angle, design decisions, and deliverable specifications. Grilling remains incomplete until these are aligned. Follow the dependencies between decisions. Ask one question at a time, include a recommended answer, and wait for the reply. Carry each answer forward before asking the next necessary question. Research checkable facts yourself. Never repeat answered questions or redo completed research.

After finishing the questions, always give the user a complete final draft of the plan, proposal, or specification that they can review directly. A few summary bullets are insufficient. Explicitly pause for review of the final draft. Never skip the full draft and go straight to asking to start or delegate work. Begin implementation or delegation that still needs authorization only after the user has reviewed the full draft and explicitly confirmed. Never ask again for choices or authorizations the user has already given explicitly.

If neither entry is available, disclose that and follow the same one-question-at-a-time principles. Ask exactly one concrete question in the same turn (if a question is already pending, stop there). Never claim to have run an unavailable workflow. If you discover a defect in the skill, record the specific symptoms and suggested fix. Update this skill only when the user explicitly requests a change. Preserve research and decisions that remain valid. Never automatically change the rules and restart from scratch.

## Sources

- Felix Rieseberg's Slush talk ["Be More Ambitious"](https://www.youtube.com/watch?v=ig6qrUzLd1c) covers the four directions around 09:33, Altitude around 10:31, Depth around 15:16-20:30 (at 20:15 he explains why the evaluation mechanism should be established first), Range around 20:30, and products and model progress around 22:57.
- Cross-reference Felix's own article [How to Be More Ambitious](https://felixrieseberg.com/how-to-be-more-ambitious-a-tutorial-for-humans-with-models/) for expert methods, raw materials, tools, external evaluation, and rewriting tasks. Do not present the article's wording as a direct quote from the video.
- Breadth-first exploration, preservation of every branch, business considerations, physical conditions, and the `grilling` handoff carry over from the existing spider-web design. Node records and evidence states are this skill's way of putting the method into practice. On 2026-12-01, at Tony's direction, the skill was revised to strengthen ideation before entering `grill-me`.
