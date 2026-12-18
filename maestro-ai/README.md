# maestro-ai

[Português](README.pt-BR.md)

A team of subagents for software development. The main session orchestrates; agents do the work with fixed models and tools.

## Contents

- **agents/**: seven subagents (table below)
- **skills/orchestration/**: rules for when to delegate, briefing, escalation, review (loaded on demand)
- **commands/**: `/maestro-ai:research`, `/maestro-ai:plan`, `/maestro-ai:save-context`, `/maestro-ai:resume`, `/maestro-ai:mode` (everywhere); `/maestro-ai:implement-test-review`, `/maestro-ai:pre-commit-review` (code)
- **hooks/**: secrets and destructive-command protection, Fable confirmation, long-conversation warning
- **templates/**: `AGENTS.md`, `settings.json`, briefing and output formats

## Where it works

| Part | Claude Code | Cowork | Chat (Desktop / claude.ai) |
|---|---|---|---|
| Skills and commands | yes | yes | yes |
| Subagents | yes | yes | no |
| Hooks | yes | yes | no |

In chat, the skill's rules still guide the conversation (briefing, asking before big decisions, self-review), but nothing switches models or blocks commands. Plugins need a paid plan.

## Agents

| Agent | Model | Tools | Role |
|---|---|---|---|
| researcher | haiku | read, web | Find information, read docs |
| analyst | sonnet | read, bash | Investigate code and logs (read-only by instruction) |
| implementer | sonnet | read, edit, bash | Implement well-defined changes |
| tester | sonnet | read, edit, bash | Write and run tests |
| specialist | opus | read, edit, bash | Complex or delicate tasks |
| architect | opus (fable on request) | read, bash | Design and trade-offs; the user is always asked Fable vs Opus, with a recommendation |
| reviewer | sonnet | read, bash | Review complex or implemented code (read-only by instruction) |

Agents write reports in the language of the briefing, in `summary` or `didactic` mode.

## Install

```
claude plugin marketplace add felipefcosta-br/maestro-ai-marketplace
claude plugin install maestro-ai@maestro-ai-marketplace
```

From the marketplace (see the root README), or per project by copying `agents/`, `skills/` and `commands/` into `.claude/`.

## Permissions

`templates/settings.json` is a strict starting point (allow read-only commands, ask for edits, commits, network, deny secrets and destructive commands). For corporate use, put it in the repository's `.claude/settings.json`.

## Per-project AGENTS.md

Copy `templates/AGENTS.md` into each repository and fill in the "Project" section (test command, conventions, pitfalls).

## Language

If the user writes in English, everything is in English. If they write in another language and none is recorded, the main session asks once which language to use, then records it (`Language:` in `AGENTS.md` / the saved context file).

## When maestro-ai is used

The plugin option `maestro_mode` (asked when you enable the plugin, editable in `/config`) decides when the main session uses the agents:

- `complex` (default): only for complex tasks (changes across more than two files, research that needs sources, review of non-trivial code). Simple questions and small edits are done directly.
- `always`: for every development task.
- `ask`: in a new conversation, once the first task is clear and not trivial, a question with buttons (Use maestro-ai / Work directly). It is not asked again after `/clear`, compact or resume.
- `manual`: only when you ask (a `/maestro-ai:` command, or words like "use maestro-ai").

`/maestro-ai:mode` shows the current mode and changes it with buttons, or directly: `/maestro-ai:mode always`. It is stored as an override in `~/.maestro-ai/preferences.json`; `/maestro-ai:mode reset` removes it and the option applies again. The mode costs one short line per session (nothing extra after the start). The option needs Claude Code 2.1.271 or later.

## Long conversations

- `/maestro-ai:save-context <name>` writes a summary to `.maestro-ai/context-<name>.md` (Git ignores the folder on its own: the command writes a `.gitignore` with `*` inside it). Use one name per conversation or topic so contexts never mix; an existing file is only updated when it is the same topic.
- `/maestro-ai:resume <name>` continues from it in a clean session, treating it as notes to check (it verifies the listed files and the assumptions that block the next step), not as facts. Without a name it lists the saved contexts and asks which one (or uses the only one).
- Where it is saved: always the common folder, organized by subject, whatever the working folder is (a project's `.maestro-ai/` is only the fallback when access is refused, and is still read for older contexts): `~/Documents/maestro-ai/<subject>/context-<name>.md`, so a new session finds it by name. Several conversations of the same subject share one folder, and the working files the next step needs are copied to `<subject>/files/` when small and safe to copy (never overwriting); otherwise they are listed for you to keep. The file has `Project:` and `Path:` lines, and saving again with the same name updates it in place, so there is never a second copy.
- A hook offers to resume the latest saved context when you open a session in a folder that has one, or when the common folder has one from the last 7 days (`MAESTRO_AI_RECENT_DAYS`); no cost when there is none. If `resume` finds nothing in either folder, it looks for `context-*.md` by name in the current folder and `~/Downloads` and asks which to use. In plain chat without file access, attach the file.
- In Claude Desktop agent mode each session has its own temporary folder, so a context saved there is not visible to the next session. `save-context` detects this, hands you the file and tells you to keep it; in the new conversation attach it (or give its full path) and run `/maestro-ai:resume`.
- When the conversation gets long, the warning asks with buttons (Save context and clear / Not now). If you accept, it saves the context, writes the marker `~/.maestro-ai/pending-resume.json` and clears the conversation by itself in Claude Code (the built-in `Save context and clear` band and `clear_conversation` tool); where that is not available you type `/clear`. The option `saveAndClear` in the plugin's configuration turns the band and the tool off. After the clear, the start-of-session hook resumes the saved context without asking (in Claude Code, nothing to type, even after a `/clear` you typed yourself; elsewhere any first message is enough). The marker is found from any working folder, used once and ignored after 15 minutes (`MAESTRO_AI_FRESH_MIN`). By hand: `/maestro-ai:save-context <name>` also saves, clears and continues by itself in Claude Code; add `--keep` to only save (a checkpoint) and stay in this conversation. In chat, where there is no `/clear`, open a new conversation.
- A hook warns when the conversation gets long: it counts your prompts and, when it can read the transcript, also its size. The first warning comes at `MAESTRO_AI_LIMIT_MSGS` prompts (default 40) or `MAESTRO_AI_LIMIT_KB` of transcript (default 1500), whichever comes first. After that it reminds you every `MAESTRO_AI_REMIND_MSGS` prompts (default 30) or each time the transcript grows by another `MAESTRO_AI_LIMIT_KB`, so saying "Not now" does not silence it for good.

## Validate

```
claude plugin validate .
python3 -m unittest discover -s tests -v
```
