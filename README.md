# asyncio-tests

Run CPython's own asyncio tests against any event loop implementation, on
every supported Python version.

CPython's test suite contains many tests that exercise an event loop through
its public API only. Alternative event loops want to run those tests against
themselves, but the tests differ between Python versions: which test classes
exist, what they are called, how each one obtains its loop, and which tests
can only pass on the stock loops. `asyncio-tests` hides those differences
behind a single function that takes a loop factory.

## Usage

Call `make_test_cases` with a loop factory in a test module, and add the
classes it returns to the module's namespace. unittest and pytest both
collect them from there:

```python
# test_my_loop.py
from asyncio_tests import make_test_cases

from my_package import MyLoop

globals().update(
    make_test_cases(
        MyLoop,
        prefix="My",
        # Optional capabilities the loop does not have.
        unsupported=["add_reader"],
        # Tests the loop is known not to pass yet, as 'group.test_name'.
        expected_failures=["sock.test_sock_accept"],
        # Tests that hang, which cannot be expected failures.
        skip_tests=["events.test_create_server"],
        # Whole groups to leave out.
        skip_groups=["sendfile"],
    )
)
```

The tests come in groups, and each group becomes one class named after it,
such as `MySockTests`. The groups so far are `events`, `subprocess_protocol`,
`reader_writer`, `sock`, `sendfile`, `buffered_proto`, `start_server`,
`start_tls`, `ssl`, `server_context`, `server_context_ssl`, `subprocess` and
`locks`.

asyncio allows a loop to leave some methods unimplemented, as its own
proactor loop on Windows does with `add_reader()` and `add_writer()` before
Python 3.16. Name such a capability in `unsupported` and the tests that need
it are skipped; `add_reader` is the only one so far. No test is skipped this
way unless you ask for it.

Some `reader_writer` tests check that the loop no longer watches a file
descriptor after `remove_reader()` and `remove_writer()`. asyncio has no
public way to ask a loop for that, so nothing is checked unless you pass a
function of your own:

```python
def no_fd_registrations(loop):
    assert not loop.watched_fds()  # whatever your loop offers


globals().update(make_test_cases(MyLoop, no_fd_registrations=no_fd_registrations))
```

A test listed in `expected_failures` that starts passing is reported as an
unexpected success and fails the run, so the list can only shrink. A test ID
that matches nothing only produces a warning, because the tests differ
between Python versions.

## Status

Early development, tried on Python 3.11 to 3.15 and on pre-releases of 3.16.
Still planned:

- Groups for asyncio's high-level library, such as queues, timeouts, task
  groups and streams.
- Skipping, by default, the tests that can only pass on the stock loops
  because they reach into their internals.
- **More backports.** Copies of tests that were added to newer CPython
  versions, for interpreters that do not have them yet, the way
  `typing_extensions` carries newer typing features. So far Python 3.11 to
  3.14 get the `server_context` groups, which CPython added in 3.15, and
  Python 3.11 to 3.15 get `reader_writer`, which CPython added in 3.16.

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
package, install the package and its development dependencies into it, and run
the tests with `unittest`:

```console
$ uv venv --python /path/to/python3.15
$ uv pip install -e . --group dev
$ .venv/bin/python -m unittest
```

Format and lint the code with Ruff:

```console
$ .venv/bin/ruff format
$ .venv/bin/ruff check
```

## Licence

`asyncio-tests` is released under the [Apache License 2.0](LICENSE).

The test files in `src/asyncio_tests/_backports/` are copied from CPython and
are under the [Python Software Foundation License](LICENSE-PSF).
