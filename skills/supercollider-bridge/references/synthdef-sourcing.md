# Sourcing and cataloguing SynthDef collections

Growing a *selectable example catalog* (the super-quneo-collider `<select>` is the
current consumer) means importing named, self-contained SynthDefs from existing
collections rather than authoring new ones. This file is the survey-and-classify
recipe; SKILL.md carries the compact always-on rules.

## Survey GitHub without cloning

Read candidate defs straight from raw content -- no clone, no bundler:

```
https://raw.githubusercontent.com/<owner>/<repo>/<branch>/<path>
```

- Resolve the default branch and the file list from the GitHub API
  (`/repos/<owner>/<repo>` then `/repos/<owner>/<repo>/git/trees/<sha>?recursive=1`)
  rather than assuming `master` -- several collections sit on `main`.
- Extract def names and arg signatures with a regex over the raw text
  (`SynthDef\(\\` + a word), and count defs with a whole-word `SynthDef` match.
  A file with zero matches is a helper or tweet dump, not a def pool.
- Rank sources by: licence present? one-def-per-file? defs already known? The
  cleanest source is one `<name>.scd` per def with a standard `arg` header.

## Classify each def before importing

1. **Gesture** -- read it, never guess:
   - a `gate` argument => `continuous` (a sustained ADSR the board opens with
     `gate=1` and closes with `gate=0`);
   - a self-freeing envelope (`Env.perc` / `Env.sine` / `Env.linen` with
     `doneAction: 2`) and NO `gate` => `oneshot` (the synth frees itself).

   For a `continuous` def there is a second, independent axis -- **onset**, the
   way the voice *starts* -- which drives the bridge routing, not the timbre:
   - **drone** (self-running: an `Impulse`/noise/feedback machine with no note
     input) -- start it on selection, fade it on deselection; a note event is
     unbound.
   - **gated note** (the pad/press is the gate) -- spawn `gate=1` on press,
     `gate=0` on release; pitch may come from a slider, not the note number.
   - **cc-triggered** (starts silent, needs a slider/CC) -- first bound-slider
     move spawns, later moves retune the one live voice.
   A `oneshot` fires on its trigger surface (pad-corner press) and frees through
   the envelope; a slider move tunes the *next* hit, it does not fire one.
2. **Can it sound alone?** Reject or flag any def whose sound needs a sample
   (`buf` arg, `PlayBuf`, `BufRd`, `Warp1`, `DiskIn`). It cannot sound from a
   select list alone; keep it only once the catalog carries a default sample per
   entry.
3. **Is it a def or a program?** A collection may hold GUI *instrument programs*
   (`In.ar(\bus)`, `Element`s, a `createDrone` closure) rather than standalone
   SynthDefs. Lifting one def out of each is a reshape, not a copy; do them last.

## Reshapes that keep the timbre

- **SuperDirt glue.** Defs written for Tidal/SuperDirt route through
  `DirtPan.ar(sig, ~dirt.numChannels, ...)` and read the `~dirt` global, which does
  not exist under a bare scsynth. Rewrite to `Pan2.ar(sig, pan)` / `Out.ar(out, sig)`
  and strip `~dirt` and `OffsetOut`. Routing only, no timbre change.
- **`\name.kr(default)` is already OSC-addressable.** Defs using Control-style
  args (`\freq.kr(440)`) need no `arg` promotion; the control binding reads the
  same name either way. Promoting `\name.kr(default)` to `arg name=default` is
  still safe **even when the body reassigns the arg** (`name = name * (expr)`,
  the standard "wrap the pitch in an envelope" idiom): the control is read on
  the RHS *before* the local shadow, so `/n_set name` retunes. Do NOT "clean up"
  that reassignment into a literal -- folding `name = 440 * (expr)` drops the
  control and silently breaks retuning while every other arg still works.
- **`expr ! 2` is the `dup` stereoization idiom, precedence is a trap.**
  Upstream code often mixes to mono then spreads with `(...) * gain ! 2`. Whether
  `!` binds tighter or looser than `*` is easy to misread, so parenthesize the
  mono sum (`((snare + bdrum + hihat) * 0.4) ! 2`) or split into two statements.
  Keep an upstream `! 2` verbatim; it aliases `.dup(2)` and rewriting it to
  `Pan2`/`Splay` is a needless timbre change.
- **Anonymous one-liners.** `{ ... }.play` tweets are not named defs; each needs a
  `SynthDef(\name, { ... })` wrapper plus a name. Low priority.

## Dedupe by normalised def name

Key every entry by its name lowercased with non-alphanumerics stripped
(`moogBass` == `moogbass`). Diff every candidate against the names already in the
catalog and drop collisions -- never import the same def twice. On a
same-name-different-graph clash, the version already standardised to the catalog's
arg convention wins.

## Licensing is load-bearing when defs are checked in

If the bridge ships each def's `.scd` inside the package, importing it is
*redistribution*, not referencing. So:

- **GPL-3.0 sources** -- copyable, but copyleft travels with the file; keep the
  upstream LICENSE beside the imported def.
- **No LICENSE file** -- "public on GitHub" is not a license. Keep the upstream
  URL, file and author in the def's header comment, use it locally, and clear or
  replace it before any public release.
- Record provenance (repo + path + author) in the def header for every import.

## Fix the rules, keep authoring mechanical

Put the *rules* (gesture read, reshape, dedupe key) in the project spec so per-def
`catalog.json` authoring is mechanical: diff the name, apply the reshape, read
`gate`, then bind the first two or three non-`out`/`pan` args to the control ladder
in declaration order.
