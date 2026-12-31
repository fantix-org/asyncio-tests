# Adapter

Turns a loop factory into `unittest.TestCase` classes built from the loop-independent asyncio tests that ship with the running interpreter, and from [[adapter#Backports|copies]] of those it lacks. Everything is reached through one function.

## Entry point

[[src/asyncio_tests/_cases.py#make_test_cases]] takes a loop factory and returns a dict mapping class names to test classes, one class per [[adapter#Groups|group]].

A loop implementation's whole integration is a test module that does `globals().update(make_test_cases(my_factory, prefix='My', ...))`. [[tests/test_stock_loop.py]] builds its classes this way.

- The loop factory is a no-argument callable returning a new loop, the same concept as in `asyncio.run(loop_factory=...)` and `asyncio.Runner`.
- The function returns classes instead of implementing the `load_tests` protocol, because pytest ignores `load_tests` while both unittest and pytest collect `TestCase` subclasses found in a module's namespace.
- CPython's test modules are imported inside the call, so whatever importing them raises reaches the caller: `ImportError` on an interpreter [[project#Development environment#Where the test package is available|without the test package]], and `unittest.SkipTest` on a platform without working sockets. unittest discovery and pytest both report a module that raises `SkipTest` while being imported as skipped.

Checked with unittest and pytest 9.2.0 on Python 3.15.3: both collect and run the same tests, and both report expected failures, unexpected successes, skips and the unknown-ID warning.

## Groups

A group is a named set of tests backed by one class in `test.test_asyncio`. The group names are the package's own stable identifiers; the classes behind them may differ between Python versions.

[[src/asyncio_tests/_groups.py#GROUPS]] maps each group name to a [[src/asyncio_tests/_groups.py#Group]], which names three kinds of classes as `module:qualname` strings: the class whose tests make up the group, the bases that class needs below it, and the [[adapter#Overrides|overrides]] that go ahead of it. A fourth string may point to a [[adapter#Backports|copy]] of the first class. [[src/asyncio_tests/_groups.py#resolve]] turns the strings into objects, and only the entry point calls it. Importing `asyncio_tests` therefore never imports `test.test_asyncio`, so a module can import the package on any interpreter and fail or skip only where it builds the classes.

Only the first class contributes tests. `SubprocessTestsMixin` has no `setUp` and CPython only ever combines it with `EventLoopTestsMixin`, so the `subprocess_protocol` group takes the latter as a base for its fixtures. The tests that come with it belong to `events`; the generated class sets each of them to `None`, which makes unittest and pytest pass over them. `ReaderWriterTestsMixin` has no `setUp` either, and `reader_writer` is built the same way.

Thirteen groups are registered. They hold 255 tests on both 3.14.11 and 3.15.3: `events` (73), `subprocess_protocol` (14), `reader_writer` (25), `sock` (15), `sendfile` (23), `buffered_proto` (1), `start_server` (1), `start_tls` (15), `ssl` (24), `server_context` (6), `server_context_ssl` (6), `subprocess` (40) and `locks` (12).

Older versions of CPython have fewer tests in six of the groups:

| Group | 3.11.18 | 3.12.16 | 3.13.18 | 3.14.11 and 3.15.3 |
|---|---|---|---|---|
| `events` | 60 | 61 | 68 | 73 |
| `sock` | 14 | 14 | 15 | 15 |
| `sendfile` | 20 | 20 | 22 | 23 |
| `start_tls` | 11 | 11 | 11 | 15 |
| `ssl` | 22 | 23 | 23 | 24 |
| `subprocess` | 29 | 34 | 39 | 40 |
| All thirteen groups | 221 | 228 | 243 | 255 |

Python 3.11 to 3.15 are verified on Linux, macOS and Windows. The registry is the same on every Python version and contains no version numbers. A group whose class an interpreter lacks is filled by a [[adapter#Backports|backport]].

CPython `main`, which becomes Python 3.16, had 267 tests in the thirteen groups on 2026-12-30. They pass on the stock selector loop on Linux and macOS.

## Backports

A group can have a copy of its test class in this package, for interpreters whose `test.test_asyncio` does not have that class. The interpreter's own class always wins over the copy.

[[src/asyncio_tests/_groups.py#resolve_tests]] falls back to the copy in two cases: the module that contains the class does not exist, or the module exists and does not have the class. An interpreter [[project#Development environment#Where the test package is available|without the test package]] stays an error. So does a missing module or class of a group that has no copy.

For a class that is missing from a module it has imported, [[src/asyncio_tests/_groups.py#resolve]] raises [[src/asyncio_tests/_groups.py#_NoSuchClass]], its own subclass of `AttributeError`. An `AttributeError` raised while a test module is being imported is not that exception, so it is not taken for a missing class.

A class that CPython renames looks like a class that is missing. For a group with a copy the rename therefore raises nothing, and [[self-tests#Real groups#The interpreter's class is used where it has one]] is what notices it.

The copies live in [[src/asyncio_tests/_backports]]. Each is CPython's file, or one class of it, under a header that gives the source commit and every change made to it, and stays under CPython's licence, see [[project#Licence]]. They import `test.test_asyncio` at the top, so nothing imports them before test cases are built.

### The server_context copy

[[src/asyncio_tests/_backports/server_context.py]] is `test_server_context.py` from CPython `main`. It backs `server_context` and `server_context_ssl` on Python 3.11 to 3.14, where the module does not exist.

CPython added the module in 3.15 together with a fix to its loops (gh-140947): protocol callbacks that follow `transport.resume_reading()` ran in the context of the task that called it. The maintainers kept the fix out of 3.14 and 3.13 as too large a behaviour change.

- Five of the six tests check behaviour that older stock loops already have. They pass on the stock loops of 3.11 to 3.14.
- `test_gh140947` is the regression test for the fix. Without SSL it fails on the stock selector loop before 3.15. A third-party loop can pass it on those versions, because the bug is in the stock loops and not in the rest of asyncio. A third-party loop that fails it on Python 3.14 behaves like the stock loop of 3.14 and unlike the stock loop of 3.15.
- The copy calls `asyncio.run()` with a loop factory, which `asyncio.run()` does not take on Python 3.11. Both groups therefore use the fixture of [[adapter#Overrides#Tests that call asyncio.run]].

The copy is unchanged from CPython `main` at commit `df5b8df6b12`. That is the commit of [pull request 165077](https://github.com/python/cpython/pull/165077), which made `test_gh140947` wait with the public `transport.is_reading()` instead of reading private transport attributes.

### The reader_writer copy

[[src/asyncio_tests/_backports/reader_writer.py]] is the class `ReaderWriterTestsMixin` from `test_events.py` of CPython `main`, with the five imports it uses. It backs `reader_writer` on every Python before 3.16.0a4.

CPython added the class on 2026-12-21 together with `add_reader()` and `add_writer()` for the proactor loop (gh-81554). Only the class is copied, because the rest of `test_events.py` is more than 3000 lines of other tests, most of them for the stock loops.

- The 25 tests check behaviour that the selector loop has had all along. They pass on the stock selector loop of Python 3.11 to 3.15.
- The proactor loop has no `add_reader()` before Python 3.16, so on Windows the whole group is skipped there as an [[adapter#Unsupported capabilities|unsupported capability]].
- `test_cancelled_reader_handle_is_removed` and `test_cancelled_writer_handle_is_removed` call the private `loop._add_reader()` and `loop._add_writer()`. Only the stock loops have these methods, so no other loop can pass the two tests, with the copy or with the interpreter's class.
- 15 of the tests call a check that only works on the stock selector loop, see [[adapter#Overrides#The check for leftover file descriptors]].

The copy is the class as it is in CPython `main` at commit `1551d53b490`, unchanged since commit `fb189128740` introduced it.

## Loop seams

Every generated class supplies the loop in all three ways CPython's shared tests ask for one, so a caller never needs to know which one a group uses.

The class defines `create_event_loop()` and `new_loop()` methods and a `loop_factory` class attribute, all backed by the caller's loop factory. Which test classes use which spelling is listed in [[plan#Background#How the tests obtain a loop]]. The attribute is a `staticmethod`, because `IsolatedAsyncioTestCase` reads it from the instance and a plain function would be bound as a method.

### IsolatedAsyncioTestCase without loop_factory

Before Python 3.13 `IsolatedAsyncioTestCase` ignores a `loop_factory` attribute: it creates its `asyncio.Runner` without a loop factory, so a class based on it runs on a stock loop. The package replaces the method that creates the runner.

On such an interpreter, a generated class based on `IsolatedAsyncioTestCase` gets [[src/asyncio_tests/_cases.py#_setup_asyncio_runner]] as its `_setupAsyncioRunner()`. It is that method as Python 3.13 has it, which passes `loop_factory` to the runner.

- The condition is whether `IsolatedAsyncioTestCase` has a `loop_factory` attribute, not a version number. Apart from [[adapter#Backports]], the package looks at the interpreter in two places: here and in [[adapter#Overrides#Tests that call asyncio.run]].
- `_setupAsyncioRunner()` is private to unittest. Only Python 3.11 and 3.12 lack the attribute, the method is the same in both, and both only receive security fixes.
- It works the same under unittest and pytest, checked with pytest 9.2.0 on Python 3.12.16.

An event loop policy that returns the factory's loops was tried as well and dropped. It recurses when the caller's factory itself calls `asyncio.new_event_loop()`. It also sends every hard-coded `asyncio.new_event_loop()` in a test to the factory, so [[self-tests#Real groups#Every test runs on the factory's loops]] could no longer find those tests.

## Overrides

Corrections for the places where CPython's shared test classes cannot run on a foreign loop as they are. CPython's tests are never edited; a group lists mixins from [[src/asyncio_tests/_fixtures.py]] that go ahead of the CPython classes.

Whether an override is complete is checked by [[self-tests#Real groups#Every test runs on the factory's loops]], not by the tests passing: on a stock loop they pass without any override.

### Closing a loop that is not a BaseEventLoop

`test_asyncio.utils.TestCase.close_loop()` reads `loop._default_executor`, so the cleanup of every test raises `AttributeError` for a loop that is not a `BaseEventLoop`. [[src/asyncio_tests/_fixtures.py#CloseLoop]] replaces it in every group built on that class.

A stock loop is passed on to CPython's method, so that it is closed exactly as in CPython's own runs. Any other loop gets the same steps through public API: `shutdown_default_executor()` unless the loop is closed already, then `close()`. CPython's method has one more branch, for a closed loop that still holds an executor, which has no public equivalent.

The stock-loop self-tests cannot show this problem. It was seen once with a hand-made loop that forwards every public attribute to a stock loop without being a `BaseEventLoop`: all 15 `sock` tests failed in cleanup without the override and passed with it.

### Groups that leave the loop to their subclasses

`SubprocessMixin` in `test_subprocess` has no `setUp`. Each of CPython's concrete classes adds one that creates a hard-coded loop, and [[src/asyncio_tests/_fixtures.py#LoopSetUp]] adds the same one with the `new_loop()` seam for the `subprocess` group.

CPython's Unix classes also add two tests about the child watcher of the stock loop. They are not part of the mixin and so not part of the group.

### A hard-coded loop in setUp

`TestSSL.setUp()` calls `asyncio.new_event_loop()` although the class has a `new_loop()` method. [[src/asyncio_tests/_fixtures.py#SslSetUp]] replaces it for the `ssl` group with a copy that calls `new_loop()`.

The copy starts its `super()` chain after `TestSSL`, so the original does not run. Redirecting `asyncio.new_event_loop` while the original runs would need no copy, but it recurses when the caller's factory itself calls `asyncio.new_event_loop()`.

### Tests that call asyncio.run

Three `subprocess` tests on Python 3.15 run their body with `asyncio.run(main())`. Without a loop factory that creates a stock loop, so they would never touch the loop under test.

[[src/asyncio_tests/_fixtures.py#AsyncioRunFactory]] replaces `asyncio.run` with a version whose `loop_factory` defaults to the caller's, from `setUp` until the cleanups, for every test of the group. It does not name the three tests, so it also covers such a test added in another Python version.

On Python 3.11 `asyncio.run()` has no `loop_factory` parameter. There the fixture uses [[src/asyncio_tests/_fixtures.py#_run]] in its place, which does what `asyncio.run()` does from 3.12 on. It is built on `asyncio.Runner`, which takes a loop factory on 3.11 as well. The condition is whether `asyncio.run()` has the parameter, not a version number.

The two `server_context` groups use the fixture too. Their class runs every test through `asyncio.run(coro, loop_factory=self.loop_factory)`, which raises `TypeError` on Python 3.11 without it.

### Skips of the concrete classes

CPython skips its concrete start-TLS classes with a decorator when the interpreter has no `ssl` module. A class built from `BaseStartTLS` does not inherit that, so [[src/asyncio_tests/_fixtures.py#NeedsSsl]] skips the tests of `start_tls` in `setUp`.

The `ssl` group needs no such override: `TestSSL` carries the decorator itself, and unittest's skip marker is inherited by subclasses. Tests that the concrete classes skip for a loop without some optional method are handled as [[adapter#Unsupported capabilities]].

### A test that reads private transport attributes

`test_gh140947` as shipped in Python 3.15 waits for the transport to pause by reading `transport._paused`, or `transport._ssl_protocol._app_reading_paused` over SSL. A transport that is not a stock one has neither.

CPython `main` no longer does this, but Python 3.15.3 still does.

[[src/asyncio_tests/_fixtures.py#ServerContextIsReading]] replaces the test in both `server_context` groups with the version of [[adapter#Backports#The server_context copy]], which asks the public `transport.is_reading()`. The three stock transports answer that from the same private attributes, so nothing changes for them.

This is the only test of the interpreter that the package replaces with its own copy. Python releases that are already published will always contain the old test, so the replacement stays while the package supports those releases.

### The check for leftover file descriptors

`ReaderWriterTestsMixin.assertNoFdRegistrations()` reads `loop._selector` and `loop._ssock`, which only the stock selector loop has. 15 of the 25 `reader_writer` tests call it. [[src/asyncio_tests/_fixtures.py#NoFdRegistrations]] replaces it.

The replacement calls the function that the caller passed to the entry point as `no_fd_registrations`, with the loop of the test. The function raises `AssertionError` when a file descriptor is still registered with the loop for reading or writing. Without a function nothing is checked.

- asyncio has no public way to list the file descriptors a loop watches, so the package cannot make this check for a loop it does not know.
- The package does not make it for the stock loops either. CPython's test class for the proactor loop replaces the method with one that reads `loop._fd_polls`, which a class built from the mixin does not inherit. The self-tests pass a function for both stock loops, see [[self-tests#Real groups#The stock loops are checked for leftover file descriptors]].
- `test_cancelled_reader_handle_is_removed` and `test_cancelled_writer_handle_is_removed` call the check in a loop to wait until a registration is gone. Without a function they do not wait, and they fail on the stock selector loop of Python 3.11, 3.15 and `main`.
- The override is used on every Python version, also where the interpreter has the class. It would hide a check in CPython's mixin that works on any loop, so it has to be removed when CPython gets one.

### The SSL variant of server_context

CPython runs the `ServerContextvarsTestCase` tests twice, the second time in a subclass whose `setUp` creates a server and a client SSL context. The second run is the group `server_context_ssl`.

[[src/asyncio_tests/_fixtures.py#ServerSslContexts]] does what that subclass does. It is a group of its own because a group is one class, and both runs have the same test names.

## Generated classes

Each class is named after its group, and belongs to the module that called the entry point.

The name is the caller's prefix, the group name in CamelCase, and `Tests`: group `buffered_proto` with prefix `My` becomes `MyBufferedProtoTests`.

`__module__` is set to the calling module, found from the caller's frame the way `collections.namedtuple` does it. Test runners build test IDs from it, so without it a reported ID such as `test_my_loop.MySockTests.test_sock_accept` could not be passed back to `python -m unittest` to rerun the test. The entry point must therefore be called directly from the module that holds the classes.

## Unsupported capabilities

A caller names the optional capabilities its loop does not have, and the tests that need them are skipped. No caller has to find out which tests those are.

asyncio lets a loop leave some methods unimplemented, and before Python 3.16 its own proactor loop has no `add_reader()` and `add_writer()`. CPython expresses that in its concrete test classes, which a class built from the shared mixin does not inherit: `ProactorEventLoopTests` overrides the tests that need those methods with skips. [[src/asyncio_tests/_capabilities.py#CAPABILITIES]] carries the same knowledge, keyed by capability, and `make_test_cases(..., unsupported=['add_reader'])` applies it.

An entry of the table is a test ID, or the name of a group when no test of that group can pass without the capability.

- The key is the capability and not the platform. On Windows CPython runs the same tests against its selector loop without skipping them, so skipping by platform would hold a loop that does have the capability to a weaker contract than CPython's own.
- Nothing is skipped by default. A loop that declares nothing is held to everything the shared tests check.
- The tests are skipped, as CPython skips them, and not expected to fail. A declaration that is no longer needed therefore goes unnoticed.
- A capability is named after the first loop method of its family: `add_reader` stands for `add_reader()`, `add_writer()` and their `remove_*()` counterparts. It is the only capability so far. Three `events` tests and the whole `reader_writer` group need it.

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
