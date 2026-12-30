# Plan

Temporary build plan for `asyncio-tests`: the goal, the facts it rests on, the design so far, and the ordered steps. It is deleted once the project has taken shape; lasting design knowledge moves into the other `lat.md/` files.

This file is a deliberate, owner-requested exception to the rule that `lat.md/` describes only implemented state.

## How to use this plan

Rules for any agent picking this project up. Read this section before doing anything else.

- Work on one step from [[plan#Steps]] at a time, in order, unless the owner says otherwise. A step is finished only when its "Done when" list holds.
- After finishing a step: mark it done in its own section, record what turned out differently from the plan, and correct any later step that the new knowledge invalidates.
- Design knowledge that will outlive the plan goes into a permanent `lat.md/` file as soon as the code that implements it exists, and the plan then links to it instead of repeating it. The plan must shrink as the project grows.
- Statements in [[plan#Background]] were true for one CPython version on one date. Re-verify against the interpreter you are actually running before building on them, and fix the plan when they have drifted.
- Never copy a test into this repository that is not already merged in CPython `main`, and never edit a copied test to make it pass. See [[plan#Design#Backports]]. The owner made one exception, recorded in [[adapter#Backports#The server_context copy]]; do not add another without asking.
- Commit and push only when the owner asks. Do not publish to PyPI, or open issues and pull requests anywhere; those are the owner's actions.
- Items in [[plan#Open decisions]] belong to the owner. Do not settle them by picking a default; a step blocked by one stops there and reports.

## Goal

Let any asyncio event loop implementation run CPython's own asyncio tests against itself, on every supported Python version, by passing a loop factory to one function.

The package is called `asyncio-tests` on PyPI and `asyncio_tests` on import. It does two things:

1. **Adapter.** Given a `loop_factory`, return `unittest.TestCase` classes built from the loop-independent tests that ship with the running interpreter in `test.test_asyncio`. The package hides the differences between Python versions: which test classes exist, what they are called, how each one obtains its loop, and which tests cannot pass on a foreign loop.
2. **Backports.** When a test is added to CPython `main`, older interpreters do not have it. The package carries a copy for those versions, the way `typing_extensions` carries newer typing features.

The first consumer is uvloop, which today maintains its own duplicate of many of these tests. Nothing in the package may be specific to uvloop.

### Why this lives outside CPython

A helper inside CPython was considered and dropped. Nothing in CPython would call it, and it could only exist from 3.16 on, while loop implementations support much older versions.

CPython's part has two halves. One makes its shared tests loop-independent: every test class should let the loop be overridden, and shared tests should stop touching private attributes of the stock loops. The other adds loop-independent tests where CPython only tests its stock implementation, see [[plan#Background#What the shared tests leave out]].

Both are tracked separately by the owner, and neither is a prerequisite for a step here. The second one bounds what the package can cover. Older Python versions will never receive either; overrides and backports are how this package fills that gap.

## Background

Facts about CPython's asyncio tests that the design depends on. Unless stated otherwise they were read from CPython `main` at commit `ec292f7b25d` (2026-12-27, 3.16.0a3+).

### How the tests obtain a loop

The shared test classes already have a seam for supplying the loop, but it is spelled three different ways.

| Spelling | Used by |
|---|---|
| `def create_event_loop(self)` | `test_events`, `test_sock_lowlevel`, `test_sendfile` |
| `def new_loop(self)` | `functional.py` (`FunctionalTestCaseMixin`), `test_buffered_proto`, `test_server`, `test_sslproto`, `test_ssl` |
| `loop_factory` class attribute | `test_server_context`, and everything based on `unittest.IsolatedAsyncioTestCase` |

Event loop policies were removed in 3.16, so a loop factory is the only way to plug in a loop there. `asyncio.EventLoop` and `IsolatedAsyncioTestCase.loop_factory` exist from 3.13 on and not on 3.11 and 3.12 (checked locally on 3.11.18, 3.12.16, 3.13.18 and 3.14.11).

### Test groups

The loop-independent tests fall into groups, each backed by one mixin class. The group names are this package's own stable identifiers.

Group A drives a real loop through public API with real sockets, pipes and subprocesses. [[adapter#Groups]] has the registered groups, the classes behind them and the test counts. One group is left out: `reader_writer`, see [[plan#Background#What Python 3.16 changes]]. Only the mixins are registered; tests of the same kind that CPython keeps elsewhere are listed in [[plan#Background#Tests outside the shared classes]].

The mixin names are old and stable: they were introduced between 2013 and 2018, and only one was ever renamed (`SendfileBase` to `SendfileTestsBase`, in the year it was introduced).

Group B tests asyncio's high-level library on top of a loop and is mostly based on `IsolatedAsyncioTestCase`: `test_locks`, `test_queues`, `test_timeouts`, `test_taskgroups`, `test_waitfor`, `test_staggered`, `test_threads`, `test_futures2`, `test_graph`, and `TestServer2` and `UnixServerCleanupTests` in `test_server.py`. On `main`, subclassing with a custom `loop_factory` was tried and works for `TimeoutTests` (40 tests), `BaseTestTaskGroup` (68), `LockTests` (13) and `AsyncioWaitForTest` (17). Two shapes need care: `TimeoutTests` is a concrete class with no mixin, and `TestEagerTaskTaskGroup.loop_factory` hard-codes `asyncio.EventLoop()`. `test_streams.StreamTests` (81 tests) hard-codes `asyncio.new_event_loop()` in `setUp`.

On 3.15.3 the counts are 35, 65, 12, 16 and 77, and `test_graph.CallStackTestBase` has 22. With `loop_factory` alone, 274 tests of group B outside `LockTests` ran on a stand-in loop and passed, see [[plan#Background#Tests outside the shared classes]] for the method. One of them, `ConditionTests.test_ambiguous_loops`, also creates a second loop with `asyncio.new_event_loop()`.

`test_eager_task_factory` belongs to group B as well. `EagerTaskFactoryLoopTests` (13 tests on 3.15.3) hard-codes `asyncio.new_event_loop()` in `setUp` and uses no private loop attribute; its concrete classes swap asyncio's task functions for the C or the Python ones. It was not tried with a custom loop.

More of group B hard-codes its loop the way `StreamTests` does, 21 tests on 3.15.3: `BaseTaskCountingTests` (3) in `test_eager_task_factory`; `RunCoroutineThreadsafeTests` (6), `SleepTests` (1), `BaseCurrentLoopTests` (3) and `CTask_Future_Tests` (1) in `test_tasks`; `TestFreeThreading` (6 of its 7, through `asyncio.run()` and `asyncio.Runner()`); and the one test of `test_context`.

Never in scope: tests of the stock loops' internals, built on mocks or on the virtual-time `TestLoop`. That covers `test_selector_events`, `test_proactor_events`, `test_base_events`, `test_tasks`, `test_runners`, and the transport parts of `test_unix_events`. The files are ruled out only roughly: some of their classes and single tests fit group A or B, see the group B classes of `test_tasks` above and [[plan#Background#Tests outside the shared classes]].

### Tests outside the shared classes

Some tests fit group A or B but sit in a concrete class of the stock loops, or in a file ruled out as a whole. An audit on Python 3.15.3 on macOS on 2026-12-29 found them; none is registered and no CPython mixin holds them.

The audit ran every test of `test.test_asyncio` with a trivial subclass of `asyncio.EventLoop` supplied through the three seams and through the loop policy, and recorded the type of every loop a test created. A test counts as a candidate when it created only supplied loops and passed. That shows where its loop comes from, not that a loop written from scratch can pass it. The Windows-only modules were not run.

Of 1431 distinct test functions, 224 are registered; they make 230 tests because two groups share six. The candidates beyond group B:

| Tests | Count | Where the loop comes from |
|---|---|---|
| `test_start_unix_server_1` in `test_server.SelectorStartServerTests` | 1 | `new_loop()`, but the test is defined in the concrete class |
| `test_unix_events.TestFunctional` | 2 | `asyncio.new_event_loop()` in `setUp` |
| `test_events.TestServer` | 1 | `asyncio.new_event_loop()` in the test |
| `test_base_events.RunningLoopTests` | 1 | `asyncio.new_event_loop()` in the test, twice |
| `test_events.UnixPipeObjectSupportTests` | 10 | `asyncio.SelectorEventLoop()` in `setUp` |
| `test_unix_events.SelectorEventLoopUnixSocketTests` | 17 | `asyncio.SelectorEventLoop()` in `setUp` |
| `test_base_events.BaseEventLoopWithSelectorTests` | 29 of 56 | `asyncio.SelectorEventLoop()` in `setUp` |
| `test_tasks.BaseTaskTests` | 38 of 137 | `asyncio.new_event_loop()` in the test, next to the virtual-time `TestLoop` that `setUp` creates |

All but the last row are group A. The three classes that name `asyncio.SelectorEventLoop` passed on the stand-in with that name replaced while `setUp` ran. The split of `BaseEventLoopWithSelectorTests` comes from a scan of the syntax tree for private attributes and `mock`, so confirm each test by reading it.

Three rows are part of a class: the two with "of", and `test_start_unix_server_1`, whose class inherits the test of `start_server`. A group is one whole class, see [[adapter#Groups]] and [[plan#Open decisions]].

### Known coupling to the stock loops

Places where shared tests assume a stock loop. The list comes from a regex scan of `main` and each entry must be confirmed by reading the code before it is relied on.

- **Test base.** `ReaderWriterTestsMixin.assertNoFdRegistrations` reads `loop._selector` and `loop._ssock` by default. `close_loop` was the other entry and is solved, see [[adapter#Overrides#Closing a loop that is not a BaseEventLoop]].
- **`test_events.py`.** `test_internal_fds`, `test_timeout_rounding` (replaces `loop._run_once`), `test_prompt_cancellation` (`loop._stop_serving`), `test_cancelled_reader_handle_is_removed` and its writer twin (`loop._add_reader`), `test_unclosed_pipe_transport` (asserts repr text), and one test that patches `asyncio.base_events.socket`.
- **Transport type assertions.** Five `assertIsInstance(tr, asyncio.Transport)` in `test_events.py` and one in `test_sock_lowlevel.py`. Whether a transport must subclass `asyncio.Transport` is not documented.
- **`test_sendfile.py`.** Five tests use `loop._sendfile_native`, `base_events`, or private transport attributes.
- **`test_subprocess.py`.** Five tests use `proc._stdout_buf`, `_transport`, `_wait`, or patch internal targets.
- **Others.** Three tests in `test_ssl.py`, one in `test_sslproto.py`, `test_start_server_1` in `test_server.py`, and seven in `test_streams.py`. `test_gh140947` in `test_server_context.py` was one and is solved, see [[adapter#Overrides#A test that reads private transport attributes]].

`test/test_asyncio/__init__.py` raises `unittest.SkipTest` at import time on platforms without working sockets, so importing anything from the package can raise it.

### What the shared tests leave out

The core of the loop contract has almost no loop-independent tests in CPython, so the package has nothing to register for it. Checked on 3.15.3 and on `main` at `4aede8a2cb1`.

[Issue 3](https://github.com/fantix-org/asyncio-tests/issues/3) reported the gap from compio-py, a loop written from scratch that uses this package: of about 70 tests of its own for the core loop, the `events` group could replace about 6. The issue lists the behaviour without a test: ordering and cancellation of handles and timers, the `run_forever()` life cycle, `contextvars` propagation, the exception handler, the task factory and `time()`. Neither the count nor the list was checked here item by item.

What was checked, by scanning the source without running anything:

- **`EventLoopTestsMixin`.** About 15 of its 73 tests are about scheduling or loop state and not about I/O, judging by their names. Of those, 8 are about `call_soon_threadsafe()` and `run_in_executor()`.
- **`test_base_events.BaseEventLoopTests`.** Its `setUp` creates a `BaseEventLoop()` with a mocked selector, and 37 of its 45 tests use private attributes or mocks, 46 of 54 on `main`. On 3.15.3 the remaining 8 are mostly argument checks.
- **`HandleTests` and `TimerTests` in `test_events.py`.** They build `asyncio.Handle` and `asyncio.TimerHandle` on a mock loop, so they test asyncio's own classes and not the handles a loop returns.

These are tests of the stock implementation, which [[plan#Background#Test groups]] puts out of scope, and subclassing cannot reuse them. Closing the gap takes new tests in CPython that get their loop from a seam and drive it through public API.

Such a test makes its behaviour part of every loop's contract, which a test of the stock implementation never did. Whether each behaviour is documented contract is for the asyncio maintainers, see [[plan#Design#What the package does not do]].

Once merged, the tests exist on `main` only and reach released versions through [[plan#Design#Backports]].

### What Python 3.16 changes

What 3.16, still CPython `main`, does differently in the tests of group A. Supporting it waits for the owner, see [[plan#Open decisions]].

- **A new group.** `ReaderWriterTestsMixin` in `test_events.py`, 25 tests, was added on 2026-12-21 by commit `fb189128740` (gh-81554). The maintenance branches 3.10 to 3.15 do not have it, as of the owner's local clone on 2026-12-28. It has no `setUp` and is only combined with `EventLoopTestsMixin`, like `SubprocessTestsMixin`.
- **The proactor loop gains `add_reader()` and `add_writer()`**, in the same commit. CPython no longer skips the three `events` tests for it, so what [[tests/test_stock_loop.py#UNSUPPORTED]] declares on Windows becomes wrong there.
- **A check that differs by loop.** `ReaderWriterTestsMixin.assertNoFdRegistrations` reads `loop._selector` and `loop._ssock`, and CPython's concrete proactor class replaces it with `self.assertEqual(self.loop._fd_polls, {})`.
- **A capability for a whole group.** No `reader_writer` test can pass without `add_reader()`, while [[adapter#Unsupported capabilities]] lists single tests.
- **More tests in the registered groups.** The twelve groups hold 242 tests on `main` against 230 on 3.15.3: `sendfile` 24, `start_tls` 17, `ssl` 27, `subprocess` 45 and `locks` 13, the rest unchanged.

Step 3 built all of this once and removed it again at the owner's request. With `reader_writer` registered behind a version condition, the stock-loop stand-in passed its 25 tests on `main` on macOS. Nothing of it ever ran on Windows.

### Where the test package is available

The adapter needs the interpreter's own `test` package, and not every Python distribution ships it. Which ones do is recorded in [[project#Development environment#Where the test package is available]].

Detect it with `try: import ...` and `except ImportError`. `importlib.util.find_spec('test.test_asyncio')` raises `ModuleNotFoundError` instead of returning `None` when the parent package is missing.

### Experiments so far

One experiment backs the design and has not been reproduced inside this repository, so treat its numbers as leads.

**CPython 3.9.6 tests against uvloop.** Seven group A mixins, 131 tests, subclassed directly. Stock asyncio passed all 131. uvloop passed 83, failed 19, errored 25, hung 3, skipped 1. Rough causes of the 47 that did not pass: 20 because uvloop does not implement sendfile, 8 transport type assertions, 11 tests coupled to stock loop internals, and 8 real behaviour differences still to triage. Without overriding `close_loop`, teardown failed with `AttributeError`.

## Design

The parts of the design that are not implemented yet, or only partly. Each part becomes a permanent `lat.md/` section once implemented, and may change when a step proves it wrong.

### Entry point

One function takes a loop factory and returns test classes for the running interpreter. It is implemented and described in [[adapter]].

### Per-version data

The package's main content is data: for each supported Python version, what exists and what needs working around.

- Which groups exist, which module and class back each one, and which seam it uses. The registry in [[adapter#Groups]] holds this, the same on every version.
- Overrides for test classes that cannot run on a foreign loop as they are. [[adapter#Overrides]] holds those of Python 3.12 to 3.15, which need the same ones.
- The tests in each group that are coupled to stock loop internals, see [[plan#Design#Implementation-detail tests]].
- The tests that need each optional capability. The table in [[adapter#Unsupported capabilities]] holds this for one version today.

Nothing in the package names a Python version. One thing depends on the interpreter, by whether it has a feature: [[adapter#Loop seams#IsolatedAsyncioTestCase without loop_factory]]. The owner decided on 2026-12-29 that a group missing on an older version is filled by a [[adapter#Backports|backport]], so the set of groups does not vary. How the rest varies is not designed and is an [[plan#Open decisions|open decision]].

As CPython cleans up its tests, the data for new versions gets shorter. The data for old versions stays, because those versions never change.

### Implementation-detail tests

Some shared tests can only pass on a stock loop because they reach into its internals. The package knows them per version and skips them by default.

This is what separates "this loop behaves differently" from "this test was never about loop behaviour", and it is the part consumers would otherwise each rediscover. Whether to offer an opt-in to run them anyway is decided when the list is built.

Proposed way to build and check the list without any third-party loop: a stand-in loop inside this package's own test suite that delegates to a real loop without subclassing `BaseEventLoop`. Tests that touch `loop._something` fail on it. It returns stock transports, so it does not catch transport-level coupling.

The technique was tried once by hand during step 3, on Python 3.15.3 on macOS, with an object that forwards every public attribute to a stock loop. Of the 230 tests, 217 passed, 5 were skipped and 8 did not pass: 2 in `events` (`_run_once`, `_stop_serving`), 1 in `sendfile`, 1 in `subprocess` and 4 in `ssl`. The 8 were not triaged, and the 4 in `ssl` look like an effect of the forwarding itself. The stand-in is not in the repository.

### Backports

Copies of tests that exist in newer CPython, offered on interpreters that lack them. CPython stays the only source of truth.

A copy standing in for a whole missing module is implemented, see [[adapter#Backports]], and so is the licensing, see [[project#Licence]]. The rules that go beyond that:

- **Upstream first.** Only tests already merged in CPython `main` are copied. They are copied verbatim, with the source commit recorded next to them.
- **Native wins.** When the running interpreter has the test, the interpreter's version runs. A copy is active only on versions that lack it.
- **Applicability.** A newer test may rely on newer high-level asyncio behaviour or on newer helpers in `test_asyncio`. Each copy states the versions it applies to, so that a failure on an old Python points at the loop and not at the standard library.
- **Drift.** Scheduled CI compares every copy against CPython `main` and fails when upstream has changed it. Not implemented.

The owner allowed the first copy to break the first two rules for one test. Whether backports in general also replace an old version's coupled test with its cleaned-up successor is still an open decision.

### Self-tests

The package tests itself with stand-in loops, so its CI needs no third-party code. What exists is specified in [[self-tests]].

Still to come: the stock-loop stand-in must pass every group on every supported version, not only on the newest one.

### What the package does not do

Boundaries that keep the project small and keep CPython authoritative.

- It does not vendor CPython's test suite. Most tests come from the interpreter, so an interpreter without the `test` package cannot use the adapter. How far backports may grow toward a full copy is an open decision.
- It does not contain tests of its own invention for loop behaviour. A new behavioural test goes to CPython first, also where CPython has no test at all, see [[plan#Background#What the shared tests leave out]].
- It does not depend on, import, or special-case any loop implementation.
- It does not judge behaviour differences. Whether a difference is a loop bug, an asyncio bug, or undocumented behaviour is settled with the CPython asyncio maintainers and the documentation, outside this package.

## Open decisions

Questions only the owner can answer, each with the step it blocks and a recommendation where there is one.

| Decision | Blocks | Notes |
|---|---|---|
| What `requires-python` says while walking back | Nothing yet | The range is settled, see [[plan#Steps#Step 4: Walk back through Python versions]], but [[pyproject.toml]] still declares nothing. Recommendation: declare the oldest verified version and lower it with each pass. |
| How the data varies between Python versions | Support for 3.16, and any older version that needs it | Missing groups are settled: a backport fills them. One loop seam is chosen by whether the interpreter has a feature, with the owner's agreement on 2026-12-29. Overrides and capability entries are not settled, and neither is a group that only a newer Python has. Step 3 gave each group a first Python version and made the self-tests check the version; the owner had that removed on 2026-12-29 as premature. |
| Backport scope | [[plan#Steps#Step 8: Backport mechanism]] | Missing tests only, or also replacing coupled tests on old versions. The owner allowed the second once, for `test_gh140947`, without making it the rule. Recommendation: missing tests only, case by case beyond that. |
| Whether a group may hold part of a class | Part of [[plan#Steps#Step 9b: Tests outside the shared classes]] | Needed for 68 tests in three classes, see [[plan#Background#Tests outside the shared classes]]. A list of test names inside a class of the stock loop goes stale without notice. Recommendation: no; register whole classes and get the rest moved into shared classes in CPython. |
| How far backports may go toward vendoring | [[plan#Steps#Step 8: Backport mechanism]] | Decides whether interpreters without the `test` package can ever be supported. |

## Steps

The ordered path from an empty repository to a published package. Each step lists what it produces and how to tell it is finished.

### Step 0: Bootstrap

Create the repository, initialise `lat.md/`, and write this plan. Done on 2026-12-28.

`lat.md/` was initialised by lat.md 0.13.14. The hooks and settings written by `lat init` are local and git-ignored, so each contributor runs `lat init` for their own agent.

### Step 1: Project skeleton

Make the repository an installable, empty Python package with a way to run tests. Done on 2026-12-28; the result is described in [[project]].

The owner settled both decisions that blocked this step: Apache-2.0 for the package's own code with PSF-2.0 kept for copied tests, and hatchling with uv on explicitly named interpreters. The editable install and the built wheel were checked on Homebrew's 3.11.18, 3.14.11 and 3.15.3.

What turned out differently:

- `requires-python` is absent, because choosing it would settle the supported-versions decision.
- "An empty test run succeeds" is not possible as written: since 3.12 unittest exits with status 5 when no tests ran. One smoke test stands in.

### Step 1b: Continuous integration

Run the self-tests on GitHub Actions for every push, on three platforms. Done on 2026-12-28; the result is described in [[project#Continuous integration]].

This was the first half of step 5. The owner moved it here so that every later step is checked on Linux, macOS and Windows as it lands, and settled the hosting decision: the owner's personal account. The matrix started with Python 3.15 alone and grows in [[plan#Steps#Step 4: Walk back through Python versions]].

### Step 2: Port the prototype

Turn the prototype into the real entry point with its mechanics tested, on one interpreter. Done on 2026-12-28 on Python 3.15.3; the result is described in [[adapter]] and [[self-tests]].

The six groups of the prototype are registered. `locks` belongs to group B and stays because it is the only one of them that uses the `loop_factory` seam; the rest of group B still waits for [[plan#Steps#Step 9: Group B]].

What turned out differently:

- The six groups hold 125 tests on 3.15.3, where the prototype counted 124 on 3.15.2. Which test was added was not looked up.
- The prototype's expected-failure wrapper was wrong for async tests: it returned the coroutine without awaiting it, so a listed async test never ran and always counted as an unexpected success. Async tests now get an async wrapper.
- Generated classes take the calling module as their `__module__`. Without it, the test IDs that runners report could not be used to rerun a test.
- A test listed as both skipped and expected to fail is skipped. The prototype did the same without saying so.
- pytest works: 9.2.0 collects and runs the same tests as unittest. It was checked by hand in a scratch environment and is not part of the self-tests.
- The smoke test from step 1 is gone, since every test module now imports the package.
- CI showed that CPython's concrete test classes carry skips of their own, which a class built from the shared mixin does not inherit: three `events` tests fail on the stock loop on Windows, because the proactor loop has no `add_reader()`. The owner decided that the package carries this knowledge by capability, see [[adapter#Unsupported capabilities]]. Expect more capabilities in [[plan#Steps#Step 3: Every group green on one version]].
- Shared tests that skip themselves with `isinstance(self.loop, asyncio.ProactorEventLoop)` are a third kind of loop-specific knowledge and are not handled yet. They belong with [[plan#Steps#Step 6: Implementation-detail lists]].

### Step 3: Every group green on one version

Register all group A groups for the newest released Python and get a stand-in stock loop to pass them all. Done on 2026-12-29 on Python 3.15.3; the result is described in [[adapter#Groups]] and [[adapter#Overrides]].

Twelve groups are registered, with 230 tests on 3.15.3. "All group A groups" means the mixins: group A tests outside them were found later and belong to [[plan#Steps#Step 9b: Tests outside the shared classes]]. The stock-loop stand-in passes them on Linux, macOS and Windows. It also passes the same twelve groups, 242 tests, on CPython `main` on macOS.

What turned out differently:

- `reader_writer` is not registered, and the registry does not vary by Python version. The owner decided on 2026-12-29 that the only group of an unreleased Python is not worth settling how versions differ, see [[plan#Background#What Python 3.16 changes]]. This drops the step's condition that `main` passes including `reader_writer`.
- The design notes on per-version data did not move to a file of their own. What is implemented is described in [[adapter]]; the rest stays in [[plan#Design#Per-version data]] until that decision is made.
- "Every group passes on the stock loop" was not a usable criterion. Without any override all groups passed, because `TestSSL.setUp` and three `subprocess` tests create a stock loop themselves and never touch the factory. The self-tests now also require [[self-tests#Real groups#Every test runs on the factory's loops]], and that is what the overrides were built against.
- The SSL variant of `server_context` became a group of its own, `server_context_ssl`.
- A group without a seam of its own takes `EventLoopTestsMixin` as a base, and its tests are hidden from the group. Only a group's first class contributes tests.
- No further capability turned up.
- `start_tls` is skipped on an interpreter without the `ssl` module, as CPython's concrete classes are. This was not checked on such an interpreter, only by making the import fail.
- `close_loop` cannot fail on a stock loop, so the stand-in could not show it. It was checked by hand with a loop that forwards to a stock loop, see [[plan#Design#Implementation-detail tests]].
- `main` was checked with the owner's local build: the test files are those of commit `ec292f7b25d`, at least 80 commits behind `origin/main`, and the interpreter binary was built on 2026-12-27 from a local branch.

### Step 4: Walk back through Python versions

Extend support one older Python version at a time, down to 3.11. The owner set that range on 2026-12-29, starting at 3.14.

For each version, record which groups and classes exist, which seams they use, and what needs overriding. On each version, let [[self-tests#Real groups#Every test runs on the factory's loops]] find the hard-coded loops instead of reading for them.

**Python 3.14, 3.13 and 3.12** are done: all are in the CI matrix and the self-tests are green on Linux, macOS and Windows. They differ from 3.15 in one thing, the missing `test_server_context` module, which [[adapter#Backports#The server_context copy]] fills. The stock loop fails one backported test there, see [[self-tests#Real groups#Stock loop passes every group]].

Python 3.13 needed no change in the package. Some groups have fewer tests there, see [[adapter#Groups]], and the self-tests had to stop using `assertIsSubclass`, which unittest has from 3.14.

Python 3.12 needed one change in the package: `IsolatedAsyncioTestCase` has no `loop_factory` there, see [[adapter#Loop seams#IsolatedAsyncioTestCase without loop_factory]]. The self-tests' stand-in no longer uses the name `asyncio.EventLoop`, which 3.12 lacks.

**Python 3.11** is left. A first look on 3.11.18 on macOS, with the self-tests as they are now: everything passes except the two `server_context` groups. `asyncio.run()` has no `loop_factory` parameter there, which the copy and the override for `asyncio.run` use. `asyncio.Runner` has it. With `run_coro()` replaced by one that uses `Runner`, Python 3.15's `test_server_context.py` ran on 3.11 with the same result as on 3.14. The ten groups other than `server_context` hold 184 tests there.

How overrides vary between versions is still an open decision, see [[plan#Open decisions]]. Stop and ask when a version needs an override that another version must not get.

Done when, for each version in the supported range:

- The trivial stock-loop stand-in passes every registered group.
- The version is in the CI matrix and green on all three platforms.
- The permanent docs say what differs on that version and why.

### Step 5: Scheduled run against CPython main

Notice changes in CPython's tests when they are made, without waiting for a release.

The push-triggered workflow from [[plan#Steps#Step 1b: Continuous integration]] only runs released interpreters.

Done when:

- A scheduled job runs the self-tests against CPython `main` and fails when a registered class no longer resolves.
- The job runs on Windows as well, where [[plan#Background#What Python 3.16 changes]] matters most.

### Step 6: Implementation-detail lists

Build, for each supported version, the list of tests that cannot pass on a foreign loop, and skip them by default.

Start from [[plan#Background#Known coupling to the stock loops]], confirm each entry by reading that version's test, and evaluate the delegating stand-in loop from [[plan#Design#Implementation-detail tests]]. Decide here whether callers can opt in to running these tests.

Done when:

- Each version has a reviewed list with a reason per test.
- The self-tests fail if a listed test no longer exists on its version.
- The approach is described in a permanent `lat.md/` file.

### Step 7: uvloop as the first consumer

Use the package from uvloop and feed what it shows back into the package. The uvloop side is done in uvloop's repository, not here.

uvloop gets one test module calling the entry point and its own list of expected failures. Differences are sorted into four kinds: test coupled to stock internals (belongs in this package's lists, and in a CPython cleanup), asyncio bug, uvloop bug, undocumented behaviour. Building uvloop needs an interpreter that both ships the `test` package and can compile it; if that is not available locally, do this through uvloop's CI.

Tests of uvloop's own that no group replaces are a separate result. Where they test documented behaviour they are candidates for CPython, not for this package. compio-py integrated the package before this step and found [[plan#Background#What the shared tests leave out]] that way.

Done when:

- uvloop runs every group on at least the newest supported Python with an explicit list of expected failures and skips.
- Anything that was missing in the entry point's interface has been fixed here.

### Step 8: Backport mechanism

Add the machinery for carrying newer tests on older interpreters, with one real test as proof. Partly done on 2026-12-29, before steps 5 to 7, because Python 3.14 needed it.

What exists is described in [[adapter#Backports]]: a copy stands in for a class whose whole module is missing, and `test_server_context.py` is the first copy. The licence changes are made and both licence files are in the built wheel and sdist. Still missing:

- The drift check. It also has to report when CPython `main` has merged the change that the copy already contains, so that the copy can be replaced by an unmodified copy of CPython's file. That change is [pull request 165077](https://github.com/python/cpython/pull/165077).
- A copy of single tests in a class that older interpreters already have. The one test replaced so far is an [[adapter#Overrides#A test that reads private transport attributes|override]] written by hand.
- The two backport decisions, which block anything beyond this one copy.

Implement the rules in [[plan#Design#Backports]]. A candidate for the next backport is `ReaderWriterTestsMixin`, which exists only on `main`; check its applicability to older versions before choosing it.

The core loop tests of [[plan#Background#What the shared tests leave out]] are the other candidate once CPython has them, and the one consumers miss most. Like the 12 tests that 3.16 adds to registered groups, they may land in a class that older interpreters already have, so the mechanism has to work per test and not only per class.

Done when:

- One backported group or test runs on an older version and is replaced by the native one where that exists.
- The drift check compares the copy against CPython `main` in scheduled CI.
- The licence changes from [[plan#Design#Backports]] are made, and both licence files are present in the built wheel and sdist.
- The mechanism is described in a permanent `lat.md/` file.

### Step 9: Group B

Add the high-level library tests as groups, file by file.

Most are `IsolatedAsyncioTestCase` subclasses that only need `loop_factory` set, on versions that have it. Handle `TimeoutTests` being a concrete class, the eager task group variant, and `StreamTests` and `EagerTaskFactoryLoopTests` hard-coding their loop. Each file is its own small change.

[[plan#Background#Test groups]] names the classes, including those found by the audit of 2026-12-29: `test_graph`, and the ones in `test_tasks`, `test_free_threading`, `test_context` and `test_eager_task_factory` that hard-code their loop. `ConditionTests.test_ambiguous_loops` needs its second loop to come from the factory as well.

Done when:

- Each added group passes with the stock-loop stand-in on every version that registers it.

### Step 9b: Tests outside the shared classes

Register the group A tests that CPython keeps outside its mixins, starting with the classes that can be taken whole.

The list is [[plan#Background#Tests outside the shared classes]]. It comes from a run on a stock-loop stand-in and a syntax scan, so read each class before registering it. The five whole classes, 31 tests, hard-code their loop and need an override like [[adapter#Overrides#A hard-coded loop in setUp]], or one that redirects `asyncio.new_event_loop()`.

The classes of which only part qualifies wait for the open decision. Every entry is also a candidate for the CPython side of [[plan#Goal#Why this lives outside CPython]]: once a test sits in a shared class with a seam, newer versions need no override for it.

Done when:

- Each whole class is a group that passes with the stock-loop stand-in, or the plan records why it was left out.
- The partial classes are registered or dropped as the open decision says.

### Step 10: Release

Prepare the first release. Publishing is the owner's action.

Write the user documentation: how to integrate a loop, the group names, how to maintain expected-failure lists across Python versions, which interpreters work, and which loop behaviour no group tests.

Done when:

- The owner has what is needed to publish: a built distribution that installs cleanly and passes its self-tests from the installed copy.

### Step 11: Retire the plan

Delete this file once everything worth keeping lives elsewhere.

Done when:

- Every section of [[plan#Design]] has a permanent home in `lat.md/` or was dropped on purpose.
- Remaining open decisions are settled or recorded where the owner tracks future work, outside `lat.md/`.
- `plan.md` is deleted, the pointer to it in `AGENTS.md` is removed, and `lat check` passes.
