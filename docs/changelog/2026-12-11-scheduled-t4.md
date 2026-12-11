# chore/scheduled-t4

## What changed

- The nightly run also audits the locked dependencies: new recipe `just q-audit` (`uv audit`, OSV). The secret scan was
  already in it. A red run is mailed by GitHub and blocks the next release tag.
- The `deps-audit` chore pointed at `uvx osv-scanner`, which does not exist on PyPI; it now uses the nightly run or
  `just q-audit`.
- Closes B-261206-scheduled-t4.

## Tests

None; the workflow was run once by hand after landing.
