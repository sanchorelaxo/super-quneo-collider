# QuNeo MIDI binding table (authoritative)

Ground-truth sources, in precedence order:
1. `BasicSC_QuNeo.scd` (in the QuNeoPresets dir of the QuNeo repo) — the actual
   MIDI note/CC assignments for the shipped SuperCollider preset.
2. `QuNeo.sc` (the QuNeo quark) — class constructors and their per-control
   note/pressCC/locCC/xCC/yCC arithmetic.
3. `quneo-editor/.../3d-web/LAYOUT.json` — physical geometry (38 controls, mm
   positions), NOT authoritative for MIDI numbers.
4. `mapping.json` in the collider repo — the merged inventory the bridge ships;
   derived from 1+3, so re-derive rather than trusting a stale copy.

## Physical board (38 controls) vs MIDI-mapped (30)

- 16 pads, 4 horizontal sliders, 4 vertical sliders, 1 long slider, 11
  buttons, 2 rotaries = 38 physical controls.
- Only 30 are MIDI-mapped in `BasicSC_QuNeo.scd`: 16 pads + 4 hsliders + 4
  vsliders + 1 lslider + 2 rotaries + 3 buttons. The other 8 buttons have NO
  note assignment in the preset, so they stay dark until treated specially.
- Exactly 2 rotaries — the QuNeo has two circle banks, not four.

## Channels

- Default controller channel is 15 (0-indexed) for pads/sliders/buttons.
- Rotaries (circle banks) override to channel 14.
- State is therefore nested `{channel: {number: value}}` — see the SKILL.md
  MIDI-intake section for why.

## Control bindings (channel 15 unless noted)

- Pads, index N (0..15): note N, pressCC 3N, xCC 3N+1, yCC 3N+2. Pad 15 has a
  known duplicate in the preset source (`createDrumPad(15, 16, 45, 46, 47, 15)`)
  — verify the actual on-the-wire note for the bottom-right pad against a live
  probe before trusting note 15 vs note 16.
- Horizontal sliders, index 0..3: notes 39/43/47/51, pressCC 92/100/108/116,
  locCC 93/101/109/117.
- Vertical sliders, index 0..3: notes 20/24/28/32, pressCC 60/68/76/84,
  locCC 61/69/77/85.
- Long slider, index 0: note 16, pressCC 48, locCC 49, widthCC 50.
- Buttons (the 3 lit ones): note 36 / pressCC 124, note 37 / pressCC 125,
  note 38 / pressCC 126.
- Rotaries (channel 14): circle bank 0 — note 0, pressCC 0, locCC 1; circle
  bank 1 — note 4, pressCC 8, locCC 9.

## Lighting semantics (device behaviour to mirror)

- Vertical sliders fill toward the TOP as value rises; horizontal and long
  sliders fill toward the RIGHT.
- Pads flash and go dark on release (momentary); sliders, rotaries and latching
  buttons hold their current value.
- A rotary's LED is a ring that shows the value *position* (one indicator lit),
  not a progressive fill like a slider.

## No readback — the board only speaks on touch

- The QuNeo emits nothing on ALSA subscribe/connect. A fresh `aseqdump`
  subscribed to its port records zero events until a control is physically
  touched; there is no "I am here" or "here is my state" burst on connect.
- There is no state-dump sysex and no readback: each control's value lives only
  inside the board's own LEDs and is transmitted solely as a touch event
  (note-on / CC) at the moment of interaction.
- Consequence for any live mirror: a freshly started bridge has EMPTY state and
  cannot render the physical board's current positions. The only way to learn a
  stored position is a touch that re-emits the current value. A light tap that
  lands back where it started re-sends the existing value without moving the
  control, so it is the safe way to force a resync.
- The rotary ring's angular zero is undocumented: the locCC encodes a position
  around the circle, but whether value 0 points at 3 o'clock or 12 o'clock must
  be calibrated from one real (locCC value, clock position) pair before the
  ring rendering can be trusted.
