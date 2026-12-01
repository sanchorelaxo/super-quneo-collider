# Import gates: what "it compiles" does not cover

Depth for the import/prune workflow in SKILL.md. Read this when a def that compiles
offline still fails to arrive, or before extending `scripts/reshape_community_synthdefs.py`.

## Why sclang compiling is not enough

`batch_source()` in `sc.py` delivers every catalogued def in ONE sclang run and ONE
`/d_recv`. Two failure shapes survive an offline `interpret`:

- **OSC overflow:** one def's `d.asBytes` nears the 65516-byte message limit
  (`makeSynthMsgWithTags: buffer overflow`).
- **Server-side graph rejection:** the graph needs more interconnect buffers than scsynth
  has, so scsynth answers
  `exception in GraphDef_Recv: exceeded number of interconnect buffers` and takes the rest
  of the batch down with it. Nothing about the source looks wrong; the def is simply too
  wide for the server's buffer budget.

`load_defs()` cannot tell you which. It polls `status()["numDefs"]` and reports success at
`numDefs >= len(self._def_scripts)`, so a rejected def shows up ONLY as
`load_defs() is False` plus a shortfall in `numDefs`, printed before the
`super-quneo-collider: N defs sent` line.

## The probe: one fresh server per candidate

```python
s = ScServer(port=57900)            # scratch port, clear of 57110/8686
assert s.boot()
s._def_scripts = [str(SRC / f"{n}.scd") for n in subset]
s.load_defs(timeout=20.0)           # returns False when the batch falls short
assert (s.status() or {}).get("numDefs", 0) < len(subset)   # -> refused
s.stop()
```

Empirical checkpoints

- **Fresh server, always.** The single biggest measurement bug: a server that already
  holds the defs satisfies `numDefs >= len(_def_scripts)` for a 1-item list immediately, so
  a warm server reports "all rejected" and invents rejections that a fresh server disproves.
  One candidate per server, and boot it inside the probe.
- **Budget the timeouts.** A FAILING probe waits out the full `load_defs` timeout (the
  shortfall is what you are measuring), so it costs ~20 s; a passing probe returns as soon
  as the count is reached. Budget ~2·log2(N) failing boots.
- **`_def_scripts` is a plain iterable.** Assigning a list works; `load_defs()` just writes
  that list into the temp `.scd` it hands to sclang.
- **Kill stale servers first.** A leftover defunct `scsynth` (check `pgrep -a scsynth`) will
  hold a scratch port and make the next probe fail for the wrong reason.

## Finding the offender: chunk scan, then bisect

With one bad def among N, do not probe defs one at a time (N boots). Cheapest order:

1. **Chunk scan.** Cumulative load in chunks of ~16, watching the `numDefs` delta against
   the chunk size; the chunk whose delta is short by one holds the offender. One pass,
   ~N/16 boots, and it also proves the rest of the catalog is clean.
2. **Bisect inside that chunk.** Recurse on halves with the fresh-server probe above:
   `refused(subset)` = the subset's `numDefs` came back short; split until one name.
   `server_rejects()` in the importer is exactly this walk, over the whole catalog.

## The three gates in `--prune`

| gate | function | drop reason printed |
| --- | --- | --- |
| sclang compiles it | `compile_shipped` | `uncompilable defs` |
| scsynth accepts it | `server_rejects` | `server-rejected defs` |
| something is bindable (§9.9.5) | catalog `params` empty | `defs that bind nothing` |

Each drop rewrites all three places at once (`drop_defs`): delete `<name>.scd`, pop
`catalog.json` `examples`, regenerate the `_DEF_SCRIPTS` tuple via `def_scripts_block`,
with a `compile()` syntax gate before the write. One broken def is fatal for the whole
batch at boot, so a def that cannot be shipped must not be in the catalog.

The >25% refusal in `prune_uncompilable` is a guard: a probe bug that suddenly condemns a
quarter of the catalog is far more likely than a quarter of the defs going bad, so it
stops and reports instead of emptying the catalog.

## Same gates, applied at import time

Keep the rules in the importer so a re-import cannot reintroduce what prune just removed:

- `plan()` drops candidates that are unrunnable or unbindable (buffer players,
  audio-rate-input effects, duplicate names, no audio output, empty params).
- `fix_deprecated()` rewrites `.asInt` to `.asInteger` on every generated fragment, so a
  fresh import never re-adds the sclang 3.11 deprecation warnings to the boot log.

## Verifying

1. `.venv/bin/python scripts/reshape_community_synthdefs.py --prune` and read the printed
   counts. Use the venv interpreter: the probe boots the bridge's loader, so system
   `python3` fails with `No module named 'pyliblo3'` before probing anything.
2. `.venv/bin/python -m pytest` — `test_load_defs_delivers_all_examples` must see
   `numDefs == len(DEF_NAMES)` and no `GraphDef_Recv` line in the output.
3. Restart the bridge — a running one still serves its startup catalog and holds the old
   defs; a browser reload does not change that. Then confirm the log shows N defs sent with
   no deprecation warnings, `/api/collider` serves N examples, a real `scsynth` is alive,
   and POSTing one imported id to `/api/collider/example` returns its `helper` bindings.
