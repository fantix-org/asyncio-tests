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

### Fixture bases contribute no tests

A group built on a class without a `setUp` of its own, with a second class below it for the fixtures, has only the tests of the first. An ID naming a test of the second class matches nothing.

### Overrides come before the tests class

A group whose class hard-codes its loop in `setUp` runs on the factory's loop when it lists an override that replaces that `setUp`.

### Tests are skipped without the ssl module

On an interpreter where `import ssl` fails, [[src/asyncio_tests/_fixtures.py#NeedsSsl]] skips a test before the rest of its `setUp` runs. Where the module exists it changes nothing.

### Any loop can be closed

[[src/asyncio_tests/_fixtures.py#CloseLoop]] closes a loop that is not a `BaseEventLoop` through public API only, shutting down its default executor first unless the loop is closed already. A stock loop is handed to CPython's own method instead.

### Proactor loops are checked their own way

[[src/asyncio_tests/_fixtures.py#ProactorFdRegistrations]] checks a proactor loop's own registrations and fails when one is left. For any other loop it calls the check of the class below it.

### Classes are named and placed for the caller

Generated classes are `TestCase` subclasses named from the prefix and the group, and their `__module__` is the module that called the entry point.

### Skipped groups are left out

A group named in `skip_groups` produces no class.

### Groups of other Python versions are left out

A group that only exists from a later Python version on produces no class and is never resolved. Naming it in `skip_groups` is accepted, and an ID in it warns like any ID that matches no test. See [[versions#Groups by version]].

### Unknown group is an error

A group name in `skip_groups` that is not registered raises `ValueError` naming it.

### Unsupported capability skips its tests

Declaring a capability unsupported skips the tests that need it, with a reason naming the capability, even when one is also listed as an expected failure. A table entry for a test that does not exist produces no warning.

### A capability can cover a whole group

A capability entry that is a group name skips every test of that group, with the same reason, and leaves the other groups alone.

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

The registered groups are run against CPython's real test classes with a trivial subclass of the stock loop, where every test must pass.

### Stock loop passes every group

Every test of every registered group passes on a trivial subclass of `asyncio.EventLoop`. A failure here is a bug in this package, never in a loop.

On Windows the stock loop is the proactor loop, so before Python 3.16 [[tests/test_stock_loop.py#UNSUPPORTED]] declares `add_reader` as an [[adapter#Unsupported capabilities|unsupported capability]] there, the way a third-party loop would. That makes the stock loop on Windows the check that the capability's test list is complete.

### Every test runs on the factory's loops

While a test of a registered group runs, at least one event loop is created, and every loop created is the factory's.

A group whose tests create a stock loop of their own passes on the stock loop whatever the factory returns, so passing alone would not show that the group tests the caller's loop. [[tests/test_stock_loop.py#OnlyFactoryLoops]] is mixed into every generated class and records the type of each loop created during a test, by wrapping `asyncio.BaseEventLoop.__init__` for the duration of that test.

A test that is skipped before its `setUp` finished is not checked.

### Every capability test exists

Every entry in the capability table names a registered group, and an entry that is a test ID names a test that exists in it. This is what notices such a test being renamed or removed in CPython.

An ID in a group that the running Python version does not have is not looked up.

### Every group resolves and has tests

Each group that the running Python version has resolves on its own and contains at least one test. This is what notices a class being renamed or emptied in CPython.
