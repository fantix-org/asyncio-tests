"""The entry point: build test cases for a loop factory."""
import asyncio
import collections.abc as cabc
import functools
import inspect
import sys
import typing
import unittest
import warnings

from . import _capabilities, _groups, _typedefs


def _skipped(func: cabc.Callable[..., _typedefs.T], reason: str) -> cabc.Callable[[typing.Any], _typedefs.T]:
    @unittest.skip(reason)
    @functools.wraps(func)
    def test(self):
        pass
    return test


# @lat: [[adapter#Expected failures and skips]]
def _expected_failure(func: cabc.Callable[..., _typedefs.T]) -> cabc.Callable[[typing.Any], _typedefs.T]:
    # unittest.expectedFailure marks the function object it is given, and
    # that object is shared with CPython's own test classes.  Mark a wrapper
    # instead.  IsolatedAsyncioTestCase only awaits what
    # inspect.iscoroutinefunction recognises, so an async test needs an
    # async wrapper.
    if inspect.iscoroutinefunction(func):
        @functools.wraps(func)
        async def test(self) -> _typedefs.T:
            return await func(self)
    else:
        @functools.wraps(func)
        def test(self) -> _typedefs.T:
            return func(self)
    return unittest.expectedFailure(test)


# @lat: [[adapter#Loop seams#IsolatedAsyncioTestCase without loop_factory]]
def _setup_asyncio_runner(self):
    # IsolatedAsyncioTestCase._setupAsyncioRunner() as it is from Python 3.13
    # on.  Before that it creates the runner without a loop factory, so the
    # tests would run on a stock loop.
    assert self._asyncioRunner is None, 'asyncio runner is already initialized'
    self._asyncioRunner = asyncio.Runner(
        debug=True, loop_factory=self.loop_factory)


def _caller_module() -> typing.Any | None:
    # The module make_test_cases() was called from, the way namedtuple
    # finds it.
    try:
        return sys._getframe(2).f_globals.get('__name__', '__main__')
    except (AttributeError, ValueError):
        return None


# @lat: [[adapter#Entry point]]
def make_test_cases(loop_factory: _typedefs.LoopFactory, *, prefix='', skip_groups=(),
                    unsupported=(), expected_failures=(), skip_tests=(), no_fd_registrations=None):
    """Return ``{class_name: TestCase subclass}`` for *loop_factory*.

    The classes run the loop-independent asyncio tests that ship with the
    running interpreter, and this package's copies of those it lacks, on
    loops created by calling *loop_factory* without arguments.  Add them to
    a test module's namespace to have them collected::

        globals().update(make_test_cases(MyLoop, prefix='My'))

    *prefix* is prepended to every class name.  *skip_groups* is an iterable
    of group names to leave out.  *unsupported* is an iterable of names of
    optional capabilities the loop does not have, such as ``'add_reader'``;
    the tests that need them are skipped.  *expected_failures* and
    *skip_tests* are iterables of test IDs written as ``'group.test_name'``;
    a test listed in both is skipped.

    *no_fd_registrations* is a callable that takes a loop and raises
    ``AssertionError`` if a file descriptor is still registered with it for
    reading or writing.  The ``reader_writer`` tests call it where CPython
    checks this on its own loops.  Without it nothing is checked there.
    """
    skip_groups = set(skip_groups)
    unknown = skip_groups - _groups.GROUPS.keys()
    if unknown:
        raise ValueError(f'unknown test groups: {sorted(unknown)}')
    unsupported = set(unsupported)
    unknown = unsupported - _capabilities.CAPABILITIES.keys()
    if unknown:
        raise ValueError(f'unknown capabilities: {sorted(unknown)}')
    # test ID or group name -> the capability it needs and the loop does
    # not have
    missing = {entry: capability
               for capability in sorted(unsupported)
               for entry in _capabilities.CAPABILITIES[capability]}
    expected_failures = set(expected_failures)
    skip_tests = set(skip_tests)
    module = _caller_module()
    seen = set()
    loader = unittest.TestLoader()
    result = {}
    for group, spec in _groups.GROUPS.items():
        if group in skip_groups:
            continue
        tests = _groups.resolve_tests(spec)
        bases = (*map(_groups.resolve, spec.overrides), tests,
                 *map(_groups.resolve, spec.bases))
        # @lat: [[adapter#Loop seams]]
        ns = {
            'loop_factory': staticmethod(loop_factory),
            'create_event_loop': lambda self: loop_factory(),
            'new_loop': lambda self: loop_factory(),
            # Read by the NoFdRegistrations fixture.
            'no_fd_registrations': (
                None if no_fd_registrations is None
                else staticmethod(no_fd_registrations)),
        }
        if module is not None:
            ns['__module__'] = module
        probe = type('_Probe', bases, {})
        if (issubclass(probe, unittest.IsolatedAsyncioTestCase)
                and not hasattr(unittest.IsolatedAsyncioTestCase,
                                'loop_factory')):
            ns['_setupAsyncioRunner'] = _setup_asyncio_runner
        own = set(loader.getTestCaseNames(tests))
        for name in loader.getTestCaseNames(probe):
            if name not in own:
                # A test of a class that is only there for its fixtures.
                # Test runners do not collect what is not callable.
                ns[name] = None
                continue
            test_id = f'{group}.{name}'
            seen.add(test_id)
            if test_id in skip_tests:
                ns[name] = _skipped(
                    getattr(probe, name),
                    'skipped by the event loop implementation')
            elif test_id in missing or group in missing:
                capability = missing.get(test_id) or missing[group]
                ns[name] = _skipped(
                    getattr(probe, name),
                    f'the loop does not support {capability}')
            elif test_id in expected_failures:
                ns[name] = _expected_failure(getattr(probe, name))
        cls_name = f'{prefix}{group.title().replace("_", "")}Tests'
        result[cls_name] = type(cls_name, bases, ns)
    # The tests differ between Python versions while callers share one list
    # across them, so an ID that matches nothing is not an error.
    stale = (expected_failures | skip_tests) - seen
    stale = {t for t in stale if t.partition('.')[0] not in skip_groups}
    if stale:
        warnings.warn(f'no such loop tests: {sorted(stale)}', stacklevel=2)
    return result
