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

Group A drives a real loop through public API with real sockets, pipes and subprocesses:

| Group | Class | File | Tests | Loop seam on `main` |
|---|---|---|---|---|
| `events` | `EventLoopTestsMixin` | `test_events.py` | 73 | `create_event_loop()` |
| `reader_writer` | `ReaderWriterTestsMixin` | `test_events.py` | 25 | none of its own; needs `EventLoopTestsMixin.setUp` |
| `subprocess_protocol` | `SubprocessTestsMixin` | `test_events.py` | 14 | none of its own; needs `EventLoopTestsMixin.setUp` |
| `sock` | `BaseSockTestsMixin` | `test_sock_lowlevel.py` | 15 | `create_event_loop()` |
| `sendfile` | `SendfileTestsBase` | `test_sendfile.py` | 24 | `create_event_loop()` |
| `start_tls` | `BaseStartTLS` | `test_sslproto.py` | 17 | `new_loop()` |
| `ssl` | `TestSSL` | `test_ssl.py` | 27 | hard-coded in `setUp`; `new_loop()` exists but is never called |
| `server_context` | `ServerContextvarsTestCase` | `test_server_context.py` | 6, plus an SSL variant | `loop_factory` |
| `start_server` | `BaseStartServer` | `test_server.py` | 1 | `new_loop()` |
| `buffered_proto` | `BaseTestBufferedProtocol` | `test_buffered_proto.py` | 1 | `new_loop()` |
| `subprocess` | `SubprocessMixin` | `test_subprocess.py` | 45 | hard-coded in each concrete class's `setUp` |

`ReaderWriterTestsMixin` was added on 2026-12-21 and exists only on `main`. The mixin names are old and stable: they were introduced between 2013 and 2018, and only one was ever renamed (`SendfileBase` to `SendfileTestsBase`, in the year it was introduced).

Group B tests asyncio's high-level library on top of a loop and is mostly based on `IsolatedAsyncioTestCase`: `test_locks`, `test_queues`, `test_timeouts`, `test_taskgroups`, `test_waitfor`, `test_staggered`, `test_threads`, `test_futures2`, and parts of `test_server.py`. On `main`, subclassing with a custom `loop_factory` was tried and works for `TimeoutTests` (40 tests), `BaseTestTaskGroup` (68), `LockTests` (13) and `AsyncioWaitForTest` (17). Two shapes need care: `TimeoutTests` is a concrete class with no mixin, and `TestEagerTaskTaskGroup.loop_factory` hard-codes `asyncio.EventLoop()`. `test_streams.StreamTests` (81 tests) hard-codes `asyncio.new_event_loop()` in `setUp`.

Never in scope: tests of the stock loops' internals, built on mocks or on the virtual-time `TestLoop`. That covers `test_selector_events`, `test_proactor_events`, `test_base_events`, `test_tasks`, `test_runners`, and the transport parts of `test_unix_events`.

### Known coupling to the stock loops

Places where shared tests assume a stock loop. The list comes from a regex scan of `main` and each entry must be confirmed by reading the code before it is relied on.

- **Test base.** `test_asyncio.utils.TestCase.close_loop` reads `loop._default_executor`, so teardown raises `AttributeError` for any loop that is not a `BaseEventLoop`. `ReaderWriterTestsMixin.assertNoFdRegistrations` reads `loop._selector` and `loop._ssock` by default.
- **`test_events.py`.** `test_internal_fds`, `test_timeout_rounding` (replaces `loop._run_once`), `test_prompt_cancellation` (`loop._stop_serving`), `test_cancelled_reader_handle_is_removed` and its writer twin (`loop._add_reader`), `test_unclosed_pipe_transport` (asserts repr text), and one test that patches `asyncio.base_events.socket`.
- **Transport type assertions.** Five `assertIsInstance(tr, asyncio.Transport)` in `test_events.py` and one in `test_sock_lowlevel.py`. Whether a transport must subclass `asyncio.Transport` is not documented.
- **`test_sendfile.py`.** Five tests use `loop._sendfile_native`, `base_events`, or private transport attributes.
- **`test_subprocess.py`.** Five tests use `proc._stdout_buf`, `_transport`, `_wait`, or patch internal targets.
- **Others.** Three tests in `test_ssl.py`, one in `test_sslproto.py`, `test_start_server_1` in `test_server.py`, `test_gh140947` in `test_server_context.py`, and seven in `test_streams.py`.

`test/test_asyncio/__init__.py` raises `unittest.SkipTest` at import time on platforms without working sockets, so importing anything from the package can raise it.

### Where the test package is available

The adapter needs the interpreter's own `test` package, and not every Python distribution ships it. Which ones do is recorded in [[project#Development environment#Where the test package is available]].

Detect it with `try: import ...` and `except ImportError`. `importlib.util.find_spec('test.test_asyncio')` raises `ModuleNotFoundError` instead of returning `None` when the parent package is missing.

### Experiments so far

Two experiments back the design. Neither was run inside this repository, so treat the numbers as leads to reproduce.

**CPython 3.9.6 tests against uvloop.** Seven group A mixins, 131 tests, subclassed directly. Stock asyncio passed all 131. uvloop passed 83, failed 19, errored 25, hung 3, skipped 1. Rough causes of the 47 that did not pass: 20 because uvloop does not implement sendfile, 8 transport type assertions, 11 tests coupled to stock loop internals, and 8 real behaviour differences still to triage. Without overriding `close_loop`, teardown failed with `AttributeError`.

**Prototype entry point on 3.15.2.** The code in [[plan#Prototype]], with a trivial `asyncio.EventLoop` subclass as the loop: 6 groups, 124 tests, all passed. Listing a passing test as an expected failure made the run fail with an unexpected success, and listing a nonexistent test ID produced a warning.

## Design

The design as it stands before any code exists in this repository. Each part becomes a permanent `lat.md/` section once implemented, and may change when a step proves it wrong.

### Entry point

One function takes a loop factory and returns test classes for the running interpreter.

```python
def make_test_cases(loop_factory, *, prefix='', skip_groups=(),
                    expected_failures=(), skip_tests=()):
    """Return {class_name: TestCase subclass} running the loop-independent
    asyncio tests against loop_factory."""
```

A loop implementation's whole integration is a test module that does `globals().update(make_test_cases(my_factory, prefix='My', ...))`.

- `loop_factory` is a no-argument callable returning a new loop. It is the same concept as in `asyncio.run(loop_factory=...)` and `asyncio.Runner`.
- The function returns classes instead of implementing the `load_tests` protocol, because pytest ignores `load_tests` while both unittest and pytest collect `TestCase` subclasses found in a module's namespace. The pytest half of that claim has not been tested yet.
- Every generated class provides all three seam spellings, so the caller never needs to know which one a group uses.
- Tests are identified as `group.test_name`. `expected_failures` wraps tests in `unittest.expectedFailure`, so a fixed difference shows up as an unexpected success and forces the list to shrink. `skip_tests` exists for tests that hang, which cannot be expected failures.
- An unknown test ID is a warning, because the set of tests differs between Python versions and callers share one list across versions. An unknown group name is an error.

### Per-version data

The package's main content is data: for each supported Python version, what exists and what needs working around.

- Which groups exist, which module and class back each one, and which seam it uses. References are resolved lazily by name inside the entry point, never at import time.
- Overrides for test-base problems that a given version still has. Known today: `close_loop` on every released version, and `TestSSL.setUp` ignoring `new_loop()`.
- The tests in each group that are coupled to stock loop internals, see [[plan#Design#Implementation-detail tests]].

As CPython cleans up its tests, the data for new versions gets shorter. The data for old versions stays, because those versions never change.

### Implementation-detail tests

Some shared tests can only pass on a stock loop because they reach into its internals. The package knows them per version and skips them by default.

This is what separates "this loop behaves differently" from "this test was never about loop behaviour", and it is the part consumers would otherwise each rediscover. Whether to offer an opt-in to run them anyway is decided when the list is built.

Proposed way to build and check the list without any third-party loop: a stand-in loop inside this package's own test suite that delegates to a real loop without subclassing `BaseEventLoop`. Tests that touch `loop._something` fail on it. It returns stock transports, so it does not catch transport-level coupling. This technique is untested for whole groups.

### Backports

Copies of tests that exist in newer CPython, offered on interpreters that lack them. CPython stays the only source of truth.

- **Upstream first.** Only tests already merged in CPython `main` are copied. They are copied verbatim, with the source commit recorded next to them.
- **Native wins.** When the running interpreter has the test, the interpreter's version runs. A copy is active only on versions that lack it.
- **Applicability.** A newer test may rely on newer high-level asyncio behaviour or on newer helpers in `test_asyncio`. Each copy states the versions it applies to, so that a failure on an old Python points at the loop and not at the standard library.
- **Drift.** Scheduled CI compares every copy against CPython `main` and fails when upstream has changed it.
- **Licence.** Copied tests stay PSF-2.0 while the package's own code is Apache-2.0, see [[project#Licence]]. The first copy brings the PSF-2.0 text in a `LICENSE-PSF` file that says which files it covers, and changes the declared expression to `Apache-2.0 AND PSF-2.0`. Each copied file carries `SPDX-License-Identifier: PSF-2.0` next to its source commit.

Whether backports only add missing tests, or also replace an old version's coupled test with its cleaned-up successor, is an open decision.

### Self-tests

The package tests itself with stand-in loops, so its CI needs no third-party code.

- A trivial subclass of the stock loop must pass every test of every group on every supported version. Any failure there is a bug in this package.
- Synthetic mixins, not the real suites, verify the mechanics: skipped groups, skipped tests, expected failures, the warning for unknown IDs, the error for unknown groups.
- Each registered group must resolve and contain at least one test on each version that claims to have it. This is what notices a rename in CPython.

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
| Backport scope | [[plan#Steps#Step 8: Backport mechanism]] | Missing tests only, or also replacing coupled tests on old versions. Recommendation: missing tests only at first. |
| How far backports may go toward vendoring | [[plan#Steps#Step 8: Backport mechanism]] | Decides whether interpreters without the `test` package can ever be supported. |

## Steps

The ordered path from an empty repository to a published package. Each step lists what it produces and how to tell it is finished.

### Step 0: Bootstrap

Create the repository, initialise `lat.md/`, and write this plan. Done on 2026-12-28.

The repository is at `~/asyncio-tests`, with `lat.md/` initialised by lat.md 0.13.14. The owner ran `lat init` for Claude Code; its hooks and settings are local and git-ignored, so each contributor runs `lat init` for their own agent.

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

Turn the prototype into the real entry point with its mechanics tested, on one interpreter.

Start from [[plan#Prototype]] and [[plan#Design#Entry point]]. Change the group table to names resolved lazily, drop the marker-attribute branch, and write the mechanics tests from [[plan#Design#Self-tests]] with synthetic mixins. Use the newest released Python available locally.

Done when:

- The mechanics tests pass.
- A test module using the entry point is collected and run by both unittest and pytest, or the plan records why pytest does not work.
- The entry point and its rules are described in a permanent `lat.md/` file, the prototype section is removed from this plan, and [[plan#Design#Entry point]] is reduced to a link.

### Step 3: Every group green on one version

Register all group A groups for the newest released Python and get a stand-in stock loop to pass them all.

This is where the version's quirks surface: groups without their own seam, `TestSSL.setUp`, `close_loop`, the `subprocess` group's hard-coded loops, the SSL variant of `server_context`. Solve each in the package's per-version data, never by editing CPython's tests.

Done when:

- With a trivial subclass of the stock loop, every registered group passes completely. Record the group and test counts here.
- The same holds on a source build of CPython `main`, including `reader_writer`.
- CI is green on all three platforms. Windows matters because the stock loop there is the proactor loop and several groups behave differently on it.
- [[plan#Design#Per-version data]] has moved to a permanent `lat.md/` file.

### Step 4: Walk back through Python versions

Extend support one older Python version at a time. Blocked on the supported-versions decision.

For each version, record which groups and classes exist, which seams they use, and what needs overriding. Expect surprises: `IsolatedAsyncioTestCase.loop_factory` and `asyncio.EventLoop` are missing on 3.11, and loop policies still exist before 3.16.

Done when, for each version in the supported range:

- The trivial stock-loop stand-in passes every registered group.
- The version is in the CI matrix and green on all three platforms.
- The permanent docs say what differs on that version and why.

### Step 5: Scheduled run against CPython main

Notice changes in CPython's tests when they are made, without waiting for a release.

The push-triggered workflow from [[plan#Steps#Step 1b: Continuous integration]] only runs released interpreters.

Done when:

- A scheduled job runs the self-tests against CPython `main` and fails when a registered class no longer resolves.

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

## Prototype

The entry point as it ran on Python 3.15.2, kept as the starting point for [[plan#Steps#Step 2: Port the prototype]]. Remove this section once it has been ported.

It imports the test modules at the top and reads a marker attribute that no longer exists in the design; both go away in the port.

```python
import functools
import unittest
import warnings

from test.test_asyncio import utils as test_utils
from test.test_asyncio import (
    test_buffered_proto, test_events, test_locks, test_sendfile, test_server,
    test_sock_lowlevel,
)

__all__ = ('make_test_cases', 'GROUPS')

# group name -> (mixins..., concrete TestCase base).  Group names are the
# stable identifiers; the classes and modules behind them are free to change.
GROUPS = {
    'events': (test_events.EventLoopTestsMixin, test_utils.TestCase),
    'sock': (test_sock_lowlevel.BaseSockTestsMixin, test_utils.TestCase),
    'sendfile': (test_sendfile.SendfileTestsBase, test_utils.TestCase),
    'buffered_proto': (test_buffered_proto.BaseTestBufferedProtocol,
                       unittest.TestCase),
    'start_server': (test_server.BaseStartServer, unittest.TestCase),
    'locks': (test_locks.LockTests,),   # IsolatedAsyncioTestCase based
}


def _is_impl_detail(func):
    return getattr(func, '__asyncio_impl_detail__', False)


def _skip(reason):
    @unittest.skip(reason)
    def test(self):
        pass
    return test


def _expected_failure(cls, name):
    func = getattr(cls, name)

    @unittest.expectedFailure
    @functools.wraps(func)
    def test(self, *args, **kwargs):
        return func(self, *args, **kwargs)
    return test


def make_test_cases(loop_factory, *, prefix='', skip_groups=(),
                    expected_failures=(), skip_tests=()):
    """Return ``{class_name: TestCase subclass}`` for *loop_factory*.

    *expected_failures* and *skip_tests* are iterables of 'group.test_name'.
    """
    skip_groups = set(skip_groups)
    unknown = skip_groups - GROUPS.keys()
    if unknown:
        raise ValueError(f'unknown test groups: {sorted(unknown)}')
    wanted = {'xfail': set(expected_failures), 'skip': set(skip_tests)}
    seen = set()
    loader = unittest.TestLoader()
    result = {}
    for group, bases in GROUPS.items():
        if group in skip_groups:
            continue
        ns = {
            # All three spellings used inside test_asyncio today.
            'loop_factory': staticmethod(loop_factory),
            'create_event_loop': lambda self: loop_factory(),
            'new_loop': lambda self: loop_factory(),
        }
        probe = type('_Probe', bases, {})
        for name in loader.getTestCaseNames(probe):
            test_id = f'{group}.{name}'
            if _is_impl_detail(getattr(probe, name)):
                ns[name] = _skip('relies on asyncio implementation details')
            elif test_id in wanted['skip']:
                ns[name] = _skip('skipped by the event loop implementation')
                seen.add(test_id)
            elif test_id in wanted['xfail']:
                ns[name] = _expected_failure(probe, name)
                seen.add(test_id)
        cls_name = f'{prefix}{group.title().replace("_", "")}Tests'
        result[cls_name] = type(cls_name, bases, ns)
    stale = (wanted['xfail'] | wanted['skip']) - seen
    stale = {t for t in stale if t.partition('.')[0] not in skip_groups}
    if stale:
        warnings.warn(f'no such loop tests: {sorted(stale)}', stacklevel=2)
    return result
```
