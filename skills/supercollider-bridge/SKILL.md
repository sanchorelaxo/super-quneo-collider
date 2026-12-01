---
name: supercollider-bridge
description: "Use when bridging scsynth/sclang to Python via OSC."
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [supercollider, scsynth, sclang, osc, pyliblo3, audio, synthdef]
    related_skills: [op1-web]
---

# SuperCollider bridge (drive scsynth/sclang from Python over OSC)

## When to Use

Any work driving SuperCollider from another runtime: booting scsynth, delivering
SynthDefs, running sclang one-shot, or the pyliblo3 control plane. This is the
delivery-and-control mechanics behind any project that talks to scsynth from
Python (the super-quneo-collider bridge is the current consumer).

Bridging SuperCollider (`scsynth` server + `sclang` interpreter) to another
runtime. The split that works: **sclang delivers SynthDefs, Python runs the
control plane.** Reverse those and you hit a hard wall (see pyliblo3 limits).

## Boot scsynth

```
scsynth -u 57110 -B 127.0.0.1
```

No backend flag — it auto-detects JACK/PortAudio/ALSA. Up when the log says
`SuperCollider 3 server ready`. Quit with the `quit` OSC message or ctrl-c.

## Run sclang one-shot (non-interactive)

- Invoke by POSITIONAL FILE and end the script with `0.exit`:
  `sclang /path/script.scd`. Terminal exit 0 on success.
- Do NOT pipe via stdin (`sclang < script.scd`) — fails with
  `SCLang Input: Operation not supported`.
- `-D` is daemon / "no input" mode and HANGS with a script. `-r` runs `Main.run`
  on startup. Neither is the quick path; the positional file is.
- `postln` goes to stdout but is BLOCK-BUFFERED when redirected or piped, so a
  script killed by `timeout` loses its output. Use `stdbuf -oL -eL sclang ...`
  to see output before exit when diagnosing where a script stops.

## Deliver a SynthDef (sclang sends the blob — not Python)

`Server.remote(...).send(def)` refuses headless: its internal `serverRunning`
check drops the send. Use `NetAddr` + `/d_recv` with the compiled bytes instead:

```
var addr = NetAddr("127.0.0.1", 57110);
var d = SynthDef("name", { arg out=0; /* graph */ });
addr.sendMsg("/d_recv", d.asBytes);   // SynthDef.asBytes -> Int8Array -> blob 'b'
0.exit;
```

- `SynthDef(...).asBytes` returns an `Int8Array`; sclang maps that to OSC blob
  `'b'`, which is what scsynth's `/d_recv` requires.
- Template: `templates/synthdef_deliver.scd`.

## pyliblo3 (Python OSC) — control plane + its hard limits

- Import as `import pyliblo3 as liblo` — a literal `import liblo` fails in a normal venv.
- Handles `/s_new`, `/n_set`, `/s_get`, and int/float/string args fine.
- Send via `Server.send(target, path, *args)`: it auto-infers OSC types AND sets the return address on the receiving socket. Module-level `liblo.send(...)` sets NO return address (scsynth replies vanish silently) and turns a manually-passed typespec string into a payload arg (types become `'sisf'`).
- `/s_get` replies arrive back as `/n_set` with args `[node_id, "param", value]`.
- CANNOT send OSC blobs: a Python `bytes` arg is serialised as OSC string `'s'`
  (truncated at the first NUL byte) and there is no `Blob` type exposed. So
  Python can NEVER `/d_recv` a SynthDef — sclang must deliver it. Do not attempt
  a Python-side `/d_recv`.
- Callback order is `(path, args, types, src)`: `args` is a LIST, `types` is the
  tag string (`'isf'`). This is the opposite of the comment inherited from
  `queneo-editor`'s `osc_service.py`, which declares `(path, types, args, src)`
  and mis-parses real messages on pyliblo3 0.17.0. When porting OSC handlers,
  use `(path, args, types, src)`.

## MIDI intake — key state by CHANNEL, never flat

A MIDI CC number and a note number are each unique only *within one channel*.
The same CC number means a different physical control on a different channel:
a QuNeo rotary's location CC on channel 14 collides numerically with a pad's
x-position CC on channel 15. Nest every incoming-event state as
`cc: {channel: {ccNumber: value}}` and `note: {channel: {noteNumber: bool}}`; a
flat `{ccNumber: value}` silently merges two distinct controls and one of them
never lights. Same rule downstream: any per-control model must carry its own
`channel` (resolve `control.channel ?? controllerChannel`) rather than assume
the board default.

Two event classes with different semantics — do not mix them:
- NOTE events (pads/buttons) update state ONLY. These are momentary: lit while
the note is on, dark on note-off. Do not fire an activity trigger on a note.
- CC events carry a latched value and DO trigger activity. Continuous controls
  (sliders/rotaries) hold their CC value until the next CC, so lit state = the
  current value; binary controls (pads) have no persistent CC so they are lit
  only by note-on.

Derive the watcher's subscribed channel set from the mapping file
(`channels(mapping)`) rather than hard-coding a channel constant — the mapping
is the single source of truth and one control class (rotaries) may live on a
different channel than the bulk of the board. QuNeo's authoritative binding
table (physical controls, channels, note/CC numbers, source files) is in
`references/queneo-midi.md`.

## Persist last-known control state across restarts

Continuous-control and latched-note state must be written to disk and reloaded
on boot, because the QuNeo has no readback and emits nothing on subscribe (see
`references/queneo-midi.md`). Without it, a bridge restart drops every value it
had learned and re-renders continuous controls at fraction 0: rotaries return
to their zero home and every slider goes dark, even though the physical board
still holds its positions.

- Save the whole nested dict `{channel: {number: value}}` (both `cc` and
  `note`) after every mutation, atomically: write a `.tmp` sibling then
  `os.replace()` over the real path so a torn write never leaves a corrupt
  file. Do it under the intake lock.
- Reload in the watcher constructor; a missing or corrupt file degrades to an
  empty board, never a crash.
- Default the path to `$XDG_STATE_HOME/<pkg>/state.json` and let config
  override it. A restore can only surface values the board has actually sent,
  so a fresh board still starts blank until the first touch.

## Raw scsynth node model + /status

Raw `scsynth` boots with ONLY root group 0 — there is no "default group 1" (sclang's `Server` creates that). Code that assumes group 1 exists gets `/fail ["/s_new", "Group 1 not found"]`. Spawn into the root group with addToHead: `/s_new "defname" <node_id> 0 0`.

`/status.reply` carries a leading discardable int then 8 fields: `<unused> <numUgens> <numSynths> <numGroups> <numDefs> <avgCPU> <peakCPU> <sampleRate> <actualSampleRate>`. A fresh idle server reports numUgens=0, so never assert numUgens>0 on a bare boot. Default param values are float32 — a declared 0.4 reads back as 0.4000000059604645; compare with tolerance, not equality. Full field table in `references/osc-messages.md`.

A SynthDef whose envelope uses `doneAction: 2` FREES ITS OWN NODE when the
envelope completes. `/n_set` on a freed node id fails silently (no `/fail`
reply), so a bridge that spawns once at boot and afterwards only sends
`/n_set` goes quiet after the first envelope. Diagnose "no sound" by probing
`/status`: `numSynths == 0` means the node is gone, not a software bug.

**Never spawn with node `-1` when the bridge may need to stop the sound.**
Auto-assigned ids are untracked: `/s_new def -1 0 0` on every CC stacks nodes
that the bridge cannot name, retune, or gate, which is the drone / "fuzzing"
failure. The bridge PICKS the id, keeps one live voice per active example, sends
later activity as a single `/n_set`, and drops the id when scsynth reports
`/n_end`. Trigger-on-activity spawn into the root group is therefore
`/s_new "def" <bridge_chosen_id> 0 0 <args...>`.

## Voice lifecycle: own it, fade it, cap it

- **Hear about deaths.** scsynth sends NO node notifications until the bridge
  sends `/notify 1` once after boot. Until then `/n_end` never arrives and a
  freed node id looks alive forever. Hook `/n_end` (node id = `args[0]`) to drop
  the id from the live set; `numSynths` in `/status` is the cross-check.
- **A stop must fade, never click off.** Give every def `gate=1` and drive the
  amplitude with `EnvGen.kr(Env.asr(0.01, 1, 3), gate, doneAction: 0)`; a
  selection, a release, or a mode change sends `gate=0`.
- **The ceiling envelope must be gate-INDEPENDENT.** An `EnvGen` with an open
  gate HOLDS at its release node and never frees the node, so a cap built on
  `gate` silently never fires. Drive it with a constant:
  `EnvGen.kr(Env.new([0, 1, 1, 0], [0.01, 9, 3], 'lin'), 1, doneAction: 0)`.
  `Env.linen(9, 3)` is NOT this: 13 s total, and it ignores `gate`.
- **`DetectSilence` owns the free** (`DetectSilence.ar(sig, 0.0001, 0.5,
  doneAction: 2)`); demote each example's own envelope to `doneAction: 0`. Then
  the free does not depend on the cap being on.
- **Make the cap switchable by def ARG, not by node surgery:** `fade=1` default
  with `sig * Select.kr(fade > 0, [1, fadeEnv])`. `/n_set` does not restart a
  running envelope, so re-arming a ceiling after the fact is impossible; because
  the arg only affects new voices, changing the mode must stop what is sounding.
- **Nothing sounds at boot.** Load defs and bind controls in `start()`, spawn
  nothing.
- This wrapper must live INSIDE each `.scd` fragment: defs ship as one `/d_recv`
  blob, so there is no Python-side hook that covers every example. Wrapper,
  measured timings, and the probe pitfalls:
  `references/voice-lifecycle.md`.

## Audible output — pipewire auto-routing

scsynth COMPUTING audio is not the same as audio reaching the speakers. On a
pipewire/Pulse system scsynth appears in the graph as a **"SuperCollider"**
client (`out_1..out_N` ports) and those ports are DANGLING by default — nothing
auto-connects them to a sink, so the synth runs in silence. `grep scsynth` in
`pw-link -l` finds nothing: the client is named "SuperCollider", not "scsynth".

Diagnose in this order before touching volume/Bluetooth/JACK:
1. Probe `/status` — `numSynths > 0` means a synth is alive; `0` means it freed
   itself (see the doneAction rule above).
2. `pw-link -l | grep -i SuperCollider` — if `out_1` has no `-> <sink>` edge,
   the problem is routing, not the synth.

Fix by pairing SuperCollider outputs to the default sink (`pactl
get-default-sink`), best-effort so a missing `pw-link` never kills the bridge.
Full recipe — pairing by channel index, excluding `:monitor_` ports, and
retrying over scsynth's asynchronous registration — in
`references/audio-routing.md`.

## Verify a synth works end to end

`/s_new "name" node_id 0 0` (a `/fail` reply means def-not-loaded or node-id
conflict), then `/s_get param` for the declared default, then `/n_set param
value`, then `/s_get param` to confirm the live change. Template:
`templates/control_roundtrip.py`.

**The aural pass is a human gate — you cannot hear.** Every signal above is
objective and yours to own: defs delivered (`numDefs` in `/status`), a node
alive (`numSynths > 0`), routing wired (`pw-link`), the bridge's status
endpoint (ids present, per-example `onset`, `voices` = the live node-id
list). "Does it actually sound right" is an ear-test you cannot perform. When
acceptance includes an aural check, verify every objective signal, then hand
the human a concrete board-level checklist (which preset, which control, what
should be heard) and leave the bridge + scsynth running for them — never claim
the sound is correct, only that all objective signals say it should be.

## Cataloguing defs for a select list (gesture, dedupe, licensing)

Growing a selectable example catalog means importing named SynthDefs from existing
collections, not writing new ones. Read a source from
`https://raw.githubusercontent.com/<owner>/<repo>/<branch>/<path>` (no clone) and
rank collections by: licence present, one-def-per-file, defs not already known.

Classify every def by its **gesture**, read never guessed:
- a `gate` argument => `continuous` (board opens with gate=1, closes with gate=0);
- a self-freeing envelope (`Env.perc`/`Env.sine` with `doneAction: 2`) and no
  `gate` => `oneshot`.

Drop defs that cannot sound alone (they need a `buf`: `PlayBuf`/`BufRd`/`Warp1`),
and treat GUI instrument *programs* as reshape-only. Strip SuperDirt glue
(`DirtPan`, `~dirt`, `OffsetOut`) for a bare scsynth. Dedupe by normalised def
name (lowercased, non-alphanumerics stripped). When defs are checked into the
package, importing is redistribution -- keep the upstream LICENSE/author per def.
Survey recipe, reshape table and licensing rules: `references/synthdef-sourcing.md`.

## Three.js client (renders the board's lit state)

The browser frontend that consumes this state — the super-quneo-collider client
in `client/`. Its board coordinate convention (north = `-z`; three.js angle 0 =
`+x` / 3 o'clock, so a 12-o'clock control needs a `-π/2` ring offset) and the
zero-build `window.__TESTS__` browser harness (run over HTTP on `:8686`, and
disable the CDP cache before navigating to pick up module edits) are in
`references/frontend-threejs.md`.
