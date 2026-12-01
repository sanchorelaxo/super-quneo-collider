# Voice lifecycle: own it, fade it, cap it

A bridge that spawns sound must be able to stop it. These are the invariants and
the measured evidence behind the rules in SKILL.md (Super-quneo-collider D10).

## The wrapper every def carries

Defs ship to scsynth as ONE `/d_recv` blob per batch (see
`templates/synthdef_deliver.scd`), so anything that must hold for every example
has to live INSIDE the `.scd` fragment. This wrapper does:

```supercollider
SynthDef("name", { arg out=0, /* params */, gate=1, fade=1;
    var sig = /* example body */;
    var stopFade = EnvGen.kr(Env.asr(0.01, 1, 3), gate, doneAction: 0);
    var fadeEnv = EnvGen.kr(Env.new([0, 1, 1, 0], [0.01, 9, 3], 'lin'), 1, doneAction: 0);
    sig = sig * stopFade * Select.kr(fade > 0, [1, fadeEnv]);
    DetectSilence.ar(sig, 0.0001, 0.5, doneAction: 2);
    Out.ar(out, sig);
});
```

Roles:

- `gate=1` + `Env.asr(0.01, 1, 3)` = the 3 s stop fade. A selection, a release, or
a mode change sends `gate=0`.
- `Env.new([0, 1, 1, 0], [0.01, 9, 3])` driven by the CONSTANT `1` = the 12 s
ceiling (0.01 attack + 9 hold + 3 fade). Driving it from `gate` instead is the
trap: an `EnvGen` with an open gate holds at its release node, so it emits `1`
forever and doneAction 2 never fires. The node then never frees.
- `Select.kr(fade > 0, [1, fadeEnv])` = the per-spawn switch. `fade=0` replaces
the ceiling with a constant, so the voice rings until its gate closes or the body
goes silent. No recompile, no node surgery.
- `DetectSilence.ar(sig, 0.0001, 0.5, doneAction: 2)` OWNS the free. Demote each
example's own envelope to `doneAction: 0`, otherwise the free depends on the
ceiling being on and `fade=0` leaks nodes.
- `/n_set` does NOT restart a running envelope, so a ceiling cannot be
re-armed after the fact. Anything that changes a voice's life is decided at
spawn.

Do NOT build the cap from `Env.linen(9, 3)`: that is 13 s total (attack counts)
and it ignores `gate`.

## Measured, not inferred

Real scsynth, real defs, `on_node_end` hooked to wall clock:

| mode | behaviour |
| --- | --- |
| `fade=1` | `/n_end` at ~12.5 s |
| `fade=0` | still ringing at 13.5 s; `gate 0` then `/n_end` ~3.5 s later |
| `gate 0` any mode | ~3.5 s (3 s env + 0.5 s silence detect) |

`numSynths` back to 0 afterwards in both modes. Verify changes here before
touching the control plane: a wrong cap fails silently in the def, where no
Python test can see it.

## Bridge-side contract

- The bridge picks the node id; never `-1`. `-1` is untracked, so it cannot be
  retuned and cannot be stopped. That is the drone/"fuzzing" failure mode.
- One live voice per continuous example: first activity spawns, later activity is
  a single `/n_set` on the tracked id. `oneshot` entries spawn per hit and are
  tracked the same way.
- `/notify 1` once after boot, or `/n_end` never arrives and the tracker holds
  dead ids. Drop the id in the `/n_end` handler (node id = `args[0]`).
- `start()` loads defs and binds controls but spawns NOTHING. A boot-time spawn
  means sound with nobody touching the instrument.
- Changing the ceiling mode stops whatever is sounding, because the mode only
greys voices started after the change.
- Surface the mode as bridge state (`fadeEnabled` on the status endpoint,
  a POST route to change it) and let the UI mirror it on every poll. Two sources
  of truth for a switch that also lives in the def gives a checkbox that lies.

## Probing pitfalls that cost real time

- **Give every probed def its own node id.** Reusing one id across defs makes the
  later spawns no-ops or replacements, and the defs read as silent. That is a
  PROBE bug that looks exactly like a product regression.
- **Meter the bus instead of guessing.** Build a reader synth once
  (`In.ar(0, 2)` -> `Amplitude.kr(sig.sum, 0.01, 0.05)` -> `Out.kr(1, ...)`),
  then poll `/c_get 1`. A silent def becomes a number. Bus 0 is the default
  `out`, so every def's level is readable there.
- Some upstream examples are legitimately tiny (a 0.1 s blip) or self-reap in a
  couple of seconds at their DEFAULT args. Read the def's own envelope and the
  catalog's default params before calling it a regression.
- Run probes on their own scsynth port so they do not fight a live bridge, and
  tighten any `pkill` pattern: `pkill -f "scsynth.*57556"` can match its own
  shell and kill the probe (exit `-15`).
- `FAILURE IN SERVER /n_set Node N not found` from a probe is expected once a
  def self-reaps; it is not evidence about the def.
