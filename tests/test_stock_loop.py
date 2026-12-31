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


# On Windows the stock loop is the proactor loop, which has no add_reader()
# and add_writer().
UNSUPPORTED = ["add_reader"] if sys.platform == "win32" else []

# Before Python 3.15 the stock selector loop runs the protocol callbacks that
# follow resume_reading() in the context of the task that called it.  CPython
# fixed that in 3.15 only (gh-140947), and older interpreters get the test
# for it as a backport.  The proactor loop does not have the bug.
EXPECTED_FAILURES = (
    ["server_context.test_gh140947"]
    if sys.version_info < (3, 15) and sys.platform != "win32"
    else []
)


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
        for capability, test_ids in _capabilities.CAPABILITIES.items():
            for test_id in test_ids:
                with self.subTest(capability=capability, test=test_id):
                    group, _, name = test_id.partition(".")
                    self.assertIn(group, _groups.GROUPS)
                    self.assertIn(name, group_tests(group))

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
