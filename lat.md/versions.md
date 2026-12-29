# Python versions

What the package knows about each Python version, and where that knowledge is kept. This data is the package's main content: what exists on a version, and what needs working around there.

## Where the data lives

Three tables hold the knowledge about CPython's tests. Each one gets a version condition only where two versions really differ.

- [[src/asyncio_tests/_groups.py#GROUPS]] says which groups exist and which classes back each one, see [[adapter#Groups]].
- The overrides listed there correct test classes that cannot run on a foreign loop as they are, see [[adapter#Overrides]].
- [[src/asyncio_tests/_capabilities.py#CAPABILITIES]] says which tests need each optional capability, see [[adapter#Unsupported capabilities]].

As CPython cleans up its tests, the data for new versions gets shorter. The data for old versions stays, because those versions never change.

## Groups by version

A [[src/asyncio_tests/_groups.py#Group]] names the first Python version that has its tests, and [[src/asyncio_tests/_groups.py#available]] returns the groups of the running interpreter.

The version is compared with `sys.version_info`, so pre-releases of that version count as having the tests. `reader_writer` is the only such group so far: `ReaderWriterTestsMixin` was added to CPython `main` on 2026-12-21, for 3.16.

- A group that the running version lacks produces no class, and its classes are never imported.
- Its name stays valid in `skip_groups`, because group names are stable and a caller shares one call across Python versions.
- A test ID in it matches nothing and warns, like the ID of any test that the running version lacks.
- A [[adapter#Unsupported capabilities|capability]] entry in it is ignored.

Availability is keyed by version instead of detected by trying to resolve the class. A class that does not resolve on a version that should have it was renamed in CPython, and that must surface as an error, see [[self-tests#Real groups#Every group resolves and has tests]].

## Verified versions

The versions on which a trivial subclass of the stock loop passes every group, with the number of tests in each group.

Python 3.15.3 is checked in CI on Linux, macOS and Windows. CPython `main` was checked at commit `ec292f7b25d` (3.16.0a3+) on macOS only, with a local source build.

| Group | 3.15.3 | `main` |
|---|---|---|
| `events` | 73 | 73 |
| `reader_writer` | | 25 |
| `subprocess_protocol` | 14 | 14 |
| `sock` | 15 | 15 |
| `sendfile` | 23 | 24 |
| `buffered_proto` | 1 | 1 |
| `start_server` | 1 | 1 |
| `start_tls` | 15 | 17 |
| `ssl` | 24 | 27 |
| `server_context` | 6 | 6 |
| `server_context_ssl` | 6 | 6 |
| `subprocess` | 40 | 45 |
| `locks` | 12 | 13 |
| Total | 230 | 267 |

## Python 3.16

What changes with 3.16, which is still CPython `main`. None of it has run on Windows, because CI only uses released interpreters.

- The `reader_writer` group exists. A loop without `add_reader()` cannot pass any of its tests, so the `add_reader` capability covers the whole group.
- The proactor loop implements `add_reader()` and `add_writer()`. CPython no longer skips the three `events` tests for it, and [[tests/test_stock_loop.py#UNSUPPORTED]] no longer declares the capability unsupported on Windows.
- `ReaderWriterTestsMixin.assertNoFdRegistrations()` inspects the selector of a selector loop, and CPython's concrete proactor class overrides it. [[src/asyncio_tests/_fixtures.py#ProactorFdRegistrations]] does the same, see [[adapter#Overrides#What the concrete classes add]].
