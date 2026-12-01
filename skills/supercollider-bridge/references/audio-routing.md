# Audio routing — scsynth output to a pipewire sink

scsynth's "SuperCollider" pipewire ports are not auto-connected. Link them to
the default sink with `pw-link`. This is best-effort: any missing binary or
mismatched sink must never take the bridge down.

## Resolve the ports

```bash
# default sink name (Bluetooth, analog, HDMI — whatever the system routes to)
pactl get-default-sink

# SuperCollider output ports (client is named "SuperCollider", not "scsynth")
pw-link -o | grep '^SuperCollider:out_'

# the sink's input ports (playback ports, e.g. ...:playback_FL / _FR)
pw-link -i | grep '^<sink>:' | grep -v ':monitor_'
```

## Pair and connect

Pair SuperCollider outputs to the sink's playback inputs by CHANNEL INDEX
(zip in order), not by name — channel naming varies across devices
(`playback_FL`/`_FR`, `AUX0`/`AUX1`, `playback_1`/`_2`), and index-pairing
gives correct L/R for all of them.

```bash
pw-link SuperCollider:out_1 "$(pactl get-default-sink)":playback_FL
pw-link SuperCollider:out_2 "$(pactl get-default-sink)":playback_FR
```

Rules that make a programmatic router correct:
- Filter the sink's inputs with `startswith("<sink>:")` AND exclude
  `:monitor_` — monitor ports are capture inputs of the same sink node, not
  playback destinations.
- `sort()` both lists before zipping for deterministic L/R pairing.
- Drop any SuperCollider output with no matching sink channel (zip stops at
  the shorter list) rather than erroring.
- scsynth registers its pipewire client ASYNCHRONOUSLY after boot, so retry
  the connect briefly (poll for `SuperCollider:out_1` to appear) instead of
  one-shotting it.
- A hard dependency on `pw-link`/`pactl` is wrong for a portable bridge: guard
  with `shutil.which` or catch `FileNotFoundError`/`subprocess.CalledProcessError`
  and return empty on any failure.

## Verify

```bash
pw-link -l | grep -A3 'SuperCollider:out_'   # each out_* should show -> <sink>
```

When the user's default sink is Bluetooth, note the latency (100–300 ms) makes
it poor for a live-instrument trigger; offer the analog jack as a lower-latency
alternative rather than silently staying on Bluetooth.
