"""pyliblo3 control-plane round-trip against a live scsynth.

Assumes the SynthDef is ALREADY loaded (delivered by one-shot sclang via
/d_recv -- python cannot send OSC blobs). Verifies:
  /s_new "bubbles"  -> node (a /fail reply means def-not-loaded / node conflict)
  /s_get wobble     -> declared default
  /n_set wobble 10  -> live param change
  /s_get wobble     -> confirm the change

pyliblo3 0.17.0 callback order is (path, args, types, src): args is a list,
types is the tag string.
"""
import time
import sys
import pyliblo3 as liblo

SC_HOST = "127.0.0.1"
SC_PORT = 57110
REPLY_PORT = 9001
NODE_ID = 1000

server = liblo.Server(REPLY_PORT)
target = liblo.Address(SC_HOST, SC_PORT)
replies = []

def on_msg(path, args, types, src):
    replies.append((str(path), list(args), str(types)))

server.add_method("/n_set", None, on_msg)   # /s_get replies arrive as /n_set
server.add_method("/fail", None, on_msg)

def drain(timeout=1.5):
    end = time.time() + timeout
    while time.time() < end:
        server.recv(100)
        if replies:
            break

def get_param(name):
    replies.clear()
    server.send(target, "/s_get", NODE_ID, name)
    drain(1.5)
    got = [r for r in replies if r[0] == "/n_set"]
    print("  %s: /s_get reply -> %r" % (name, got[-1] if got else "(none)"))
    return float(got[-1][1][-1]) if got else None

server.send(target, "/s_new", "bubbles", NODE_ID, 0, 0)
drain(1.5)
fails = [r for r in replies if r[0] == "/fail"]
if fails:
    print("S_NEW FAILED:", fails)
    server.free()
    sys.exit(1)
print("OK  /s_new 'bubbles' -> node %d (no /fail)" % NODE_ID)

w0 = get_param("wobble")
server.send(target, "/n_set", NODE_ID, "wobble", 10.0)
time.sleep(0.3)
print("    sent /n_set %d wobble 10.0" % NODE_ID)
w1 = get_param("wobble")

print()
if w0 is not None and abs(w0 - 0.4) < 1e-3 and w1 is not None and abs(w1 - 10.0) < 1e-3:
    print("ROUNDTRIP OK  wobble %.3f -> %.3f" % (w0, w1))
    server.free()
    sys.exit(0)
else:
    print("ROUNDTRIP FAILED  default=%s after=%s" % (w0, w1))
    server.free()
    sys.exit(1)
