"""The real groups, run on a stand-in for a third-party loop.

The classes are built the way an event loop implementation builds them: one
call to the entry point from the module that holds them.  Here each class
also gets a check that its tests really ran on the loops they were given.
"""

import asyncio
import sys
import unittest
from unittest import mock

from asyncio_tests import _capabilities, _fixtures, _groups, make_test_cases

# What asyncio.EventLoop is, on Python 3.12 as well, which does not have that
# name yet.
_EventLoop = (
    asyncio.ProactorEventLoop if sys.platform == "win32" else asyncio.SelectorEventLoop
)


class StockLoop(_EventLoop):
    """A trivial subclass of the stock loop."""


# The proactor loop has no add_reader() and add_writer() before Python 3.16.
# Such a loop inherits the methods that raise NotImplementedError.
UNSUPPORTED = (
    ["add_reader"]
    if StockLoop.add_reader is asyncio.AbstractEventLoop.add_reader
    else []
)

# Before Python 3.15 the stock selector loop runs the protocol callbacks that
# follow resume_reading() in the context of the task that called it.  CPython
# fixed that in 3.15 only (gh-140947), and older interpreters get the test
# for it as a backport.  The proactor loop does not have the bug.
EXPECTED_FAILURES = (
    ["server_context.test_gh140947"]
    if sys.version_info < (3, 15) and sys.platform != "win32"
    else []
)


# The first Python version whose test_asyncio has the class of a group that
# this package has a copy of.
NATIVE_FROM = {
    "server_context": (3, 15),
    "server_context_ssl": (3, 15),
    "reader_writer": (3, 16, 0, "alpha", 4),
}


# @lat: [[self-tests#Real groups#The stock loops are checked for leftover file descriptors]]  # noqa: E501
def no_fd_registrations(loop):
    """What CPython's own test classes check on the stock loops."""
    if sys.platform == "win32":
        # ProactorEventLoopTests.assertNoFdRegistrations()
        registered, expected = loop._fd_polls, {}
    else:
        # ReaderWriterTestsMixin.assertNoFdRegistrations(): only the loop's
        # self-pipe is left.
        registered = {key.fd for key in loop._selector.get_map().values()}
        expected = {loop._ssock.fileno()}
    if registered != expected:
        raise AssertionError(f"file descriptors are still registered: {registered!r}")


# @lat: [[self-tests#Real groups#Every test runs on the factory's loops]]
class OnlyFactoryLoops:
    """Fail a test that created an event loop without asking the factory.

    Such a test passes on a stock loop whatever the factory returns, so its
    passing would say nothing about the loop under test.
    """

    def run(self, result=None):
        created = self._loops_created = []
        base_init = asyncio.BaseEventLoop.__init__

        def init(loop, *args, **kwargs):
            created.append(type(loop))
            base_init(loop, *args, **kwargs)

        with mock.patch.object(asyncio.BaseEventLoop, "__init__", init):
            return super().run(result)

    def tearDown(self):
        super().tearDown()
        self.assertEqual(
            set(self._loops_created),
            {StockLoop},
            "the test must create its loops with the factory, and only so",
        )


def only_factory_loops(cases):
    """Return *cases* with the check added to every class."""
    return {
        name: type(name, (OnlyFactoryLoops, cls), {"__module__": cls.__module__})
        for name, cls in cases.items()
    }


# Any failure in these classes is a bug in this package.
# @lat: [[self-tests#Real groups#Stock loop passes every group]]
globals().update(
    only_factory_loops(
        make_test_cases(
            StockLoop,
            prefix="Stock",
            unsupported=UNSUPPORTED,
            expected_failures=EXPECTED_FAILURES,
            no_fd_registrations=no_fd_registrations,
        )
    )
)


def group_tests(group):
    """Return the test names of one group."""
    cases = make_test_cases(StockLoop, skip_groups=_groups.GROUPS.keys() - {group})
    [cls] = cases.values()
    return unittest.defaultTestLoader.getTestCaseNames(cls)


class GroupTests(unittest.TestCase):
    # @lat: [[self-tests#Real groups#Every group resolves and has tests]]
    def test_groups_resolve(self):
        for group in _groups.GROUPS:
            with self.subTest(group=group):
                self.assertTrue(group_tests(group))

    # @lat: [[self-tests#Real groups#Every capability test exists]]
    def test_capability_tests_exist(self):
        for capability, entries in _capabilities.CAPABILITIES.items():
            for entry in entries:
                with self.subTest(capability=capability, entry=entry):
                    # An entry without a test name is a whole group.
                    group, _, name = entry.partition(".")
                    self.assertIn(group, _groups.GROUPS)
                    if name:
                        self.assertIn(name, group_tests(group))

    # @lat: [[self-tests#Real groups#The interpreter's class is used where it has one]]
    def test_native_classes(self):
        copies = {
            group for group, spec in _groups.GROUPS.items() if spec.backport is not None
        }
        self.assertEqual(copies, NATIVE_FROM.keys())
        for group, version in NATIVE_FROM.items():
            with self.subTest(group=group):
                cls = _groups.resolve_tests(_groups.GROUPS[group])
                is_copy = cls.__module__.startswith("asyncio_tests._backports.")
                if sys.version_info >= version:
                    self.assertFalse(is_copy)

    # @lat: [[self-tests#Real groups#The replaced test is the package's]]
    def test_replaced_test(self):
        for group in "server_context", "server_context_ssl":
            with self.subTest(group=group):
                [cls] = make_test_cases(
                    StockLoop, skip_groups=_groups.GROUPS.keys() - {group}
                ).values()
                self.assertIs(
                    cls.test_gh140947, _fixtures.ServerContextIsReading.test_gh140947
                )


if __name__ == "__main__":
    unittest.main()
