# scsynth OSC message table

Commands (Python -> scsynth):
- `/status` -> `/status.reply`
- `/notify 1` — start node life-cycle notifications. WITHOUT it, `/n_end` and `/n_go` NEVER arrive and a freed node id looks alive forever.
- `/s_new "defname" <nodeID> <addAction> <targetGroupID>` — addAction 0=addToHead, target root group 0 -> `/s_new "bubbles" 1000 0 0`. Pass a real id (never -1) whenever the bridge must be able to stop or retune the node later.
- `/n_set <nodeID> <param> <value> ...` — set one or more named params
- `/s_get <nodeID> <param>` -> replies `/n_set <nodeID> <param> <value>`. Note `/n_set` does not restart a running envelope, so an already-played envelope cannot be re-armed after the fact.
- `/c_set <busIndex> <value>` / `/c_get <busIndex>` -> replies `/c_set <busIndex> <value>` — control buses; the cheap way to meter audio (a reader synth on bus 1, polled with `/c_get 1`)
- `/quit` — shut the server down
- `/d_recv <blob>` — install a SynthDef from `SynthDef(...).asBytes` (sclang only; pyliblo3 cannot send blobs)

Replies (scsynth -> Python):
- `/status.reply <unused:int> <numUgens:int> <numSynths:int> <numGroups:int> <numDefs:int> <avgCPU:f> <peakCPU:f> <sampleRate:f> <actualSampleRate:f>` — leading int discardable; field 8 is the nominal sample rate.
- `/n_set <nodeID> <param> <value>` — response to `/s_get` (same path as the set command).
- `/c_set <busIndex> <value>` — response to `/c_get` (same path as the set command).
- `/n_end <nodeID> ...` / `/n_go` / `/n_off` / `/n_on` — only after `/notify 1`; the node id in `/n_end` is `args[0]`.
- `/fail <failedCommandPath> <errorString>` — e.g. `["/s_new", "Group 1 not found"]`.

Type notes:
- With `liblo.Server.send`, args arrive as a Python list and `types` is a tag string ('isf' = int, string, float).
- Never pass a typespec through as a send argument — types are auto-inferred from Python values.
