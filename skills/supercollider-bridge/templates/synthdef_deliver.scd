// One-shot sclang: compile a SynthDef and /d_recv it to a running scsynth as a blob.
// Usage: sclang templates/synthdef_deliver.scd   (positional FILE, not stdin)
// Ends itself via 0.exit. Edit HOST/PORT/DEF as needed.
var addr = NetAddr("127.0.0.1", 57110);
var d = SynthDef("bubbles", { arg out=0, wobble=0.4, innerWobble=8, releaseTime=4;
  var f, zout;
  f = LFSaw.kr(wobble, 0, 24, LFSaw.kr([innerWobble, innerWobble / 1.106], 0, 3, 80)).midicps;
  zout = CombN.ar(SinOsc.ar(f, 0, 0.04), 0.2, 0.2, 4);
  zout = zout * EnvGen.kr(Env.linen(releaseTime: releaseTime), doneAction: 2);
  Out.ar(out, zout);
});
addr.sendMsg("/d_recv", d.asBytes);   // asBytes -> Int8Array -> OSC blob 'b'
"D3-DEF-SENT".postln;
0.exit;
