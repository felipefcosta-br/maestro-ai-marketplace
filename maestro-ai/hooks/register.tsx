import { atom, read, update } from 'claude-code'
import type { Register } from 'claude-code'

// The band shows once the conversation has this many user turns.
const MIN_TURNS = 15

const isHidden = atom({ plugin: 'maestro-ai', key: 'isHidden' } as const, false)
const isSaving = atom({ plugin: 'maestro-ai', key: 'isSaving' } as const, false)
// Name of the saved context to resume once the conversation is cleared ('' = none).
const resumeName = atom({ plugin: 'maestro-ai', key: 'resumeName' } as const, '')

// `/maestro-ai:resume <name>` as the save-context command prints it on its last line.
const RESUME_LINE = /\/maestro-ai:resume\s+([^\s`'"]+)/

// Runs /maestro-ai:resume <name> once, so the cleared conversation continues from the
// saved context instead of waiting for the person. The atom is emptied first, so the
// session.start path and the after-clear path never both run it.
const resumeSaved = async ($: any) => {
  const name = await read($, resumeName)
  if (!name) return
  await update($, resumeName, () => '')
  try {
    await $.command.run({ command: 'maestro-ai:resume', args: name })
    $.ui.toast(`The previous chat is kept as "${name}". Reopen it with /resume ${name}`)
  } catch {
    $.ui.toast(`Could not resume automatically. Type: /maestro-ai:resume ${name}`)
  }
}

// `context-<name>.md`, as session-start.py accepts it.
const CONTEXT_FILE = /(?:^|[\\/])context-([A-Za-z0-9._-]{1,80})\.md$/
const FRESH_MS = 15 * 60 * 1000

// Name of the context that /maestro-ai:save-context just marked for resume, read from
// ~/.maestro-ai/pending-resume.json while it is fresh ('' when there is none). Only the
// name of the file is used, never other text of the marker; session-start.py still
// validates the file itself.
const pendingName = async ($: any): Promise<string> => {
  try {
    const home = (await $.env.get('HOME')) || (await $.env.get('USERPROFILE'))
    if (!home) return ''
    const marker = `${home}/.maestro-ai/pending-resume.json`
    const info = await $.fs.stat(marker)
    if (info.kind !== 'file' || info.isLink || info.size > 4096) return ''
    if ((await $.clock.now()) - info.mtimeMs > FRESH_MS) return ''
    const data = JSON.parse(await $.fs.read(marker))
    const match = typeof data?.path === 'string' ? data.path.match(CONTEXT_FILE) : null
    return match ? match[1] : ''
  } catch {
    return ''
  }
}

export const register: Register = (on, options) => {
  // Option "saveAndClear" (maestro-ai config): false turns the whole feature off, and
  // the hooks of the plugin keep working without it.
  if (options.saveAndClear === false) return

  // Set when a save-and-clear was started (button or tool); cleared when the turn ends.
  let pending = false

  on('session.start', async ($, e, next) => {
    await $.tool.register({
      name: 'clear_conversation',
      description:
        'Clears this conversation (runs /clear <name>) once the current reply ends, then resumes the saved context by itself. Call it only as the last step of /maestro-ai:save-context, after the context file and its /maestro-ai:resume <name> line are written, unless the user asked to keep the chat (--keep).',
    })

    const result = await next(e)
    // A new session after /clear: pick the saved context back up.
    $.clock.after(800, () => resumeSaved($))
    return result
  })

  on('tool.call', { tool: /^mcp__maestro-ai__clear_conversation$/ }, async $ => {
    pending = true
    await update($, isSaving, () => true)

    return { result: 'The conversation will be cleared when this reply ends. Do not call other tools.' }
  })

  // The person typed /clear after a save (for example after /maestro-ai:save-context --keep,
  // or where the model could not call clear_conversation): continue from the saved context
  // too, instead of waiting for them to type /maestro-ai:resume. The marker is read before
  // the clear runs, because the start-of-session hook consumes it.
  on('command.run', { command: 'clear' }, async ($, e, next) => {
    if (e.origin?.kind === 'plugin') return next(e)
    const name = await pendingName($)
    const result = await next(e)
    if (name) {
      await update($, resumeName, () => name)
      $.clock.after(1200, () => resumeSaved($))
    }
    return result
  })

  on('turn.complete', async ($, e, next) => {
    const result = await next(e)

    if (!pending || e.agentId !== undefined) {
      return result
    }

    pending = false
    await update($, isSaving, () => false)

    // Clear only when the save really finished. The save-context command ends with the
    // ready-to-paste `/maestro-ai:resume <name>` line, but the last message of the turn
    // may be a short closing note, so look at every assistant message of this turn.
    const found = await $.session.messages()
    const messages = 'deny' in found ? [] : found
    const lastUser = messages.map(m => m.role).lastIndexOf('user')
    const turnText = messages
      .slice(lastUser + 1)
      .filter(m => m.role === 'assistant')
      .map(m => m.text)
      .join('\n')
    // The save-context turn can precede the turn that calls the tool (button path
    // runs it as its own command), so fall back to the whole assistant tail.
    const tailText = messages
      .filter(m => m.role === 'assistant')
      .slice(-6)
      .map(m => m.text)
      .join('\n')
    const match = turnText.match(RESUME_LINE) ?? tailText.match(RESUME_LINE)

    if (!match) {
      $.ui.toast('Context not confirmed as saved, so the conversation was not cleared.')
      return result
    }

    // Remember which context to resume after the clear. The context name also labels the
    // previous conversation in the /resume picker (/clear <name>), so it can be found later.
    const name = match[1]
    await update($, resumeName, () => name)

    $.ui.toast('Context saved. Clearing the conversation...')
    // Run /clear from a timer: a hook the turn waits on cannot run a command.
    $.clock.after(400, async () => {
      try {
        await $.command.run({ command: 'clear', args: name })
        // If the clear did not raise a new session.start, resume from here.
        $.clock.after(1200, () => resumeSaved($))
      } catch {
        $.ui.toast('Could not run /clear. Type /clear yourself; the context is saved.')
      }
    })

    return result
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const turns = await $.session.turns()
    const hidden = await read($, isHidden)
    const saving = await read($, isSaving)

    if (e.props.hasSurvey || hidden || (turns < MIN_TURNS && !saving)) {
      return next(e)
    }

    const { Box, Button, Text } = $.ui.resolve(e)

    if (saving) {
      return (
        <Box>
          <Text dimColor>Saving the context, then clearing... </Text>
        </Box>
      )
    }

    return (
      <Box>
        <Text dimColor>Long conversation ({turns} turns). </Text>
        <Button
          key="save-clear"
          label="Save context and clear"
          onPress={async () => {
            pending = true
            await update($, isSaving, () => true)
            try {
              await $.command.run({ command: 'maestro-ai:save-context', args: '' })
            } catch {
              pending = false
              await update($, isSaving, () => false)
              $.ui.toast('Could not start /maestro-ai:save-context. Is the maestro-ai plugin up to date?')
            }
          }}
        />
        <Text dimColor> </Text>
        <Button key="hide" label="Not now" onPress={() => update($, isHidden, () => true)} />
      </Box>
    )
  })
}
