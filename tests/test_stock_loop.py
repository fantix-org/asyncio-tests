"""The real groups, run on a stand-in for a third-party loop.

This module is also what an event loop implementation's integration looks
like: one call to the entry point, with the classes it returns added to the
module's namespace.
"""
import asyncio
import sys
import unittest

from asyncio_tests import _capabilities, _groups, make_test_cases


class StockLoop(asyncio.EventLoop):
    """A trivial subclass of the stock loop."""


# On Windows the stock loop is the proactor loop, which has no add_reader()
# and add_writer().
UNSUPPORTED = ['add_reader'] if sys.platform == 'win32' else []

# Any failure in these classes is a bug in this package.
# @lat: [[self-tests#Real groups#Stock loop passes every group]]
globals().update(make_test_cases(
    StockLoop, prefix='Stock', unsupported=UNSUPPORTED))


def group_tests(group):
    """Return the test names of one group."""
    cases = make_test_cases(
        StockLoop, skip_groups=_groups.GROUPS.keys() - {group})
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
                    group, _, name = test_id.partition('.')
                    self.assertIn(group, _groups.GROUPS)
                    self.assertIn(name, group_tests(group))


if __name__ == '__main__':
    unittest.main()
