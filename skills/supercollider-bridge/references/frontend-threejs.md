# super-quneo-collider three.js client

The browser frontend renders the QuNeo board as a three.js scene and lights each
control from the bridge's `/api/collider` state. Lives in
`~/Documents/git/super-quneo-collider/client/`. Served over HTTP by
the bridge on `:8686`.

## Layout

- `src/render.js` — builds the board geometry and per-control light meshes
  (`buildBoard` plus the `SEGMENTS` / `RING` sizing constants). This is the only
  file that touches three.js geometry; the model/poller is renderer-free.
- `src/board.js` — layout + light model + `setLit`/fraction mapping + the
  `/api/collider` poller.
- `tests/` — zero-build harness; no npm deps and no build step (see below).

## Board coordinate convention (three.js)

The camera sits at `(0, +y, +z)` looking at the origin, so in the board's x-z
plane (y = 0), relative to the screen:

- north / top of the board = smaller world `-z` (away from the camera). The
  rendered board's "top" is its low-z side, mirroring how a vslider fills
  "bottom-up" from its largest-z rung (index 0 = nearest camera = bottom).
- east / right (3 o'clock) = `+x`; south = `+z`; west = `-x`.
- three.js angle 0 points along `+x`, i.e. EAST / 3 o'clock, not north. Any
  control whose zero means 12 o'clock (e.g. a rotary) must offset its ring angle
  by `-π/2`: `angle = (i / N) * 2π - π/2` puts segment 0 at `-z` (north) and
  advances clockwise.

A position-only test asserting `mesh[0]` is the unique minimum-z segment pins
this geometry; assert `mesh[0].z === min(zs)` rather than an explicit coordinate
so the check is robust to any future board translation.

## Running the tests (zero-build browser harness)

No test runner and no build step — the harness is plain ES modules that publish
results on `window.__TESTS__` (an array of `{name, ok, error}`) and set
`window.__TESTS_DONE__` when finished. Run it by serving `client/` over HTTP (the
bridge already does, on `:8686`) and loading `/tests/index.html` in a real
browser, then reading `window.__TESTS__` as JSON.

Pitfalls:

- Edited ES module files (`render.js`, etc.) are served from the browser's HTTP
  cache, so a stale module keeps the pre-fix geometry (or misses a brand-new
  export, e.g. `does not provide an export named 'setFade'`) after an edit. To
  pick up edits, disable the cache over CDP (`Network.enable` then
  `Network.setCacheDisabled` with `cacheDisabled=true`) before navigating.
- When a `?query` URL 404s, the ROUTER is the bug, so fix the router instead of
  working around it in the test. A stdlib handler that routes by comparing
  `self.path` verbatim folds the query into the route, so the SAME bug hits the
  static route and every API route at once (`/index.html?v=2` and
  `GET /api/collider?t=1` both 404, while `/` is fine). Strip it in one place
  (`urlsplit(self.path).path`) and pass that to every handler and to the static
  file resolver. Test all of it together: static page, API GET, POST, `/`,
  a missing file, and a traversal attempt.
