# Adapter

Turns a loop factory into `unittest.TestCase` classes built from the loop-independent asyncio tests that ship with the running interpreter. Everything is reached through one function.

## Entry point

[[src/asyncio_tests/_cases.py#make_test_cases]] takes a loop factory and returns a dict mapping class names to test classes, one class per [[adapter#Groups|group]].

A loop implementation's whole integration is a test module that does `globals().update(make_test_cases(my_factory, prefix='My', ...))`. [[tests/test_stock_loop.py]] builds its classes this way.

- The loop factory is a no-argument callable returning a new loop, the same concept as in `asyncio.run(loop_factory=...)` and `asyncio.Runner`.
- The function returns classes instead of implementing the `load_tests` protocol, because pytest ignores `load_tests` while both unittest and pytest collect `TestCase` subclasses found in a module's namespace.
- CPython's test modules are imported inside the call, so whatever importing them raises reaches the caller: `ImportError` on an interpreter [[project#Development environment#Where the test package is available|without the test package]], and `unittest.SkipTest` on a platform without working sockets. unittest discovery and pytest both report a module that raises `SkipTest` while being imported as skipped.

Checked with unittest and pytest 9.2.0 on Python 3.15.3: both collect and run the same tests, and both report expected failures, unexpected successes, skips and the unknown-ID warning.

## Groups

A group is a named set of tests backed by one class in `test.test_asyncio`. The group names are the package's own stable identifiers; the classes behind them may differ between Python versions.

[[src/asyncio_tests/_groups.py#GROUPS]] maps each group name to the base classes of the generated test case, written as `module:qualname` strings. [[src/asyncio_tests/_groups.py#resolve]] turns them into objects, and only the entry point calls it. Importing `asyncio_tests` therefore never imports `test.test_asyncio`, so a module can import the package on any interpreter and fail or skip only where it builds the classes.

Eight groups are registered, verified on Python 3.15 only, on Linux, macOS and Windows. They hold 146 tests on 3.15.3: `events` (73), `sock` (15), `sendfile` (23), `buffered_proto` (1), `start_server` (1), `start_tls` (15), `server_context` (6) and `locks` (12). The registry does not vary by Python version yet.

## Loop seams

Every generated class supplies the loop in all three ways CPython's shared tests ask for one, so a caller never needs to know which one a group uses.

The class defines `create_event_loop()` and `new_loop()` methods and a `loop_factory` class attribute, all backed by the caller's loop factory. Which test classes use which spelling is listed in [[plan#Background#How the tests obtain a loop]]. The attribute is a `staticmethod`, because `IsolatedAsyncioTestCase` reads it from the instance and a plain function would be bound as a method.

## Generated classes

Each class is named after its group, and belongs to the module that called the entry point.

The name is the caller's prefix, the group name in CamelCase, and `Tests`: group `buffered_proto` with prefix `My` becomes `MyBufferedProtoTests`.

`__module__` is set to the calling module, found from the caller's frame the way `collections.namedtuple` does it. Test runners build test IDs from it, so without it a reported ID such as `test_my_loop.MySockTests.test_sock_accept` could not be passed back to `python -m unittest` to rerun the test. The entry point must therefore be called directly from the module that holds the classes.

## Unsupported capabilities

A caller names the optional capabilities its loop does not have, and the tests that need them are skipped. No caller has to find out which tests those are.

asyncio lets a loop leave some methods unimplemented, and its own proactor loop has no `add_reader()` and `add_writer()`. CPython expresses that in its concrete test classes, which a class built from the shared mixin does not inherit: `ProactorEventLoopTests` overrides the tests that need those methods with skips. [[src/asyncio_tests/_capabilities.py#CAPABILITIES]] carries the same knowledge, keyed by capability, and `make_test_cases(..., unsupported=['add_reader'])` applies it.

- The key is the capability and not the platform. On Windows CPython runs the same tests against its selector loop without skipping them, so skipping by platform would hold a loop that does have the capability to a weaker contract than CPython's own.
- Nothing is skipped by default. A loop that declares nothing is held to everything the shared tests check.
- The tests are skipped, as CPython skips them, and not expected to fail. A declaration that is no longer needed therefore goes unnoticed.
- A capability is named after the first loop method of its family: `add_reader` stands for `add_reader()`, `add_writer()` and their `remove_*()` counterparts. It is the only capability so far, with the three `events` tests that need it on Python 3.15.

Tests that skip themselves by checking `isinstance(self.loop, asyncio.ProactorEventLoop)`, such as `test_sock_accept_racing`, are not covered: a third-party loop is not an instance, so it runs them.

## Expected failures and skips

A caller lists the tests its loop cannot pass by ID, written `group.test_name`, in one of two lists.

- `expected_failures` wraps each test in `unittest.expectedFailure`. When the loop is fixed the test shows up as an unexpected success, which fails the run and forces the list to shrink.
- `skip_tests` is for tests that hang, which cannot be expected failures. A skipped test does not run its `setUp` either.
- A test in both lists is skipped. This lets a caller combine a list of expected failures shared by all Python versions with a list of tests that hang on one of them.
- A test that needs an [[adapter#Unsupported capabilities|unsupported capability]] is skipped as well, even when it is listed as an expected failure.

The test functions belong to CPython's classes and are shared with them, so [[src/asyncio_tests/_cases.py#_expected_failure]] and [[src/asyncio_tests/_cases.py#_skipped]] mark a wrapper and never the function itself. An async test gets an async wrapper: `IsolatedAsyncioTestCase` awaits a test only when `inspect.iscoroutinefunction` recognises it, and otherwise the coroutine is dropped and the test counts as passed.

## Unknown names

An unknown test ID is a warning, while an unknown group or capability name is an error.

The set of tests differs between Python versions and callers share one list across versions, so an ID that matches no test only produces a `UserWarning` attributed to the caller's line. IDs that belong to a group named in `skip_groups` are not reported. A group name in `skip_groups` that is not registered raises `ValueError`, and so does a name in `unsupported` that is not a known capability, because these names are stable and a wrong one is a mistake.
