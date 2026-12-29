# asyncio-tests

Run CPython's own asyncio tests against any event loop implementation, on
every supported Python version.

CPython's test suite contains many tests that exercise an event loop through
its public API only. Alternative event loops want to run those tests against
themselves, but the tests differ between Python versions: which test classes
exist, what they are called, how each one obtains its loop, and which tests
can only pass on the stock loops. `asyncio-tests` hides those differences
behind a single function that takes a loop factory.

The package is planned to do two things:

- **Adapter.** Given a loop factory, return `unittest.TestCase` classes built
  from the loop-independent tests that ship with the running interpreter in
  `test.test_asyncio`.
- **Backports.** Carry copies of tests that were added to newer CPython
  versions, for interpreters that do not have them yet, the way
  `typing_extensions` carries newer typing features.

## Status

Early development. The package installs but has no functionality yet.

## Requirements

The interpreter must ship CPython's `test` package, because that is where the
tests come from. Check with:

```console
$ python -c "import test.test_asyncio"
```

Interpreters from Homebrew and GitHub's `actions/setup-python`
have it. Interpreters installed by uv do not, and neither does the Python that
comes with macOS.

There are no runtime dependencies.

## Development

Create a virtual environment from an interpreter that ships the `test`
package, install the package into it, and run the tests with `unittest`:

```console
$ uv venv --python /opt/homebrew/bin/python3.15
$ uv pip install -e .
$ .venv/bin/python -m unittest
```

## Licence

[Apache-2.0](LICENSE).
