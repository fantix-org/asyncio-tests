"""The entry point's mechanics, checked on synthetic groups."""
import asyncio
import subprocess
import sys
import unittest
import warnings
from unittest import mock

from asyncio_tests import _capabilities, _fixtures, _groups, make_test_cases

from . import synthetic

# group name -> generated class name
SYNTHETIC_CLASSES = {
    'create_event_loop': 'CreateEventLoopTests',
    'new_loop': 'NewLoopTests',
    'loop_factory': 'LoopFactoryTests',
}
# 'feature' is needed by the failing test of every group, and by a test that
# does not exist on this "version".  'group_feature' is needed by all tests
# of one group.
SYNTHETIC_CAPABILITIES = {
    'feature': tuple(f'{group}.test_fail' for group in SYNTHETIC_CLASSES)
               + ('new_loop.test_gone',),
    'group_feature': ('new_loop',),
    'other_feature': (),
}
SYNTHETIC_GROUPS = {
    'create_event_loop': _groups.Group(
        f'{synthetic.__name__}:CreateEventLoopMixin', ('unittest:TestCase',)),
    'new_loop': _groups.Group(
        f'{synthetic.__name__}:NewLoopMixin', ('unittest:TestCase',)),
    'loop_factory': _groups.Group(f'{synthetic.__name__}:LoopFactoryTests'),
}


def run(cls):
    result = unittest.TestResult()
    unittest.defaultTestLoader.loadTestsFromTestCase(cls).run(result)
    return result


def run_one(test):
    result = unittest.TestResult()
    test.run(result)
    return result


def names(outcomes):
    """Return the sorted test method names in a TestResult list."""
    tests = (o[0] if isinstance(o, tuple) else o for o in outcomes)
    return sorted(test.id().rpartition('.')[2] for test in tests)


class MechanicsTests(unittest.TestCase):

    def setUp(self):
        for registry, synthetic_registry in [
            (_groups.GROUPS, SYNTHETIC_GROUPS),
            (_capabilities.CAPABILITIES, SYNTHETIC_CAPABILITIES),
        ]:
            patcher = mock.patch.dict(registry, synthetic_registry, clear=True)
            patcher.start()
            self.addCleanup(patcher.stop)
        synthetic.loops_used.clear()
        self.addCleanup(synthetic.loops_used.clear)
        self.loops_made = []

    def loop_factory(self):
        loop = asyncio.new_event_loop()
        self.loops_made.append(loop)
        return loop

    def each_group(self):
        for group, cls_name in SYNTHETIC_CLASSES.items():
            with self.subTest(group=group):
                yield group, cls_name

    # @lat: [[self-tests#Mechanics#Every seam gets the factory's loops]]
    def test_loop_seams(self):
        cases = make_test_cases(self.loop_factory)
        self.assertEqual(sorted(cases), sorted(SYNTHETIC_CLASSES.values()))
        for group, cls_name in self.each_group():
            del synthetic.loops_used[:], self.loops_made[:]
            result = run(cases[cls_name])
            self.assertEqual(result.testsRun, 2)
            self.assertEqual(names(result.failures), ['test_fail'])
            self.assertEqual(result.errors, [])
            self.assertEqual(len(self.loops_made), 2)
            self.assertEqual(synthetic.loops_used, self.loops_made)

    # @lat: [[self-tests#Mechanics#Fixture bases contribute no tests]]
    def test_fixture_bases(self):
        group = _groups.Group(
            f'{synthetic.__name__}:BorrowingMixin',
            (f'{synthetic.__name__}:CreateEventLoopMixin', 'unittest:TestCase'))
        # The tests of the fixture class are not tests of the group.
        with (mock.patch.dict(_groups.GROUPS, {'borrowing': group}, clear=True),
              self.assertWarnsRegex(
                  UserWarning, r"\['borrowing\.test_fail'\]")):
            cases = make_test_cases(
                self.loop_factory, skip_tests=['borrowing.test_fail'])
        [cls] = cases.values()
        self.assertEqual(
            unittest.defaultTestLoader.getTestCaseNames(cls), ['test_own'])
        result = run(cls)
        self.assertEqual(result.testsRun, 1)
        self.assertTrue(result.wasSuccessful())
        self.assertEqual(len(self.loops_made), 1)
        self.assertEqual(synthetic.loops_used, self.loops_made)

    # @lat: [[self-tests#Mechanics#Overrides come before the tests class]]
    def test_overrides(self):
        group = _groups.Group(
            f'{synthetic.__name__}:HardCodedLoopTests',
            overrides=(f'{synthetic.__name__}:SetUpOverride',))
        with mock.patch.dict(_groups.GROUPS, {'hard_coded': group}, clear=True):
            cases = make_test_cases(self.loop_factory)
        [cls] = cases.values()
        result = run(cls)
        self.assertEqual(result.testsRun, 1)
        self.assertTrue(result.wasSuccessful())
        self.assertEqual(len(self.loops_made), 1)
        self.assertEqual(synthetic.loops_used, self.loops_made)

    # @lat: [[self-tests#Mechanics#Classes are named and placed for the caller]]
    def test_generated_classes(self):
        cases = make_test_cases(self.loop_factory, prefix='My')
        self.assertEqual(
            sorted(cases),
            sorted('My' + name for name in SYNTHETIC_CLASSES.values()))
        for cls_name, cls in cases.items():
            with self.subTest(cls=cls_name):
                self.assertIsSubclass(cls, unittest.TestCase)
                self.assertEqual(cls.__name__, cls_name)
                self.assertEqual(cls.__qualname__, cls_name)
                self.assertEqual(cls.__module__, __name__)

    # @lat: [[self-tests#Mechanics#Skipped groups are left out]]
    def test_skip_groups(self):
        cases = make_test_cases(
            self.loop_factory, skip_groups=['new_loop', 'loop_factory'])
        self.assertEqual(list(cases), ['CreateEventLoopTests'])

    # @lat: [[self-tests#Mechanics#Groups of other Python versions are left out]]
    def test_other_versions(self):
        major, minor = sys.version_info[:2]
        future = (major, minor + 1)
        groups = {
            'old': SYNTHETIC_GROUPS['new_loop']._replace(since=(major, minor)),
            # Never resolved, so it need not exist.
            'new': _groups.Group('no.such.module:Tests', since=future),
        }
        with mock.patch.dict(_groups.GROUPS, groups, clear=True):
            self.assertEqual(list(make_test_cases(self.loop_factory)),
                             ['OldTests'])
            # The name is known, so it is not an error to skip the group.
            with warnings.catch_warnings():
                warnings.simplefilter('error')
                cases = make_test_cases(self.loop_factory, skip_groups=['new'])
            self.assertEqual(list(cases), ['OldTests'])
            # Its tests are unknown on this version, like any other.
            with self.assertWarnsRegex(UserWarning, r"\['new\.test_pass'\]"):
                make_test_cases(
                    self.loop_factory, expected_failures=['new.test_pass'])

    # @lat: [[self-tests#Mechanics#Unknown group is an error]]
    def test_unknown_group(self):
        with self.assertRaisesRegex(ValueError, r"\['no_such_group'\]"):
            make_test_cases(
                self.loop_factory, skip_groups=['new_loop', 'no_such_group'])

    # @lat: [[self-tests#Mechanics#Unsupported capability skips its tests]]
    def test_unsupported(self):
        with warnings.catch_warnings():
            warnings.simplefilter('error')
            cases = make_test_cases(
                self.loop_factory, unsupported=['feature'],
                # Skipping wins here as well.
                expected_failures=['new_loop.test_fail'])
        for group, cls_name in self.each_group():
            del synthetic.loops_used[:], self.loops_made[:]
            result = run(cases[cls_name])
            self.assertTrue(result.wasSuccessful())
            self.assertEqual(names(result.skipped), ['test_fail'])
            self.assertIn('does not support feature', result.skipped[0][1])
            self.assertEqual(result.expectedFailures, [])
            self.assertEqual(len(self.loops_made), 1)

    # @lat: [[self-tests#Mechanics#A capability can cover a whole group]]
    def test_unsupported_group(self):
        cases = make_test_cases(self.loop_factory, unsupported=['group_feature'])
        for group, cls_name in self.each_group():
            result = run(cases[cls_name])
            if group == 'new_loop':
                self.assertTrue(result.wasSuccessful())
                self.assertEqual(
                    names(result.skipped), ['test_fail', 'test_pass'])
                self.assertIn(
                    'does not support group_feature', result.skipped[0][1])
            else:
                self.assertEqual(names(result.failures), ['test_fail'])
                self.assertEqual(result.skipped, [])
        self.assertEqual(len(self.loops_made), 4)

    # @lat: [[self-tests#Mechanics#Supported capabilities change nothing]]
    def test_supported_by_default(self):
        cases = make_test_cases(self.loop_factory, unsupported=['other_feature'])
        for group, cls_name in self.each_group():
            result = run(cases[cls_name])
            self.assertEqual(names(result.failures), ['test_fail'])
            self.assertEqual(result.skipped, [])

    # @lat: [[self-tests#Mechanics#Unknown capability is an error]]
    def test_unknown_capability(self):
        with self.assertRaisesRegex(ValueError, r"\['no_such_feature'\]"):
            make_test_cases(
                self.loop_factory, unsupported=['feature', 'no_such_feature'])

    # @lat: [[self-tests#Mechanics#Skipped tests do not run]]
    def test_skip_tests(self):
        cases = make_test_cases(
            self.loop_factory,
            skip_tests=[f'{group}.test_fail' for group in SYNTHETIC_CLASSES])
        for group, cls_name in self.each_group():
            del synthetic.loops_used[:], self.loops_made[:]
            result = run(cases[cls_name])
            self.assertTrue(result.wasSuccessful())
            self.assertEqual(names(result.skipped), ['test_fail'])
            # Neither the test nor its setUp ran.
            self.assertEqual(len(self.loops_made), 1)
            self.assertEqual(synthetic.loops_used, self.loops_made)

    # @lat: [[self-tests#Mechanics#Expected failure absorbs a failing test]]
    def test_expected_failure(self):
        cases = make_test_cases(
            self.loop_factory,
            expected_failures=[
                f'{group}.test_fail' for group in SYNTHETIC_CLASSES])
        for group, cls_name in self.each_group():
            result = run(cases[cls_name])
            self.assertTrue(result.wasSuccessful())
            self.assertEqual(names(result.expectedFailures), ['test_fail'])
            self.assertEqual(result.failures, [])

    # @lat: [[self-tests#Mechanics#Passing expected failure fails the run]]
    def test_unexpected_success(self):
        cases = make_test_cases(
            self.loop_factory,
            expected_failures=[
                f'{group}.test_pass' for group in SYNTHETIC_CLASSES])
        for group, cls_name in self.each_group():
            del synthetic.loops_used[:]
            result = run(cases[cls_name])
            self.assertFalse(result.wasSuccessful())
            self.assertEqual(names(result.unexpectedSuccesses), ['test_pass'])
            self.assertEqual(names(result.failures), ['test_fail'])
            # The test body really ran, on both the sync and async paths.
            self.assertEqual(len(synthetic.loops_used), 2)

    # @lat: [[self-tests#Mechanics#Skip wins over expected failure]]
    def test_skip_wins(self):
        ids = [f'{group}.test_fail' for group in SYNTHETIC_CLASSES]
        cases = make_test_cases(
            self.loop_factory, expected_failures=ids, skip_tests=ids)
        for group, cls_name in self.each_group():
            result = run(cases[cls_name])
            self.assertEqual(names(result.skipped), ['test_fail'])
            self.assertEqual(result.expectedFailures, [])

    # @lat: [[self-tests#Mechanics#Marking does not leak into the source classes]]
    def test_marking_does_not_leak(self):
        make_test_cases(
            self.loop_factory,
            expected_failures=[
                f'{group}.test_fail' for group in SYNTHETIC_CLASSES],
            skip_tests=[f'{group}.test_pass' for group in SYNTHETIC_CLASSES])
        cases = make_test_cases(self.loop_factory)
        for group, cls_name in self.each_group():
            result = run(cases[cls_name])
            self.assertEqual(names(result.failures), ['test_fail'])
            self.assertEqual(result.skipped, [])
            self.assertEqual(result.expectedFailures, [])

    # @lat: [[self-tests#Mechanics#Unknown test ID warns]]
    def test_unknown_test_id(self):
        with self.assertWarnsRegex(UserWarning, 'no such loop tests') as cm:
            cases = make_test_cases(
                self.loop_factory,
                expected_failures=['new_loop.test_fail',
                                   'new_loop.test_no_such_test'],
                skip_tests=['no_such_group.test_pass'])
        self.assertEqual(cm.filename, __file__)
        message = str(cm.warning)
        self.assertIn("'new_loop.test_no_such_test'", message)
        self.assertIn("'no_such_group.test_pass'", message)
        self.assertNotIn("'new_loop.test_fail'", message)
        self.assertEqual(sorted(cases), sorted(SYNTHETIC_CLASSES.values()))

    # @lat: [[self-tests#Mechanics#IDs in skipped groups do not warn]]
    def test_ids_in_skipped_groups(self):
        with warnings.catch_warnings():
            warnings.simplefilter('error')
            make_test_cases(
                self.loop_factory,
                skip_groups=['new_loop'],
                expected_failures=['new_loop.test_fail',
                                   'create_event_loop.test_fail'],
                skip_tests=['new_loop.test_no_such_test'])


class FixtureTests(unittest.TestCase):

    # @lat: [[self-tests#Mechanics#Tests are skipped without the ssl module]]
    def test_needs_ssl(self):
        ran = []

        class Tests(_fixtures.NeedsSsl, unittest.TestCase):

            def setUp(self):
                super().setUp()
                ran.append('setUp')

            def test(self):
                ran.append('test')

        # None in sys.modules makes the import fail.
        with mock.patch.dict(sys.modules, {'ssl': None}):
            result = run(Tests)
        self.assertTrue(result.wasSuccessful())
        self.assertEqual(len(result.skipped), 1)
        self.assertEqual(result.skipped[0][1], 'No ssl module')
        self.assertEqual(ran, [])

        result = run(Tests)
        self.assertTrue(result.wasSuccessful())
        self.assertEqual(result.skipped, [])
        self.assertEqual(ran, ['setUp', 'test'])


    # @lat: [[self-tests#Mechanics#Any loop can be closed]]
    def test_close_loop(self):
        close_loop = _fixtures.CloseLoop.close_loop

        class Loop:
            """Not a BaseEventLoop, so it has no _default_executor."""

            def __init__(self, closed):
                self.closed = closed
                self.calls = []

            def is_closed(self):
                return self.closed

            def shutdown_default_executor(self):
                return 'shutdown'

            def run_until_complete(self, awaitable):
                self.calls.append(('run_until_complete', awaitable))

            def close(self):
                self.calls.append('close')

        loop = Loop(closed=False)
        close_loop(loop)
        self.assertEqual(
            loop.calls, [('run_until_complete', 'shutdown'), 'close'])

        loop = Loop(closed=True)
        close_loop(loop)
        self.assertEqual(loop.calls, ['close'])

        # A stock loop is left to CPython's own method.
        from test.test_asyncio import utils

        loop = asyncio.new_event_loop()
        self.addCleanup(loop.close)
        with mock.patch.object(utils.TestCase, 'close_loop') as cpython:
            close_loop(loop)
        cpython.assert_called_once_with(loop)
        self.assertFalse(loop.is_closed())

    # @lat: [[self-tests#Mechanics#Proactor loops are checked their own way]]
    def test_proactor_fd_registrations(self):
        calls = []

        class Loop:

            def __init__(self):
                self._fd_polls = {}

        class Base(unittest.TestCase):

            def assertNoFdRegistrations(self):
                calls.append('selector')

        class Tests(_fixtures.ProactorFdRegistrations, Base):

            def test(self):
                self.assertNoFdRegistrations()

        test = Tests('test')
        test.loop = Loop()
        # Not a proactor loop, and off Windows there is no such class.
        with mock.patch.object(asyncio, 'ProactorEventLoop', int, create=True):
            self.assertTrue(run_one(test).wasSuccessful())
        self.assertEqual(calls, ['selector'])

        with mock.patch.object(asyncio, 'ProactorEventLoop', Loop, create=True):
            self.assertTrue(run_one(test).wasSuccessful())
            test.loop._fd_polls = {5: 'poll'}
            self.assertEqual(len(run_one(test).failures), 1)
        self.assertEqual(calls, ['selector'])


class ImportTests(unittest.TestCase):

    # @lat: [[self-tests#Mechanics#Importing the package does not import the tests]]
    def test_import_is_lazy(self):
        code = ('import sys, asyncio_tests; '
                'print("test.test_asyncio" in sys.modules)')
        proc = subprocess.run([sys.executable, '-c', code], check=True,
                              capture_output=True, text=True)
        self.assertEqual(proc.stdout.strip(), 'False')


if __name__ == '__main__':
    unittest.main()
