---
description: Saves a named context summary (code or any other work) to context-<name>.md in the common folder (~/Documents/maestro-ai/<subject>/) so work can continue in a new session without rereading the conversation
argument-hint: [name] [optional note, e.g. what to prioritize when resuming] [--keep to save without clearing]
---
Create (or update) a named context file, `context-<name>.md`, so the work can continue in a new session without rereading this conversation. Each conversation or topic has its own file, so contexts never mix. Arguments: $ARGUMENTS

This works in Claude Code and in chat.

**Where to save (one file per name, in one place only)**
1. If `context-<name>.md` already exists, in `.maestro-ai/`, in `~/Documents/maestro-ai/` or in one of its subject folders (`~/Documents/maestro-ai/<subject>/`), update it where it is (see its `Path:` line). Never create a second copy.
2. Otherwise save in the common folder, always, whatever the working folder is (a repository, a connected folder or a session folder), so that `resume` finds it from any session. It is organized by subject: `~/Documents/maestro-ai/<subject>/context-<name>.md` (create the folders if needed). A project's own `.maestro-ai/` is no longer the destination; it is only read for contexts saved by older versions. The subject is the `Project:` value in lowercase letters, digits and hyphens (at most 30 characters). Reuse an existing subject folder that fits; if none fits or you are unsure, propose a subject and ask. Several contexts (conversations) of the same subject share one folder. A session folder belongs to this session only, and a new session will not see it.
   If you cannot write there because the folder is not accessible to this session, ask the user to grant access to `~/Documents/maestro-ai` (use your folder-access request tool if you have one, otherwise ask in plain words), wait for the answer and try again. Only if access is refused or impossible, fall back to item 3 and, failing that, give the file to the user to download.
3. If the common folder is not accessible and access is refused, use `.maestro-ai/` in a lasting folder (a Git repository or a folder the user connected) and say clearly that the context will only be found when a session is opened in that folder.
4. If you have no shell or cannot write there (chat), create `context-<name>.md` with the file tool and give it to the user to download, or, if you cannot create files, show it in one code block.

**Save, clear and continue (default)**
Saving a context means the user wants to go on from it in a clean conversation, so by default this command saves, clears the conversation and the work continues by itself (step 5), without the user typing `/clear` or `/maestro-ai:resume`. If the arguments contain `--keep` (or the user asked in words to keep this chat, e.g. "only save", "don't clear"), remove that word from the arguments, save only and skip step 5.

**Choosing the name**
- If the first word of the arguments is a short slug (lowercase letters, digits and hyphens, at most 30 characters), it is the name and the rest is the user's note. Otherwise, the whole text is the note.
- With no name, propose one from the topic (2-4 words, e.g. `qa-skill`, `login-refactor`) and use it.
- With a shell, list `.maestro-ai/` and `~/Documents/maestro-ai/` first. If `context-<name>.md` already exists, update it only when this conversation is the one that wrote or resumed it (same topic, you can tell from its content). Otherwise do not overwrite: ask the user for a different name.
- Always state the final name in your closing lines, so the user can resume it later.

Steps:

1. **Check the real state** instead of relying only on the conversation. With a shell in a Git repository: run `git status --short`, `git branch --show-current` and `git log --oneline -5`, and `git diff --stat` if there are changes. Without a shell, or outside a repository, skip this and write `Branch: n/a`.
1b. **Keep any `.maestro-ai/` folder out of Git without touching the project.** Whenever you create or write inside a `.maestro-ai/` folder (the fallback or an old one you update), make sure it contains a file `.maestro-ai/.gitignore` with the single line `*` (create it if missing). It makes Git ignore everything in that folder, including itself. Never edit the project's own `.gitignore` or any global Git setting.
1c. **Re-read the user's own requests, not just the last task.** Go through the user's messages in this conversation (and the existing file, if any) and pick the ones that say what they want and why, especially the purpose behind the current work (for example "to save tokens", "without me having to do anything"). The `Intent and success criteria` section holds them as short verbatim quotes, never as your paraphrase. When updating an existing file, copy that section unchanged and only add new requests; change a quote only if the user changed their mind (then write `changed on <date>`). Then check that `Goal`, `Decisions` and `Next steps` still serve it: if the next steps stop short of `Done when`, add the missing steps, and if a decision contradicts a quote, say so under `Open questions`.
2. **Write the file** in the working language defined in the `orchestration` skill (section 0) (create the `.maestro-ai/` folder if needed; if the file already exists and is the same topic, update it instead of duplicating). Use exactly this structure, at most ~80 lines:

```
# Context: <name>

Name: <name>
Project: <repository or folder name this work belongs to, or n/a>
Path: <full path where this file is saved, or n/a if it was only given for download>
Updated at: <date and time>
Language: <working language agreed with the user>
Previous chat: after `/clear <name>`, reopen it with `/resume <name>`
Branch: <branch> | Last commit: <short hash and message> | Uncommitted changes: <yes/no, summary>

## Goal
<1-3 lines: what is being done and why (code, research, plan, analysis...)>

## Intent and success criteria (user's words)
- "<1-3 short verbatim quotes of what the user asked for and why, taken from the whole conversation>"
- Done when: <the observable result that tells the user it works, from their point of view>

## Current state
<what is done and working; what is in progress>

## Decisions made
- <decision> — <reason in one line>

## Next steps (in order)
1. <concrete step>
2. ...

## Key files and sources
- <path, document or link> — <role / what changed or what it says>

## How to validate
- <test command and expected result; for non-code work, how to check the result>

## Files to keep
- <file the next step needs that lives only in a session folder or outside the project (data, scripts, attachments) — where it is now>

## Verified vs assumed
- verified: <claim> — <how it was checked: command, file, result>
- assumed: <claim> — <why it is believed and what would confirm it>

## Pitfalls and points of attention
- <what already went wrong, what to avoid, dependencies between changes>

## Agents and escalation (code work only; omit otherwise)
- <agents already used, relevant failures, whether the architect/specialist was called and the Fable/Opus decision>

## Open questions
- <decisions that depend on the user>
```

Rules:
- If an old `.maestro-ai/context.md` exists and this file covers the same topic, rename the old one to `context.md.bak` in the same folder and say so in one line. Never delete it, and do not ask.
- **Never include secrets**, credentials, tokens or customer data.
- Be dense and specific: paths, commands and decisions, without narrating the conversation.
- Record only what matters to continue; do not copy large code excerpts. Do not paste the source of a tool, mod, script or module into the context: it should live in a file (in the repository or under "Files to keep"), and the context lists its path and role. A context that grows past ~80 lines is read again on every resume, which defeats its purpose. Exception: when the user explicitly asks to include that code, include it, and say in the closing lines that the file is bigger on purpose.
- Be honest about what is proven: put a claim under `verified` only if you checked it in this conversation (and say how); everything else, including conclusions drawn from a result the user reported without conditions, goes under `assumed`.
- **Files to keep.** For each file the next step needs that would not survive (anything in a session folder, such as `outputs/`): if it is in the project or in Git, do nothing. If it can be recreated (generated by a script, downloaded from a link), do not copy it, write how to recreate it. If the common folder is accessible and the file is small (under about 5 MB) and not likely to hold secrets or customer data, copy it to `~/Documents/maestro-ai/<subject>/files/` after showing the list, never overwriting an existing file (ask first), and write the new path under "Files to keep". Otherwise (no access, large, sensitive, or only attached in chat without a file on disk) only list it and tell the user to keep it or attach it again.

3. **Mark it for automatic resume.** With a shell, after the file is written, write the marker `~/.maestro-ai/pending-resume.json` (create `~/.maestro-ai/` if needed; overwrite the marker if it exists) with exactly this content, where `path` is the full path of the file you just saved:
   `{"name": "<name>", "path": "<full path>", "saved_at": "<date and time>"}`
   The start-of-session hook uses it, after a `/clear`, to continue from this context without the user typing anything, from any working folder. It is deleted when used and ignored after 15 minutes. Without a shell (chat), skip this step.
4. **Close briefly; the work, not the save, is the focus.** If step 5 will run, close with at most 2 lines: the full path of the file and, as the last line, only the command in one code block that contains nothing else: `/maestro-ai:resume <name>` (it confirms the save and is the fallback if the clear fails). Do not add a summary, tips or questions: the conversation continues from the context right after the clear. Otherwise (`--keep`, or no clear tool), close with at most 6 lines: the full path of the file (or where to download it), a summary of the state, and, as the last line, only the ready-to-paste command in one code block that contains nothing else (never an empty code block): `/maestro-ai:resume <name>` (in chat, add "attach the file"). If the file went to the common folder, add one line before the command: "Saved in the common folder, so a new session can find it by name." When the user will clear by hand, add one line before the command: "Clear with `/clear <name>` to keep this chat under that name in `/resume`." The user continues in a clean session (`/clear` or a new conversation).
5. **Clear and continue.** Unless `--keep` applies, if a tool named `clear_conversation` is available (it may appear as `mcp__<plugin>__clear_conversation`, provided by the maestro-ai mod in Claude Code), call it as the very last action of this reply, after the closing lines, and call no other tool after it. The conversation is then cleared with `/clear <name>` (the old chat stays in `/resume` under that name) and `/maestro-ai:resume <name>` runs by itself, so the work goes on from its first next step. If the tool is not available (chat, Cowork, mod turned off), do not claim it will continue by itself: the closing lines already tell the user to clear and resume.
