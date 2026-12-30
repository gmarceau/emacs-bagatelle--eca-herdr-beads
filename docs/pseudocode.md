# Pseudocode from an ECA chat

`M-x gm/bagatelle-eca-pseudocode-replace-region` asks an ECA chat to
replace the selected lines with pseudocode. The README has
[a summary](../README.md#pseudocode-from-an-eca-chat) of this page.

## Which chat

- The command asks which ECA chat should do the work. The candidates are
  the open chats, shown as workspace and title
  (`dotfiles: Fix the tests`), so you can type either. The choice is the
  default the next time.
- With `C-u`, it does not ask: it starts a new chat in the ECA session
  whose workspace holds the buffer's folder. If no session does, it names
  the folder and says to start one there with `M-x eca`. It never starts
  a session itself.
- It refuses a busy chat, and a second run on the same buffer. It also
  refuses a chat with a half-typed message in its prompt, since sending
  would wipe that message.

## What the chat is sent

The chat gets a request in plain words, with no slash command:

- a file with the selected lines;
- the buffer's file and line range;
- what pseudocode to write (`gm/bagatelle-eca-pseudocode-instructions`);
- an output file to write it to.

Both files are `.pseudocode-*` files at the root of the chat's
workspace. They are deleted as soon as the turn ends.

## While the chat works, and after

- The buffer is read-only while the chat works. Emacs is not blocked.
- When that chat's turn ends (other chats' turns do not count), the
  selected lines (whole lines) are replaced with the pseudocode, as one
  undo step. Undo brings the code back.
- If the chat writes nothing, is closed, or takes longer than
  `gm/bagatelle-eca-pseudocode-timeout` (1200 seconds), the lines stay
  and a message says why.
- If pseudocode came back but could not be used (the buffer was killed,
  the chat was closed, or the timeout came first), the output file is
  kept and the message names it.
- If ECA ends a turn without telling (for example, a stop the server
  never confirms), the buffer stays read-only until the timeout.
