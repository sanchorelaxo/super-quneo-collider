---
name: "super-quneo-collider"
description: "Develop super-quneo-collider: QuNeo bridge, three.js board."
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: ["queneo", "supercollider", "midi", "threejs", "osc"]
    related_skills: ["queneo", "supercollider-bridge"]
---

# super-quneo-collider

A MIDI bridge that watches the physical QuNeo (CC + note events), drives SuperCollider
synth defs through a catalog (at the time of writing, grown from 9 to 100+ entries via the
§9.8/§9.9 external-def imports), and mirrors the board in a three.js browser client that
lights every control from live MIDI state.

## When to Use

- Editing the bridge, its MIDI catalog, or the three.js board client.
- Fixing board lights that diverge from the physical QuNeo, or bringing new controls online.
- Changing the run/test workflow, or debugging MIDI state / scsynth audio.

## Layout

- Repo: `~/Documents/git/super-quneo-collider`, venv at `.venv/bin/python`.
- Backend `src/super_quneo_collider/`: `server.py` (HTTP bridge + process entry `serve()`),
  `midi.py` (ALSA watcher, READ side only), `board.py` (the WRITE side: the one module that
  sends to the board), `map.py` + `mapping.json` (catalog + MIDI inventory),
  `sc.py` (scsynth OSC client), `audio.py`.
- Client `client/`: no build step, plain ES modules. `src/board.js` (derives lit values),
  `src/pane.js` (applies state to the model), `src/render.js` (three.js meshes),
  `src/admin.js` (bottom-right "Restart Server" / "Reset Board" buttons), `src/api.js`;
  `tests/` (harness.js + browser suite), `LAYOUT.json`, `index.html`.
- Keep the read/write split: `midi.py` never writes to the board, `board.py` is the only
  module that does. A board reset has to clear BOTH sides, mirrored state via
  `MidiWatcher.clear()` and the hardware via `board.py`.

## Run — exactly one bridge

```bash
cd ~/Documents/git/super-quneo-collider
.venv/bin/python -m super_quneo_collider.server
```

- Bridge HTTP on `127.0.0.1:8686`; scsynth on `57110`. The scsynth child is part of the ONE
  bridge, not a second instance.
- Health: `curl -s http://127.0.0.1:8686/api/collider` → `{"present": true, ...}`.

### Restart the bridge after any catalog / def change (it snapshots at startup)

`serve()` reads `catalog.json` ONCE at startup and `ColliderApp.start()` compiles and sends
`_DEF_SCRIPTS` once. There is no file watcher and no restart route. So a bridge that was
already running when `--write` / `--prune` rewrote `catalog.json`, `sc.py` or the `.scd`
fragments keeps serving its boot-time snapshot: the page's def select lacks every new entry
and scsynth holds the old defs. A browser reload cannot fix it — the JSON API is no-store,
the process itself is the stale part. This is the answer to "why doesn't the server show my
imports", and it is never a catalog bug; check it before reading code:
`ss -ltnp | grep 8686` for the listener PID, then `ps -o lstart= -p <pid>` and compare that
start time against the file mtimes.

Restart in place:

1. Resolve and `kill <pid>` the exact listener PID (`pgrep -af super_quneo_collider.server`;
   never `pkill -f`, it matches your own shell).
2. Confirm the port freed: `ss -ltnp | grep 8686`.
3. Relaunch from the repo root, in the background:
   `.venv/bin/python -m super_quneo_collider.server`.
4. Verify, do not assume: `/api/collider` example count == `len(catalog["examples"])`; the log
   ends `super-quneo-collider: N defs sent` with N == that count; a real `scsynth` is alive
   (`pgrep -af scsynth`) — a superseded bridge can leave a `<defunct>` scsynth behind, so a
   process that answers HTTP may have no audio engine at all.
5. Prove one NEW def end to end: `curl -sX POST -d '{"id":"<imported-def>"}'
   /api/collider/example`, re-read `/api/collider`, check `def` and the `helper` slider
   bindings.

## Source of truth

- `mapping.json` = the 30-control MIDI inventory (16 pads + 4 hSlider + 4 vSlider +
  1 lSlider + 3 buttons + 2 rotaries).
- `client/LAYOUT.json` = the 38-control merge: mapping bindings plus the 8 physically
  present but unmapped buttons (visual board only).
- Key MIDI state by CHANNEL before CC number: ch14 rotaries (`locCC` 1, 9) collide with
  ch15 pad `xCC` numbers.

## Board rendering model (target, per user spec)

- **Drum pads:** 16 pads × 4 corners = 64 touch points. A press lights all four corners,
  but each corner carries its own value: a pressure calc splits the finger across the pad
  by x/y, so the corner nearest the finger is brightest. After release the pane LATCHES
  the last lit corners (the hardware keeps the pad's four corners aglow after touch; only
  a never-pressed pad is dark).
- **Colour — sliders (h/v):** a fixed 8-light ladder with per-position colour (slots 1-3
  green, 4-5 yellow, 6-8 red), filled from the low end; the value picks how many light,
  never the hue.
- **Colour — long slider (crossfader):** 17 fixed-colour lights (left to right: 3 red,
  3 green, 2 yellow, centre blue, 2 yellow, 3 green, 3 red), swept by a 3-light window
  (only 3 are ever lit at once).
- **Colour — rotaries:** red indicator only (no green/yellow/red ramp).
- **Colour — pads:** each corner keeps the green→yellow→red pressure ramp.
- **Unmapped buttons (8 of 11):** offline; bring them online with correct colours.
- Buttons latch; rotaries show a red position indicator on a ring segment.
- **Fidelity rule: silence is `null`, never `0`.** A control the board has NOT reported
  comes back `null` from `controlFraction` and draws dark. On a rotary ring and on the
  crossfader `0` is itself a LIT position (the ring lights its north segment, the
  crossfader's window clamps to its two leftmost lights), so `?? 0` on a missing reading
  leaves exactly those two controls aglow while the hardware is dark. `setLit(null)` must
  darken every light kind, and the ring and crossfader must test for `null` BEFORE clamping
  to 0. An unbound control is `null` too: the board will never report it.

## Test

- Backend: `.venv/bin/pytest`.
- Frontend: no node build. Prefer the bridge's own route: with the bridge up, open
  `http://127.0.0.1:8686/tests/index.html` in browser-harness (no `http.server` to start or
  kill). Poll `window.__TESTS_DONE__`, then read `window.__TESTS__`, which is an **ARRAY** of
  `{name, ok, error}`. There is NO `{total, ok, failed}` summary object: total is
  `__TESTS__.length` and the failures are the entries with `!ok`. Filter them in the browser
  and print name + message; probing for `total`/`ok`/`failed` keys reads an empty array as
  green and burns a round trip.
- Syntax-check an edited client module with node's own parser, since the client has no linter
  and no build: `cp client/src/<m>.js /tmp/chk.mjs && node --check /tmp/chk.mjs`.
- After patching a small block (a `setLit` body, one `if` arm), read the block back. Fuzzy
  matching can succeed on a short `old_string` while duplicating the tail of the block, and
  the patch still reports success. `node --check` catches the syntax break; only the
  read-back catches a silent duplicate.

## Resetting the board and restarting the bridge from the client

The bottom-right admin pane in `index.html` drives two routes on the bridge; both are also
plain curl targets:

- `POST /api/collider/reset` — "Reset Board". It means the **three.js board goes dark**
  (the user's own definition) and the hardware goes dark with it: it clears the mirrored
  cc/note and sends the preset-reload SysEx through `board.py`. `present` and the port
  survive. 200 with the cleared state, else 400 with `{"error": ...}`.
- `POST /api/collider/restart` — re-execs the bridge in place; see `local-service-restart`.

`index.html` mounts the pane with `resetOnLoad: true`, so **every page load fires one
reset**. That is deliberate, do not remove it: the bridge reloads mirrored cc/note from its
state file, so the first poll would light sliders and rotaries from a dead session while the
hardware still holds that session lit. One reset at mount puts both back to dark.

The restart tell is a **boot id, not a pid**: `execve` keeps the pid. `server.py` generates
`_BOOT_ID = os.urandom(4).hex()` at import and `GET /api/collider` returns `pid`, `boot` and
`uptime_s`; the client settles a restart on a changed `boot`. Health:
`curl -s http://127.0.0.1:8686/api/collider`.

The reload frame, its side effects, and why a remote CC sweep cannot replace it, live in
`queneo` ("Darkening the whole board (LED reset)").

## Importing external SynthDefs (SPEC §9.8, §9.9)

Growing the catalog past the hand-written set is a DETERMINISTIC reshape, not a verbatim
copy. Two mechanisms force this:

- **Delivery:** `sc.py` composes the batch as `{ <fragment> }.value` → `d.asBytes` →
  `/d_recv`, so a fragment must end AT the bare `SynthDef` (no trailing `.add`, `.send`, or
  `Server` reference) — `.value` has to return the SynthDef for `.asBytes`.
- **The guard test is an EXACT-count test.** `test_every_catalogued_def_carries_the_stop_fade_and_the_ceiling`
  asserts `src.count(marker) == len(DEF_NAMES)` for each of seven substrings — `arg out=0`,
  `gate=1`, `fade=1`, `Env.asr(0.01, 1, 3)`, `Env.new([0, 1, 1, 0], [0.01, 9, 3], 'lin')`,
  `Select.kr(fade > 0, [1, fadeEnv])`, `DetectSilence.ar(`. Exact, not `>=`, so every def
  must contain EXACTLY ONE of each marker.

Because of that, an imported def needs, per file:
1. Normalize `arg out = 0` (upstream SCLOrkSynths uses spaces) to `arg out=0`, and add
   `gate=1, fade=1` if absent. Keep every bespoke arg verbatim — those are the bindable
   params.
2. Demote every `doneAction: 2` in the def's own envelopes to `doneAction: 0`, and DELETE
   the def's own `DetectSilence.ar(...)` line, so `DetectSilence` in the guard tail is the
   only thing that frees the voice (D10). Defs with no free at all (e.g. `kick_oto309`,
   `ping_mh`) are left to be freed by the guard's `DetectSilence` — that IS the fix.
3. Append the canonical guard tail byte-for-byte (reformatting breaks the exact-count
   test): decl `var stopFade`/`var fadeEnv` in the def's var block, multiply the final
   `Out.ar(out, <expr>)` signal by `stopFade * Select.kr(fade > 0, [1, fadeEnv])`, then
   `DetectSilence.ar(sig, 0.0001, 0.5, doneAction: 2)` then `Out.ar(out, sig)`.
4. Strip the upstream `metadata: (...)` object and fold `credit`/`category`/`tags` into a
   `//` provenance header comment (also what §9.9.4 requires for dedupe attribution).

Gesture/onset are READ off the graph, never hand-assigned (D9): `gate` arg →
`continuous`/`note`; perc env with `doneAction: 2` → `oneshot` (pitched iff it has a
`freq` arg); neither → self-running drone → `continuous`/`select`.

An upstream clone lives clone-only at `/tmp/SCLOrkSynths` (SCLOrkHub/SCLOrkSynths): 11
banks, 109 `.scd` files, one `SynthDef` each. Bank counts: bass 13, bells 6, drums 31,
guitar 3, keyboards 8, misc 19, organ 7, pads 9, percussion 9, strings 3, winds 1.

### Community sources (SPEC §9.9) reshape differently from SCLOrkSynths

The §9.9 sources (tidal-synths, loopier/synthdefs, awesome-synthdefs, etc.) are NOT
pre-canonicalized. Three extra filters apply before a def is a candidate:

- **SuperDirt glue:** `DirtPan.ar(sig, ~dirt.numChannels, pan, env)` →
  `Pan2.ar(sig, pan, env)` (drop the `~dirt.numChannels` arg), and `OffsetOut` → `Out`.
  `Out.ar(out, Pan2.ar(...))` defs need no change.
- **Buffer players are excluded as a class:** they reference buffers the bridge does not
  load. Filter on the UGen names `PlayBuf | BufRd | BufWr | RecordBuf | Warp1 | DiskIn |
  DiskOut | SoundIn | VOsc` plus a `buf` arg — note `VOsc` (a wavetable/`buf` reader) is
  easy to miss and is exactly the shape that compiles the largest (a 74 KB graph).
- **Declaration variants:** the extract regex must also match `SynthDef.new(` (a real
  variant in the wild), not just `SynthDef(` and `SynthDef (`; `SynthDef(?:\\.new)?\\s*\\(`
  covers all three.

Functional-arg style (`|out, sustain=1, pan, freq|`, defaults omitted) compiles fine into
a bare def — missing arg defaults only matter at play time, not `.asBytes`.

## Measuring compiled size before import (the size probe)

Compiled size is NOT source length. A 1.6 KB `.scd` can compile to a 187 KB
graph (`metalPlate`), so gate on `d.asBytes.size`, the exact payload `/d_recv`
ships — never `wc -c` of the source file. Measure a candidate BEFORE wiring it
into the catalog, with an offline sclang run:

```scd
var src = File.readAllString("/path/to/fragment.scd");
var d = ("{ " ++ src ++ "\n}").interpret.value;   // d = the SynthDef
d.asBytes.size.postln;
```

Wrap each bare `SynthDef("name", { ... })` fragment (no trailing `.add`/`.store`
because `.interpret` must return the SynthDef for `.asBytes` exactly as
`batch_source()` does) and read `.asBytes.size`. Run `/usr/bin/sclang <probe.scd>`;
`0.exit;` ends it cleanly. sclang has no usable `--version`; invoke scripts by path.

Standing gate: exclude any def whose compiled size is at 75% of the 65516-byte OSC
limit = **49137 bytes** and above, not just at the hard 65516 line. Report every
candidate sorted by size so the keep/remove line is visible.

Not every extracted def compiles. Community sources pull in classes and UGens the
bridge does not ship; those fail with `ERROR: Class not defined.` or
`... DoesNotUnderstandError` (dxkSynthDefs' `DxkFm`/`DxkFbdellop` custom UGens,
`Vowel`, `VSTPlugin`, `FbNode`, and upstream bugs like an undefined `algo` variable
or a bare `numChannels` global). Wrap each measure in `try { } { |e| ... }` so one
bad def does not abort the run, report the error per-name, and treat "needs an
uninstalled class or UGen" as an exclusion reason independent of size.

## Parking an oversized def (removing it from the catalog)

`batch_source()` delivers each def as ONE OSC message — `addr.sendMsg("/d_recv",
d.asBytes)` — and a single OSC message tops out at 65516 bytes. A def whose compiled
`d.asBytes` nears or exceeds that fails with `ERROR: makeSynthMsgWithTags: buffer overflow`
and `ERROR: Primitive '_NetAddr_SendMsg' failed`, stalling the whole batch at startup.
When that happens, PARK the def: take it out of the catalog so it is not compiled/sent at
boot, but KEEP its `.scd` file on disk. Do not delete the file and do not alter upstream —
"remove from the catalog" means "not selectable and not batch-loaded", never "wiped from
the system".

Parking is a two-line change, done in lockstep:
1. Drop the `<name>.scd` entry from `_DEF_SCRIPTS` in `sc.py` — this is what stops it being
   compiled and sent at startup (and what actually clears the overflow).
2. Drop the `<name>` entry object from `catalog.json` `examples` — this is what makes it
   non-selectable.

`_DEF_SCRIPTS` and the `catalog.json` example list are a 1:1 mirror and tests enforce it.
Edit `catalog.json` with per-entry `patch` edits after reading the file fully — a wholesale
`write_file` both trips the stale-write guard and risks clobbering the unrelated entries.

The catalog tests assert INVARIANTS, never a frozen entry list or count — do not
reintroduce a hard-coded id list when a def is added or removed:
- `test_sc.py`: `DEF_NAMES == tuple(<catalog "def" keys>)` AND every name resolves to
  `<name>.scd` beside `sc.py`. `test_load_defs_delivers_all_examples` asserts
  `numDefs == len(DEF_NAMES)` exactly (not `>=`) — that equality is what catches a def the
  server silently refuses.
- `test_map.py` / `test_server.py`: compare the exposed ids in order against
  `example_ids(load_catalog(CATALOG))`, keeping the §9.1-§9.8 baseline as an ordered
  `ids[:15]` prefix assertion rather than the whole expected list.
- Delete def-specific tests only when the def is really gone: param-mapping and
  `helper_lines` cases, `test_server.py` spawn/set_param/`select_example` cases, and
  `test_sclork_import.py`'s `PERCUSSION` tuple (percussion only).
- A def with integer-curve params (klang's `nPartials`/`nChans`) is often the sole anchor
  for integer-marshalling integration tests; removing it means deleting those tests and
  leaving `scale_value(..., "int")` covered only at the unit level in test_map.py.

Verify after parking: `.venv/bin/python -m pytest`, then run the bridge and confirm the
log ends `super-quneo-collider: N defs sent` (N = the new count) with no `buffer overflow`
or `_NetAddr_SendMsg` line.

## Pruning defs the pipeline cannot ship (three gates)

`.venv/bin/python scripts/reshape_community_synthdefs.py --prune` re-checks every shipped def and
removes the failures from disk, `catalog.json` and `_DEF_SCRIPTS` together, so the three
stay mirrored. Three gates, and the first two are not the same thing:

1. **sclang compiles it** — offline `interpret` of the fragment.
2. **scsynth accepts it** — a def can compile cleanly in sclang and still be refused by
   the server on `/d_recv`. Isolate it on a FRESH server per candidate: `load_defs()`
   returns True as soon as `numDefs >= len(_def_scripts)`, so on a warm server a short
   list is satisfied instantly and the count tells you nothing.
3. **Something is bindable** — a def whose args leave nothing for the slider ladder
   (§9.9.5) is never shipped. `params_for` coming back empty is a drop reason, and
   `test_every_example_binds_at_least_one_parameter` is the invariant that holds it. Do
   not weaken that test to admit a fixed-pitch one-shot (`FSinOsc.ar(450)`, bare
   `WhiteNoise.ar`); drop the entry.

Prune DELETES the `.scd`, unlike parking an oversized def — a pruned fragment is a
generated artifact, re-created by re-running `--write`, so losing the file costs nothing.
`--prune` also refuses to drop more than a quarter of the catalog and says so: that is a
guard against a broken probe nuking the catalog, not a measurement.

Run `--prune` with the project venv (`.venv/bin/python`), not system `python3`: the prune
probe boots the bridge's own loader, so system python dies with `ModuleNotFoundError: No
module named 'pyliblo3'` (or `liblo`) before it probes anything.

After `--write` or `--prune` the work is NOT finished until (a) the running bridge is
restarted and its counts re-read — see "Restart the bridge after any catalog / def change"
— and (b) the generated `<name>.scd` fragments are COMMITTED. The fragments are untracked
files, so staging only `catalog.json` and `sc.py` commits a catalog pointing at files a
fresh clone does not have. Stage the whole `src/super_quneo_collider/` directory, and update
`DEV_STATUS.md` in the same commit: the catalog tests derive from `catalog.json`, so the doc
is the only place the shipped-set story, the `Last updated` date and the backend test count
live. Verify the commit with: every catalog key has a tracked `<key>.scd`, and
`_DEF_SCRIPTS` equals the catalog key order.

Full recipe, bisect shape and the probe's port/timeout budgeting:
`references/def-import-gates.md`.

## Pitfalls

- Run exactly one bridge; a lone scsynth is normal, a second bridge is not. Before starting,
  check `ss -tlnp` for an existing listener on 8686 and for stray one-shot `http.server`
  fileservers, and kill leftovers.
- Pin an external-def reshape on ONE small bank first and compile it against real
  scsynth/sclang before scaling to the rest — a def that fails to compile should be
  reported with its name and upstream file, not fixed by guesswork.
- The foreground shell guard rejects long-lived servers (`http.server`, the bridge): start
  them with `background=true` and poll readiness with `curl`.
- `padCorners` is null while the note is off or x/y is missing (board-level, note-gated);
  `pane.js` LATCHES the last live corners in `_padLatch` so the pad stays lit after
  release, matching the hardware. Keep the latch in the pane so `padCorners` stays pure.
- `padCorners` returns `[bl, br, tl, tr]` in that order to match the renderer's quadrant
  mesh order; it is `null` while the note is off or x/y has not arrived yet.
- Do not hard-code a frontend test count into docs: read `window.__TESTS__.length` first;
  a stale count in DEV_STATUS/README is a review blocker for this user.
- A def that compiles in sclang can still be refused by scsynth (`exception in
  GraphDef_Recv: exceeded number of interconnect buffers`). `load_defs()` reports this
  only as a silent shortfall — it returns False because `numDefs` never reaches
  `len(_DEF_SCRIPTS)` — so the instrument boots with defs missing and no crash to chase.
- Grep the shipped fragments before blaming the bridge for SuperCollider warnings:
  `.asInt` (deprecated since 3.11) prints `Object:asInt is deprecated` once per call site
  on every def load, and the importer rewrites it to `.asInteger`
  (`grep -rn 'asInt\b' src/super_quneo_collider/*.scd`).
- A def whose compiled `d.asBytes` nears 65516 bytes overflows its `/d_recv` OSC message
  ("makeSynthMsgWithTags: buffer overflow"). Measure large/percussion defs before wiring
  them in, and park (keep-on-disk, out-of-catalog) any that overflow — see "Parking an
  oversized def" above; parking removes `_DEF_SCRIPTS` + `catalog.json` entries and never
  deletes the `.scd` file.
- A long-running bridge serves its STARTUP catalog: after `--write`/`--prune` the files on
  disk and the served page disagree until the process is restarted (browser reload fixes
  nothing). Compare the listener's start time to the file mtimes before suspecting the
  catalog or the importer — see "Restart the bridge after any catalog / def change".
- **Static files must be served `Cache-Control: no-store`** (`_serve_static` sends it and a
  test asserts it). The client is buildless ES modules read from disk, so a cached module
  means the browser silently runs pre-edit code: the file on disk is correct and the page is
  wrong, which reads exactly like a broken edit. When a client change "does not take", read
  the SERVED bytes (`GET /src/<m>.js` through the bridge) before touching the source.
- A control with no reported value must render dark, not at 0 (see the fidelity rule under
  "Board rendering model"). Two kinds make it visible: the rotary ring (0 = north indicator
  lit) and the crossfader (0 = its window clamped to the left end). User-side symptom to
  recognise: "rotaries and long slider are lit in threejs, though they are not on the real
  board".
- The bridge persists mirrored cc/note to a state file and reloads it at boot, so a fresh
  page can show a dead session's lights until something clears them. That is what the
  load-time reset is for; do not remove `resetOnLoad` to make a test simpler.
