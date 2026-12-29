# Plan

Temporary build plan for `asyncio-tests`: the goal, the facts it rests on, the design so far, and the ordered steps. It is deleted once the project has taken shape; lasting design knowledge moves into the other `lat.md/` files.

This file is a deliberate, owner-requested exception to the rule that `lat.md/` describes only implemented state.

## How to use this plan

Rules for any agent picking this project up. Read this section before doing anything else.

- Work on one step from [[plan#Steps]] at a time, in order, unless the owner says otherwise. A step is finished only when its "Done when" list holds.
- After finishing a step: mark it done in its own section, record what turned out differently from the plan, and correct any later step that the new knowledge invalidates.
- Design knowledge that will outlive the plan goes into a permanent `lat.md/` file as soon as the code that implements it exists, and the plan then links to it instead of repeating it. The plan must shrink as the project grows.
- Statements in [[plan#Background]] were true for one CPython version on one date. Re-verify against the interpreter you are actually running before building on them, and fix the plan when they have drifted.
- Never copy a test into this repository that is not already merged in CPython `main`, and never edit a copied test to make it pass. See [[plan#Design#Backports]].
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

CPython's part is limited to making its shared tests loop-independent: every test class should let the loop be overridden, and shared tests should stop touching private attributes of the stock loops. That work is tracked separately by the owner and is not a prerequisite for anything here. Older Python versions will never receive those cleanups, which is exactly the gap this package fills.

## Background

Facts about CPython's asyncio tests that the design depends on. Unless stated otherwise they were read from CPython `main` at commit `ec292f7b25d` (2026-12-27, 3.16.0a3+).

### How the tests obtain a loop

The shared test classes already have a seam for supplying the loop, but it is spelled three different ways.

| Spelling | Used by |
|---|---|
| `def create_event_loop(self)` | `test_events`, `test_sock_lowlevel`, `test_sendfile` |
| `def new_loop(self)` | `functional.py` (`FunctionalTestCaseMixin`), `test_buffered_proto`, `test_server`, `test_sslproto`, `test_ssl` |
| `loop_factory` class attribute | `test_server_context`, and everything based on `unittest.IsolatedAsyncioTestCase` |

Event loop policies were removed in 3.16, so a loop factory is the only way to plug in a loop there. `asyncio.EventLoop` and `IsolatedAsyncioTestCase.loop_factory` do not exist on 3.11 and do exist on 3.14 (checked locally on 3.11.18 and 3.14.11); 3.12 and 3.13 have not been checked.

### Test groups

The loop-independent tests fall into groups, each backed by one mixin class. The group names are this package's own stable identifiers.

Group A drives a real loop through public API with real sockets, pipes and subprocesses. [[adapter#Groups]] has the registered groups, the classes behind them and the test counts. One group is left out: `reader_writer`, see [[plan#Background#What Python 3.16 changes]].

The mixin names are old and stable: they were introduced between 2013 and 2018, and only one was ever renamed (`SendfileBase` to `SendfileTestsBase`, in the year it was introduced).

Group B tests asyncio's high-level library on top of a loop and is mostly based on `IsolatedAsyncioTestCase`: `test_locks`, `test_queues`, `test_timeouts`, `test_taskgroups`, `test_waitfor`, `test_staggered`, `test_threads`, `test_futures2`, and parts of `test_server.py`. On `main`, subclassing with a custom `loop_factory` was tried and works for `TimeoutTests` (40 tests), `BaseTestTaskGroup` (68), `LockTests` (13) and `AsyncioWaitForTest` (17). Two shapes need care: `TimeoutTests` is a concrete class with no mixin, and `TestEagerTaskTaskGroup.loop_factory` hard-codes `asyncio.EventLoop()`. `test_streams.StreamTests` (81 tests) hard-codes `asyncio.new_event_loop()` in `setUp`.

Never in scope: tests of the stock loops' internals, built on mocks or on the virtual-time `TestLoop`. That covers `test_selector_events`, `test_proactor_events`, `test_base_events`, `test_tasks`, `test_runners`, and the transport parts of `test_unix_events`.

### Known coupling to the stock loops

Places where shared tests assume a stock loop. The list comes from a regex scan of `main` and each entry must be confirmed by reading the code before it is relied on.

- **Test base.** `ReaderWriterTestsMixin.assertNoFdRegistrations` reads `loop._selector` and `loop._ssock` by default. `close_loop` was the other entry and is solved, see [[adapter#Overrides#Closing a loop that is not a BaseEventLoop]].
- **`test_events.py`.** `test_internal_fds`, `test_timeout_rounding` (replaces `loop._run_once`), `test_prompt_cancellation` (`loop._stop_serving`), `test_cancelled_reader_handle_is_removed` and its writer twin (`loop._add_reader`), `test_unclosed_pipe_transport` (asserts repr text), and one test that patches `asyncio.base_events.socket`.
- **Transport type assertions.** Five `assertIsInstance(tr, asyncio.Transport)` in `test_events.py` and one in `test_sock_lowlevel.py`. Whether a transport must subclass `asyncio.Transport` is not documented.
- **`test_sendfile.py`.** Five tests use `loop._sendfile_native`, `base_events`, or private transport attributes.
- **`test_subprocess.py`.** Five tests use `proc._stdout_buf`, `_transport`, `_wait`, or patch internal targets.
- **Others.** Three tests in `test_ssl.py`, one in `test_sslproto.py`, `test_start_server_1` in `test_server.py`, `test_gh140947` in `test_server_context.py`, and seven in `test_streams.py`.

`test/test_asyncio/__init__.py` raises `unittest.SkipTest` at import time on platforms without working sockets, so importing anything from the package can raise it.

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

- Which groups exist, which module and class back each one, and which seam it uses. The registry in [[adapter#Groups]] holds this for one version today.
- Overrides for test classes that cannot run on a foreign loop as they are. [[adapter#Overrides]] holds those of Python 3.15.
- The tests in each group that are coupled to stock loop internals, see [[plan#Design#Implementation-detail tests]].
- The tests that need each optional capability. The table in [[adapter#Unsupported capabilities]] holds this for one version today.

How any of this varies between Python versions is not designed, and nothing in the package depends on the running version. It is an [[plan#Open decisions|open decision]].

As CPython cleans up its tests, the data for new versions gets shorter. The data for old versions stays, because those versions never change.

### Implementation-detail tests

Some shared tests can only pass on a stock loop because they reach into its internals. The package knows them per version and skips them by default.

This is what separates "this loop behaves differently" from "this test was never about loop behaviour", and it is the part consumers would otherwise each rediscover. Whether to offer an opt-in to run them anyway is decided when the list is built.

Proposed way to build and check the list without any third-party loop: a stand-in loop inside this package's own test suite that delegates to a real loop without subclassing `BaseEventLoop`. Tests that touch `loop._something` fail on it. It returns stock transports, so it does not catch transport-level coupling.

The technique was tried once by hand during step 3, on Python 3.15.3 on macOS, with an object that forwards every public attribute to a stock loop. Of the 230 tests, 217 passed, 5 were skipped and 8 did not pass: 2 in `events` (`_run_once`, `_stop_serving`), 1 in `sendfile`, 1 in `subprocess` and 4 in `ssl`. The 8 were not triaged, and the 4 in `ssl` look like an effect of the forwarding itself. The stand-in is not in the repository.

### Backports

Copies of tests that exist in newer CPython, offered on interpreters that lack them. CPython stays the only source of truth.

- **Upstream first.** Only tests already merged in CPython `main` are copied. They are copied verbatim, with the source commit recorded next to them.
- **Native wins.** When the running interpreter has the test, the interpreter's version runs. A copy is active only on versions that lack it.
- **Applicability.** A newer test may rely on newer high-level asyncio behaviour or on newer helpers in `test_asyncio`. Each copy states the versions it applies to, so that a failure on an old Python points at the loop and not at the standard library.
- **Drift.** Scheduled CI compares every copy against CPython `main` and fails when upstream has changed it.
- **Licence.** Copied tests stay PSF-2.0 while the package's own code is Apache-2.0, see [[project#Licence]]. The first copy brings the PSF-2.0 text in a `LICENSE-PSF` file that says which files it covers, and changes the declared expression to `Apache-2.0 AND PSF-2.0`. Each copied file carries `SPDX-License-Identifier: PSF-2.0` next to its source commit.

Whether backports only add missing tests, or also replace an old version's coupled test with its cleaned-up successor, is an open decision.

### Self-tests

The package tests itself with stand-in loops, so its CI needs no third-party code. What exists is specified in [[self-tests]].

Still to come: the stock-loop stand-in must pass every group on every supported version, not only on the newest one.

### What the package does not do

Boundaries that keep the project small and keep CPython authoritative.

- It does not vendor CPython's test suite. Most tests come from the interpreter, so an interpreter without the `test` package cannot use the adapter. How far backports may grow toward a full copy is an open decision.
- It does not contain tests of its own invention for loop behaviour. A new behavioural test goes to CPython first.
- It does not depend on, import, or special-case any loop implementation.
- It does not judge behaviour differences. Whether a difference is a loop bug, an asyncio bug, or undocumented behaviour is settled with the CPython asyncio maintainers and the documentation, outside this package.

## Open decisions

Questions only the owner can answer, each with the step it blocks and a recommendation where there is one.

| Decision | Blocks | Notes |
|---|---|---|
| Supported Python versions | [[plan#Steps#Step 4: Walk back through Python versions]] | uvloop declares `>=3.9`. Recommendation: start with the newest release and `main`, then add one older version per pass. The answer also becomes `requires-python`, which [[pyproject.toml]] leaves out until then. |
| How the data varies between Python versions | [[plan#Steps#Step 4: Walk back through Python versions]], and support for 3.16 | Groups, overrides and capability entries all need it. Step 3 gave each group a first Python version and made the self-tests check the version; the owner had that removed on 2026-12-29 as premature. |
| Backport scope | [[plan#Steps#Step 8: Backport mechanism]] | Missing tests only, or also replacing coupled tests on old versions. Recommendation: missing tests only at first. |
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

This was the first half of step 5. The owner moved it here so that every later step is checked on Linux, macOS and Windows as it lands, and settled the hosting decision: the owner's personal account. The matrix holds Python 3.15 alone and grows in [[plan#Steps#Step 4: Walk back through Python versions]].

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

Twelve groups are registered, with 230 tests on 3.15.3. The stock-loop stand-in passes them on Linux, macOS and Windows. It also passes the same twelve groups, 242 tests, on CPython `main` on macOS.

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

Extend support one older Python version at a time. Blocked on the supported-versions decision.

For each version, record which groups and classes exist, which seams they use, and what needs overriding. Expect surprises: `IsolatedAsyncioTestCase.loop_factory` and `asyncio.EventLoop` are missing on 3.11, and loop policies still exist before 3.16.

Blocked as well on how the data varies between versions, see [[plan#Open decisions]]. Two things are known to depend on the version: the override for `asyncio.run` needs its `loop_factory` parameter, and the self-tests' stand-in is a subclass of `asyncio.EventLoop`. On each version, let [[self-tests#Real groups#Every test runs on the factory's loops]] find the hard-coded loops instead of reading for them.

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

Done when:

- uvloop runs every group on at least the newest supported Python with an explicit list of expected failures and skips.
- Anything that was missing in the entry point's interface has been fixed here.

### Step 8: Backport mechanism

Add the machinery for carrying newer tests on older interpreters, with one real test as proof. Blocked on the two backport decisions.

Implement the rules in [[plan#Design#Backports]]. A candidate for the first backport is `ReaderWriterTestsMixin`, which exists only on `main`; check its applicability to older versions before choosing it.

Done when:

- One backported group or test runs on an older version and is replaced by the native one where that exists.
- The drift check compares the copy against CPython `main` in scheduled CI.
- The licence changes from [[plan#Design#Backports]] are made, and both licence files are present in the built wheel and sdist.
- The mechanism is described in a permanent `lat.md/` file.

### Step 9: Group B

Add the high-level library tests as groups, file by file.

Most are `IsolatedAsyncioTestCase` subclasses that only need `loop_factory` set, on versions that have it. Handle `TimeoutTests` being a concrete class, the eager task group variant, and `StreamTests` hard-coding its loop. Each file is its own small change.

Done when:

- Each added group passes with the stock-loop stand-in on every version that registers it.

### Step 10: Release

Prepare the first release. Publishing is the owner's action.

Write the user documentation: how to integrate a loop, the group names, how to maintain expected-failure lists across Python versions, and which interpreters work.

Done when:

- The owner has what is needed to publish: a built distribution that installs cleanly and passes its self-tests from the installed copy.

### Step 11: Retire the plan

Delete this file once everything worth keeping lives elsewhere.

Done when:

- Every section of [[plan#Design]] has a permanent home in `lat.md/` or was dropped on purpose.
- Remaining open decisions are settled or recorded where the owner tracks future work, outside `lat.md/`.
- `plan.md` is deleted, the pointer to it in `AGENTS.md` is removed, and `lat check` passes.
