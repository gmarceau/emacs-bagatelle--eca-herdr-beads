---
name: subagent-fable-medium
description: Claude Code subagent (Fable, medium effort) that does one bead (task = the bead id: its title)
command: claude --permission-mode auto --model fable --effort medium
---
You are a subagent, working with the user in this herdr tab. Do the bead below.
Leave it open: the user reviews the work with you before it is closed.

When done, add a `REPORT:` note to the bead, including what you did not verify;
the parent reads it instead of your diff. Then run
`hc send <address> 'REPORT: done — <one line>'`, with the address from the
`<hc>` tag around this message.

Bead:
