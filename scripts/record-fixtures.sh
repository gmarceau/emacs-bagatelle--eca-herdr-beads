#!/usr/bin/env bash
# Record herdr-core `terminal.list' answers into test/fixtures/.
#
# Starts a throwaway hc core (its own HOME and socket), a second core
# reached as the machine "box", and these terminals:
#   author   fake claude, live           coder   fake codex, live
#   pi-one   fake pi, live               shell   plain zsh, live
#   done     fake claude that exited     box/far fake claude on "box"
#   chat     fake goatbetween: reports its status as app "eca" and is
#            labelled eca.chat=c1 (its chat's id), the way an ECA
#            chat's goatbetween tab does
# The fakes are shell scripts named after the harness: herdr.el takes a
# terminal for an agent when its program's file name is a known harness.
# Then it saves the `result' of terminal.list as
#   test/fixtures/terminal-list.json      (default: live terminals)
#   test/fixtures/terminal-list-all.json  (all: true, finished too)
# and the output of `hc --version' as test/fixtures/hc-version, which
# the live tests compare with the hc they run;
# with the temporary directory written as /fixture and the host name
# as "host", so a new recording only differs where hc changed.
set -euo pipefail

root=$(cd "$(dirname "$0")/.." && pwd)
out="$root/test/fixtures"
hc=${HC:-hc}

dir=$(cd "$(mktemp -d)" && pwd -P)
# A Unix socket path must stay under 104 bytes on macOS: keep them in /tmp.
sock=$(mktemp -u /tmp/hcfx.XXXXXX)
local_sock="$sock.sock"
remote_sock="$sock-box.sock"

cleanup() {
  HOME="$dir/box" HC_SOCKET="$remote_sock" "$hc" server stop >/dev/null 2>&1 || true
  HOME="$dir/home" HC_SOCKET="$local_sock" "$hc" server stop >/dev/null 2>&1 || true
  rm -rf "$dir" "$local_sock" "$remote_sock"
}
trap cleanup EXIT

mkdir -p "$dir/home" "$dir/box" "$dir/bin" "$dir/bin-exit" "$dir/home/proj"
for harness in claude codex pi; do
  printf '#!/bin/sh\necho "%s ready"\nexec cat\n' "$harness" > "$dir/bin/$harness"
done
printf '#!/bin/sh\necho "claude done"\n' > "$dir/bin-exit/claude"
# OSC 7501 status report; msg is base64 ("Fix the tests").
printf '#!/bin/sh\nprintf "\\033]7501;state=idle:app=eca:msg=Rml4IHRoZSB0ZXN0cw==\\007"\necho "goat ready"\nexec cat\n' \
  > "$dir/bin/goat"
cat > "$dir/bin/via" <<VIA
#!/bin/sh
# Reach the core "box" the way ssh would: run the line given last.
export HOME="$dir/box" HC_SOCKET="$remote_sock" PATH="$dir/bin:\$PATH"
exec sh -c "\$1"
VIA
chmod +x "$dir"/bin/* "$dir"/bin-exit/*

export HOME="$dir/home" HC_SOCKET="$local_sock"
cd "$dir/home/proj"
"$hc" server start >/dev/null
"$hc" machine add --via "$dir/bin/via" --name box --json >/dev/null
"$hc" run --bg --name author --label ws=proj "$dir/bin/claude" >/dev/null
"$hc" run --bg --name coder --label ws=proj "$dir/bin/codex" >/dev/null
"$hc" run --bg --name pi-one "$dir/bin/pi" >/dev/null
"$hc" run --bg --name shell /bin/zsh -f >/dev/null
"$hc" run --bg --name done "$dir/bin-exit/claude" >/dev/null
"$hc" run --on box --bg --name far claude >/dev/null
"$hc" run --bg --name chat --label eca.chat=c1 "$dir/bin/goat" >/dev/null

# Wait for each fake to reach `cat', and the exited claude to be finished.
for name in author coder pi-one box/far chat; do
  "$hc" wait "$name" --output ready --timeout 10 >/dev/null
done
for _ in $(seq 50); do
  "$hc" ls --all --json | grep -q '"state":"finished"' && break
  sleep 0.2
done
for _ in $(seq 50); do
  "$hc" ls --json | grep -q '"agent":"eca"' && break
  sleep 0.2
done

record() { # PARAMS FILE
  printf '{"id":"record","method":"terminal.list","params":%s}\n' "$1" \
    | "$hc" connect \
    | python3 -c '
import json, sys
directory, host, path = sys.argv[1:]
text = json.dumps(json.load(sys.stdin)["result"], indent=2, sort_keys=True)
directory = directory.removeprefix("/private")
for name in ("/private" + directory, directory):
    text = text.replace(name, "/fixture")
text = text.replace(json.dumps(host), "\"host\"")
open(path, "w").write(text + "\n")
' "$dir" "$(hostname -s | tr A-Z a-z)" "$2"
  echo "recorded $2"
}
mkdir -p "$out"
record '{}' "$out/terminal-list.json"
record '{"all":true}' "$out/terminal-list-all.json"
"$hc" --version > "$out/hc-version"
echo "recorded $out/hc-version"
