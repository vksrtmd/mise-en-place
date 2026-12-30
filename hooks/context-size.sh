#!/usr/bin/env bash
# UserPromptSubmit, PostToolUse: tell the main agent its context size, which it can't see, from 150k tokens and once
# per 50k step, so it can follow the Context rule of rules/global.md. PostToolUse covers a long run with no prompts.
# The last step told is kept in $TMPDIR/context-size-<transcript checksum>; compaction resets it.

input=$(cat)
IFS=$'\t' read -r event transcript < <(jq -r 'select(.agent_id == null) | [.hook_event_name, .transcript_path // ""] | @tsv' <<<"$input")
[ -r "$transcript" ] || exit 0

# The context the last reply carried (input + cache reads + cache writes; an API error's entry has 0), or 0 when a
# compaction came after it: the next reply brings the new size.
# shortcut: reads the last 2 MB of the log, so a bigger single result right after a reply delays the notice one call.
ctx=$(tail -c 2000000 "$transcript" | jq -nRr '[inputs | fromjson? | objects
  | if .subtype == "compact_boundary" then 0
    elif .type == "assistant" then .message.usage | objects
      | (.input_tokens // 0) + (.cache_read_input_tokens // 0) + (.cache_creation_input_tokens // 0) | select(. > 0)
    else empty end] | last // empty')
[ -n "$ctx" ] || exit 0

state="${TMPDIR:-/tmp}/context-size-$(printf '%s' "$transcript" | cksum | cut -d' ' -f1)"
step=$((ctx >= 150000 ? ctx / 50000 : 0))
told=$(cat "$state" 2>/dev/null)
[ "$step" = "${told:-0}" ] && exit 0
echo "$step" > "$state"
[ "$step" -gt "${told:-0}" ] || exit 0

when="at the next boundary (a PR opened or merged, a ticket done, a batch integrated)"
[ "$ctx" -ge 250000 ] && when="now, in your next message"
jq -n --arg event "$event" --arg text "Your context holds $((ctx / 1000))k tokens. Suggest \`/compact\` to the user $when." \
  '{hookSpecificOutput: {hookEventName: $event, additionalContext: $text}}'
exit 0
