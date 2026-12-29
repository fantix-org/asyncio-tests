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

A group is a named set of tests backed by one class in `test.test_asyncio`. The group names are the package's own stable identifiers; the classes behind them may differ between Python versions, see [[versions]].

[[src/asyncio_tests/_groups.py#GROUPS]] maps each group name to a [[src/asyncio_tests/_groups.py#Group]], which names three kinds of classes as `module:qualname` strings: the class whose tests make up the group, the bases that class needs below it, and the [[adapter#Overrides|overrides]] that go ahead of it. [[src/asyncio_tests/_groups.py#resolve]] turns the strings into objects, and only the entry point calls it. Importing `asyncio_tests` therefore never imports `test.test_asyncio`, so a module can import the package on any interpreter and fail or skip only where it builds the classes.

Only the first class contributes tests. `SubprocessTestsMixin` and `ReaderWriterTestsMixin` have no `setUp` and CPython only ever combines them with `EventLoopTestsMixin`, so the `subprocess_protocol` and `reader_writer` groups take the latter as a base for its fixtures. The tests that come with it belong to `events`; the generated class sets each of them to `None`, which makes unittest and pytest pass over them.

Thirteen groups are registered: `events`, `reader_writer`, `subprocess_protocol`, `sock`, `sendfile`, `buffered_proto`, `start_server`, `start_tls`, `ssl`, `server_context`, `server_context_ssl`, `subprocess` and `locks`. Which of them a Python version has, and how many tests each holds, is in [[versions#Verified versions]].

## Loop seams

Every generated class supplies the loop in all three ways CPython's shared tests ask for one, so a caller never needs to know which one a group uses.

The class defines `create_event_loop()` and `new_loop()` methods and a `loop_factory` class attribute, all backed by the caller's loop factory. Which test classes use which spelling is listed in [[plan#Background#How the tests obtain a loop]]. The attribute is a `staticmethod`, because `IsolatedAsyncioTestCase` reads it from the instance and a plain function would be bound as a method.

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

### What the concrete classes add

CPython's concrete test classes carry knowledge about the stock loops that a class built from the shared mixin does not inherit. Where that is more than skipped tests, an override carries it.

- CPython skips its concrete start-TLS classes with a decorator when the interpreter has no `ssl` module. [[src/asyncio_tests/_fixtures.py#NeedsSsl]] skips the tests of `start_tls` in `setUp` instead. The `ssl` group needs no such override: `TestSSL` carries the decorator itself, and unittest's skip marker is inherited by subclasses.
- CPython's concrete class for the proactor loop replaces `assertNoFdRegistrations()` of `ReaderWriterTestsMixin`, which looks at a selector. [[src/asyncio_tests/_fixtures.py#ProactorFdRegistrations]] does the same for a loop that is a proactor loop, and leaves the check alone for any other loop.

Tests that the concrete classes skip for a loop without some optional method are handled as [[adapter#Unsupported capabilities]].

### The SSL variant of server_context

CPython runs the `ServerContextvarsTestCase` tests twice, the second time in a subclass whose `setUp` creates a server and a client SSL context. The second run is the group `server_context_ssl`.

[[src/asyncio_tests/_fixtures.py#ServerSslContexts]] does what that subclass does. It is a group of its own because a group is one class, and both runs have the same test names.

## Generated classes

Each class is named after its group, and belongs to the module that called the entry point.

The name is the caller's prefix, the group name in CamelCase, and `Tests`: group `buffered_proto` with prefix `My` becomes `MyBufferedProtoTests`.

`__module__` is set to the calling module, found from the caller's frame the way `collections.namedtuple` does it. Test runners build test IDs from it, so without it a reported ID such as `test_my_loop.MySockTests.test_sock_accept` could not be passed back to `python -m unittest` to rerun the test. The entry point must therefore be called directly from the module that holds the classes.

## Unsupported capabilities

A caller names the optional capabilities its loop does not have, and the tests that need them are skipped. No caller has to find out which tests those are.

asyncio lets a loop leave some methods unimplemented, and before Python 3.16 its own proactor loop has no `add_reader()` and `add_writer()`. CPython expresses that in its concrete test classes, which a class built from the shared mixin does not inherit: before Python 3.16 `ProactorEventLoopTests` overrides the tests that need those methods with skips. [[src/asyncio_tests/_capabilities.py#CAPABILITIES]] carries the same knowledge, keyed by capability, and `make_test_cases(..., unsupported=['add_reader'])` applies it.

- The key is the capability and not the platform. On Windows CPython runs the same tests against its selector loop without skipping them, so skipping by platform would hold a loop that does have the capability to a weaker contract than CPython's own.
- Nothing is skipped by default. A loop that declares nothing is held to everything the shared tests check.
- The tests are skipped, as CPython skips them, and not expected to fail. A declaration that is no longer needed therefore goes unnoticed.
- A capability is named after the first loop method of its family: `add_reader` stands for `add_reader()`, `add_writer()` and their `remove_*()` counterparts. It is the only capability so far. Three `events` tests need it, and so does every test of `reader_writer`.
- An entry of the table is a test ID, or a group name that stands for every test of the group. An entry in a group that the running Python version lacks has no effect.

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
