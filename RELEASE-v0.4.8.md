# incentive-ci 0.4.8

Two fixes to how a generated incentive-test suite behaves relative to pytest. Both are about one thing: the suite and
our plugin must be honest when `incentive-ci` is **not** running the show, and loud only when it is.

## Fixed

- **A generated suite no longer breaks a maintainer's plain `pytest`.** `incentive-ci init` (both the subnet-template
  and the `--scorer` layouts) writes a test file that needs the `incentive_ci` package. When a maintainer who has not
  installed the tool ran their own `pytest`, that file raised a collection error and failed the whole run. The generated
  file now guards its import with `pytest.importorskip("incentive_ci")`, so without the package the incentive tests
  **skip** cleanly and the maintainer's other tests are unaffected. With the package installed (as in CI) they run as
  before.

- **`incentive-ci run` fails visibly when nothing actually ran.** If a failed install (or an all-skipped / all-deselected
  suite) leaves pytest with no test body executed, pytest itself exits 0 — a green check for a suite that proved nothing.
  `incentive-ci run` now exits non-zero in that case and prints `no incentive tests ran`, so CI goes red instead of
  silently passing. A legitimate all-`xfail` suite (bodies do run) stays green.

## The guard is scoped to `incentive-ci run` — the plugin is inert in everyone else's pytest

`incentive_ci` ships a `pytest11` plugin, so once the package is installed its plugin loads in **every** pytest session on
that machine, including projects that have nothing to do with incentive-ci. The "nothing ran -> not a pass" guard is
therefore gated: it fires **only** when our own `incentive-ci run` started the session (it injects a hidden `--ic-run`
flag), never on a plain `pytest`, and never on `--collect-only` (which editors run constantly). Under `pytest-xdist` the
flag propagates to workers but the guard fires once, on the controller. For any other project, a plain `pytest` —
including `--collect-only`, an all-skipped run, a no-tests run, a normal pass and a normal failure — exits exactly as it
would with the plugin disabled.

## If you are already using incentive-ci

`pip install -U incentive-ci`, then re-run `incentive-ci init --force` to refresh the generated test file with the
`importorskip` guard (or add `pytest.importorskip("incentive_ci")` at the top of your `tests/incentives/test_incentives.py`
yourself). Nothing else changes; your CI workflow is untouched.
