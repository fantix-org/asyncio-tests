---
lat:
  require-code-mention: true
---
# Self-tests

What the package's own test suite verifies. It uses stand-in loops built on the stock loop, so it needs no third-party code. How to run it is described in [[project#Self-tests]].

## Mechanics

The rules of [[adapter#Entry point]] are checked on synthetic groups instead of CPython's suites, so that the tests stay small and their outcomes are known.

[[tests/synthetic.py]] has one class per [[adapter#Loop seams|loop seam]], each with a test that passes and a test that fails, and records the loop every test ran on. It also has classes with the shapes that need an [[adapter#Overrides|override]]. [[tests/test_mechanics.py#MechanicsTests]] replaces the group registry with these classes, and the capability table with a synthetic one, for the duration of each test.

### Every seam gets the factory's loops

For each seam spelling, every test runs on a loop created by the caller's factory, and the factory is called once per test.

### The runner is replaced only where unittest needs it

A generated class has its own `_setupAsyncioRunner()` exactly when it is based on `IsolatedAsyncioTestCase` and that class has no `loop_factory` attribute, see [[adapter#Loop seams#IsolatedAsyncioTestCase without loop_factory]].

### Fixture bases contribute no tests

A group built on a class without a `setUp` of its own, with a second class below it for the fixtures, has only the tests of the first. An ID naming a test of the second class matches nothing.

### Overrides come before the tests class

A group whose class hard-codes its loop in `setUp` runs on the factory's loop when it lists an override that replaces that `setUp`.

### A backport stands in for a missing class

A group that has a [[adapter#Backports|copy]] gets its tests from the copy when the interpreter does not have its class, and from the interpreter's class when it does. The class counts as missing when its module does not exist, and when the module exists without it.

A missing parent package is raised with or without a copy, and so is an `AttributeError` raised while the module is being imported. A missing module or class is raised for a group that has no copy.

### asyncio.run takes the loop factory on every version

With [[src/asyncio_tests/_fixtures.py#AsyncioRunFactory]], `asyncio.run()` runs on the factory's loop during a test, called with or without a loop factory, and is the original function again afterwards. The replacement for Python 3.11 is also called directly, so every version tests it.

### Tests are skipped without the ssl module

On an interpreter where `import ssl` fails, [[src/asyncio_tests/_fixtures.py#NeedsSsl]] skips a test before the rest of its `setUp` runs. Where the module exists it changes nothing.

### Any loop can be closed

[[src/asyncio_tests/_fixtures.py#CloseLoop]] closes a loop that is not a `BaseEventLoop` through public API only, shutting down its default executor first unless the loop is closed already. A stock loop is handed to CPython's own method instead.

### The caller checks for leftover file descriptors

With [[src/asyncio_tests/_fixtures.py#NoFdRegistrations]], a test that calls `assertNoFdRegistrations()` runs the function given to the entry point as `no_fd_registrations`, with the loop of the test.

What the function raises fails the test. Without a function nothing is checked, and the check of the test class, which reads a private attribute, does not run.

### Classes are named and placed for the caller

Generated classes are `TestCase` subclasses named from the prefix and the group, and their `__module__` is the module that called the entry point.

### Skipped groups are left out

A group named in `skip_groups` produces no class.

### Unknown group is an error

A group name in `skip_groups` that is not registered raises `ValueError` naming it.

### Unsupported capability skips its tests

Declaring a capability unsupported skips the tests that need it, with a reason naming the capability, even when one is also listed as an expected failure. A table entry for a test that does not exist produces no warning.

### A capability can need a whole group

A capability entry that names a group skips every test of that group, with a reason naming the capability, even a test that is also listed as an expected failure. No `setUp` of the group runs, and the other groups are not affected.

### Supported capabilities change nothing

Without a declaration that matches them, the tests that need a capability run and fail like any other test.

### Unknown capability is an error

A name in `unsupported` that is not a known capability raises `ValueError` naming it.

### Skipped tests do not run

A test listed in `skip_tests` is reported as skipped, and neither its body nor its `setUp` runs, so a test that would hang in either is safe.

### Expected failure absorbs a failing test

A failing test listed in `expected_failures` is reported as an expected failure and the run succeeds, for sync and async tests alike.

### Passing expected failure fails the run

A passing test listed in `expected_failures` is reported as an unexpected success after its body really ran. This catches an async test whose coroutine is never awaited.

### Skip wins over expected failure

A test listed in both `skip_tests` and `expected_failures` is skipped.

### Marking does not leak into the source classes

After a call that marks tests, a second call without lists yields unmarked tests. This proves the marks went onto wrappers and not onto function objects shared with CPython's classes.

### Unknown test ID warns

An ID that matches no test, or names an unknown group, produces one warning attributed to the caller's file that lists exactly the unmatched IDs.

### IDs in skipped groups do not warn

IDs belonging to a group named in `skip_groups` produce no warning, whether or not such a test exists.

### Importing the package does not import the tests

A fresh interpreter that imports `asyncio_tests` has not imported `test.test_asyncio`, see [[adapter#Groups]].

## Real groups

The registered groups are run against CPython's real test classes with a trivial subclass of the stock loop, where every test must pass unless CPython itself says the stock loop of that version cannot.

### Stock loop passes every group

Every test of every registered group passes on [[tests/test_stock_loop.py#StockLoop]], a trivial subclass of the platform's stock loop. A failure here is a bug in this package, never in a loop.

The stock loop is the selector loop, or the proactor loop on Windows. That is what `asyncio.EventLoop` stands for, and the self-tests spell it out because Python 3.12 does not have that name.

One test is expected to fail: before Python 3.15 the stock selector loop has the bug that the backported `test_gh140947` tests for, see [[adapter#Backports#The server_context copy]]. [[tests/test_stock_loop.py#EXPECTED_FAILURES]] lists it as an expected failure, so the run fails if the test ever passes there. Windows is left out because the proactor loop does not have the bug: the test passes there on Python 3.14.

On Windows the stock loop is the proactor loop, which has no `add_reader()` before Python 3.16. There [[tests/test_stock_loop.py#UNSUPPORTED]] declares `add_reader` as an [[adapter#Unsupported capabilities|unsupported capability]], the way a third-party loop would. That makes the stock loop on Windows the check that the capability's list is complete.

The declaration is made when the stock loop inherits `add_reader()` from `asyncio.AbstractEventLoop`, where it raises `NotImplementedError`. From Python 3.16 on nothing is declared, and the tests that need `add_reader()` run on Windows as well.

### Every test runs on the factory's loops

While a test of a registered group runs, at least one event loop is created, and every loop created is the factory's.

A group whose tests create a stock loop of their own passes on the stock loop whatever the factory returns, so passing alone would not show that the group tests the caller's loop. [[tests/test_stock_loop.py#OnlyFactoryLoops]] is mixed into every generated class and records the type of each loop created during a test, by wrapping `asyncio.BaseEventLoop.__init__` for the duration of that test.

A test that is skipped before its `setUp` finished is not checked.

### The stock loops are checked for leftover file descriptors

[[tests/test_stock_loop.py#no_fd_registrations]] is passed to the entry point, so the `reader_writer` tests check the stock loop the way CPython's own test classes do, see [[adapter#Overrides#The check for leftover file descriptors]].

On the selector loop only the loop's self-pipe may be left in `loop._selector`. On the proactor loop `loop._fd_polls` must be empty. Two tests of the group wait on this check and fail without it.

### The interpreter's class is used where it has one

Every group that has a [[adapter#Backports|copy]] is listed in [[tests/test_stock_loop.py#NATIVE_FROM]] with the first Python version whose `test.test_asyncio` has its class. From that version on the group must resolve to the interpreter's class and not to the copy.

This is what notices such a class being renamed in CPython, which the copy would otherwise hide. A build of CPython `main` reports the version of the last alpha, so a class added after that alpha is not checked until the next one.

### The replaced test is the package's

In both `server_context` groups `test_gh140947` is the method of [[src/asyncio_tests/_fixtures.py#ServerContextIsReading]], whether the rest of the class comes from the interpreter or from the copy. On a stock loop both versions pass, so passing alone would not show which one ran.

### Every capability test exists

Every test ID in the capability table names a registered group and a test that exists in it, and every group name in the table is registered. This is what notices such a test being renamed or removed in CPython.

### Every group resolves and has tests

Each registered group resolves on its own and contains at least one test. This is what notices a class being renamed or emptied in CPython.

## Code quality

[[tests/test_cqa.py#CQATests]] runs development tools on the repository. Each test skips itself when its tool is not installed, so a tool added later brings its own condition.

The tools are [[project#Development environment|development dependencies]] only, which CI installs. [[tests/test_cqa.py#CQATests#run_tool]] runs a tool as `python -m <tool>` with the interpreter that runs the tests, so the checks use the tools installed in the same environment. Ruff runs with the settings of [[ruff.toml]].

### The code is formatted

`ruff format --check` finds nothing to reformat. On failure the message shows the diff that `ruff format` would apply.

### The code passes the linter

`ruff check` reports no violation of the rules that [[ruff.toml]] selects.
