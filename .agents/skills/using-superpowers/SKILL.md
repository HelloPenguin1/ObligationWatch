---
name: using-superpowers
description: Route main-agent turns through installed skills. Use at startup or after compaction; invoke requested and matching skills before acting.
---

<SUBAGENT-STOP>
A task-specific subagent follows its dispatch directly. Skip this bootstrap.
</SUBAGENT-STOP>

# Using Superpowers

## Skill Gate

For the main agent, every response or action starts with this gate:

1. Scan the available skill names and descriptions for explicit requests and trigger matches.
2. Invoke every requested or applicable skill before the response or action it governs, including a clarifying question, codebase exploration, file check, or information gathering.
3. Announce `Using [skill] to [purpose]`.
4. Follow the current skill exactly. When it has a checklist, track every checklist item as a todo.

A plausible trigger match counts as applicable: invoke the skill and inspect it before acting. If inspection shows it does not govern the task, return to the gate.

The gate is complete only when every requested or matched skill has been invoked, or the scan finds no match.

Before entering plan mode, invoke `brainstorming` unless the current work has already completed that skill.

## Routing Order

When multiple skills apply, invoke process skills first because they set the approach; invoke implementation skills next because they carry it out. `brainstorming` and `systematic-debugging` are common process skills, but the order applies to every combination.

- "Let's build X" → `superpowers:brainstorming`, then implementation skills.
- "Fix this bug" → `superpowers:systematic-debugging`, then domain skills.

## Common Gate Pressures

| Situation | Gate action |
|---|---|
| A simple question or one-line change | Run the same gate; task size does not decide applicability. |
| More context, files, or research seem necessary | Complete the gate before gathering them. |
| The skill is familiar | Invoke and read the current installed copy. |
| The workflow feels formal for the task | Let the trigger match decide. |
| One quick action feels harmless | Complete the gate before the first action. |
| Work is already moving | Pause, complete the gate, then resume under the selected skill. |

## Platform Adaptation

When your harness appears here, read its reference file before using platform-specific tools:

- Codex: `references/codex-tools.md`
- Pi: `references/pi-tools.md`
- Antigravity: `references/antigravity-tools.md`

## Instruction Precedence

User instructions (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, and direct requests) take precedence over skills; skills take precedence over default behavior. A human partner's explicit request to skip or alter a skill defines the current path.
