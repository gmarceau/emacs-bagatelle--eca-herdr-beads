# Install: ECA chats as herdr agents, and the eca-herdr skill

The parts below go further than the
[README's install block](../README.md#install): ECA chats become herdr
terminals, and coding agents launch subagents (Claude Code or ECA chats)
in visible herdr tabs, one per bead. Each step installs one part. None
of them needs a checkout of this repo, though step 2 needs one file of
it.

Prerequisites:

- [hc and Herdr](https://github.com/herdrdev/herdr-core), with a running
  core.
- [uv](https://docs.astral.sh/uv/), for the goatbetween.
- [beads](https://github.com/gastownhall/beads) (`bd`), with a beads
  database in the folder the subagents work in (`hcs launch --cwd`). The
  skill is built on beads: without them `hcs launch` still starts the
  child, but cannot read the bead or claim it.
- For ECA chats: Emacs with the package of the README's install block,
  and ECA.

1. **The goatbetween**, the program a chat's herdr tab runs, as a uv
   tool in `~/.local/bin`:

   ```sh
   uv tool install 'git+https://github.com/gmarceau/emacs-bagatelle--eca-herdr-beads#subdirectory=goatbetween'
   ```

   The hc core runs it from its own `PATH`, not yours: check with
   `hc exec which eca-herdr-goatbetween`, and restart the core from a
   shell that finds it if needed.

2. **The ECA module** `gm/eca-herdr`, so a chat's shell commands run as
   its herdr tab: copy or link `goatbetween/eca-module/gm_eca_herdr.clj` into
   `~/.config/eca/modules/` (see [eca-module.md](eca-module.md)).

3. **The skill** `eca-herdr`, with the GitHub CLI:

   ```sh
   gh skill install gmarceau/emacs-bagatelle--eca-herdr-beads eca-herdr --agent claude-code --scope user
   ```

   or, with [agent-profile](https://github.com/gmarceau/agent-profile),
   this line in a profile:

   ```text
   gmarceau/emacs-bagatelle--eca-herdr-beads@eca-herdr
   ```

4. **`hcs` on your `PATH`**: link the `hcs` script of the installed skill
   (`<skill dir>` is where step 3 put it, such as
   `~/.claude/skills/eca-herdr`). `gh skill install` copies it without
   its exec bit, so set that first:

   ```sh
   chmod +x <skill dir>/hcs
   ln -sf <skill dir>/hcs ~/.local/bin/hcs
   ```

   `hcs --skill` prints how agents are meant to use it;
   [subagent-eca.md](subagent-eca.md) says what its commands do.
