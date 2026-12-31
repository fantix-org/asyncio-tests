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
    "create_event_loop": "CreateEventLoopTests",
    "new_loop": "NewLoopTests",
    "loop_factory": "LoopFactoryTests",
}
# 'feature' is needed by the failing test of every group, and by a test that
# does not exist on this "version".
SYNTHETIC_CAPABILITIES = {
    "feature": (
        *tuple(f"{group}.test_fail" for group in SYNTHETIC_CLASSES),
        "new_loop.test_gone",
    ),
    "other_feature": (),
    # Needed by every test of one group.
    "group_feature": ("loop_factory",),
}
SYNTHETIC_GROUPS = {
    "create_event_loop": _groups.Group(
        f"{synthetic.__name__}:CreateEventLoopMixin", ("unittest:TestCase",)
    ),
    "new_loop": _groups.Group(
        f"{synthetic.__name__}:NewLoopMixin", ("unittest:TestCase",)
    ),
    "loop_factory": _groups.Group(f"{synthetic.__name__}:LoopFactoryTests"),
}


def run(cls):
    result = unittest.TestResult()
    unittest.defaultTestLoader.loadTestsFromTestCase(cls).run(result)
    return result


def names(outcomes):
    """Return the sorted test method names in a TestResult list."""
    tests = (o[0] if isinstance(o, tuple) else o for o in outcomes)
    return sorted(test.id().rpartition(".")[2] for test in tests)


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
            self.assertEqual(names(result.failures), ["test_fail"])
            self.assertEqual(result.errors, [])
            self.assertEqual(len(self.loops_made), 2)
            self.assertEqual(synthetic.loops_used, self.loops_made)

    # @lat: [[self-tests#Mechanics#The runner is replaced only where unittest needs it]]
    def test_runner_seam(self):
        cases = make_test_cases(self.loop_factory)
        has_seam = hasattr(unittest.IsolatedAsyncioTestCase, "loop_factory")
        for group, cls_name in self.each_group():
            needed = group == "loop_factory" and not has_seam
            self.assertEqual("_setupAsyncioRunner" in vars(cases[cls_name]), needed)

    # @lat: [[self-tests#Mechanics#Fixture bases contribute no tests]]
    def test_fixture_bases(self):
        group = _groups.Group(
            f"{synthetic.__name__}:BorrowingMixin",
            (f"{synthetic.__name__}:CreateEventLoopMixin", "unittest:TestCase"),
        )
        # The tests of the fixture class are not tests of the group.
        with (
            mock.patch.dict(_groups.GROUPS, {"borrowing": group}, clear=True),
            self.assertWarnsRegex(UserWarning, r"\['borrowing\.test_fail'\]"),
        ):
            cases = make_test_cases(
                self.loop_factory, skip_tests=["borrowing.test_fail"]
            )
        [cls] = cases.values()
        self.assertEqual(unittest.defaultTestLoader.getTestCaseNames(cls), ["test_own"])
        result = run(cls)
        self.assertEqual(result.testsRun, 1)
        self.assertTrue(result.wasSuccessful())
        self.assertEqual(len(self.loops_made), 1)
        self.assertEqual(synthetic.loops_used, self.loops_made)

    # @lat: [[self-tests#Mechanics#Overrides come before the tests class]]
    def test_overrides(self):
        group = _groups.Group(
            f"{synthetic.__name__}:HardCodedLoopTests",
            overrides=(f"{synthetic.__name__}:SetUpOverride",),
        )
        with mock.patch.dict(_groups.GROUPS, {"hard_coded": group}, clear=True):
            cases = make_test_cases(self.loop_factory)
        [cls] = cases.values()
        result = run(cls)
        self.assertEqual(result.testsRun, 1)
        self.assertTrue(result.wasSuccessful())
        self.assertEqual(len(self.loops_made), 1)
        self.assertEqual(synthetic.loops_used, self.loops_made)

    # @lat: [[self-tests#Mechanics#A backport stands in for a missing class]]
    def test_backport(self):
        native = f"{synthetic.__name__}:NewLoopMixin"
        missing = f"{synthetic.__name__}_missing:NewLoopMixin"
        other = f"{synthetic.__name__}:BorrowingMixin"
        bases = ("unittest:TestCase",)

        def test_names(group):
            with mock.patch.dict(_groups.GROUPS, {"group": group}, clear=True):
                [cls] = make_test_cases(self.loop_factory).values()
            return unittest.defaultTestLoader.getTestCaseNames(cls)

        # The copy is used where the module of the tests is missing.
        self.assertEqual(
            test_names(_groups.Group(missing, bases, backport=native)),
            ["test_fail", "test_pass"],
        )
        # The interpreter's own class wins where it exists.
        self.assertEqual(
            test_names(_groups.Group(native, bases, backport=other)),
            ["test_fail", "test_pass"],
        )
        # Without a copy the missing module is the caller's to see.
        with self.assertRaises(ModuleNotFoundError):
            test_names(_groups.Group(missing, bases))
        # The copy is also used where the module is there without the class.
        no_class = f"{synthetic.__name__}:NoSuchClass"
        self.assertEqual(
            test_names(_groups.Group(no_class, bases, backport=native)),
            ["test_fail", "test_pass"],
        )
        # Without a copy the missing class is the caller's to see.
        with self.assertRaises(AttributeError):
            test_names(_groups.Group(no_class, bases))
        # A copy does not hide a missing parent package, nor an error raised
        # while the module of the tests is being imported.
        with self.assertRaises(ModuleNotFoundError):
            test_names(
                _groups.Group(
                    "no_such_package.synthetic:NewLoopMixin", bases, backport=native
                )
            )
        with (
            mock.patch.object(
                _groups.importlib,
                "import_module",
                side_effect=AttributeError("while importing"),
            ),
            self.assertRaisesRegex(AttributeError, "while importing"),
        ):
            test_names(_groups.Group(native, bases, backport=other))

    # @lat: [[self-tests#Mechanics#The caller checks for leftover file descriptors]]
    def test_no_fd_registrations(self):
        group = _groups.Group(
            f"{synthetic.__name__}:FdCheckMixin",
            (f"{synthetic.__name__}:CreateEventLoopMixin", "unittest:TestCase"),
            overrides=("asyncio_tests._fixtures:NoFdRegistrations",),
        )
        checked = []

        def leftover(loop):
            checked.append(loop)
            raise AssertionError("still registered")

        def result_of(**kwargs):
            del checked[:], self.loops_made[:]
            with mock.patch.dict(_groups.GROUPS, {"fd": group}, clear=True):
                [cls] = make_test_cases(self.loop_factory, **kwargs).values()
            return run(cls)

        # Without a check from the caller nothing is checked, and CPython's
        # own check, which no loop here could pass, does not run.
        result = result_of()
        self.assertEqual(result.testsRun, 1)
        self.assertTrue(result.wasSuccessful())
        # The caller's check gets the loop of the test.
        result = result_of(no_fd_registrations=checked.append)
        self.assertTrue(result.wasSuccessful())
        self.assertEqual(checked, self.loops_made)
        self.assertEqual(len(checked), 1)
        # What it raises fails the test.
        result = result_of(no_fd_registrations=leftover)
        self.assertEqual(names(result.failures), ["test_check"])
        self.assertEqual(result.errors, [])
        self.assertEqual(checked, self.loops_made)

    # @lat: [[self-tests#Mechanics#Classes are named and placed for the caller]]
    def test_generated_classes(self):
        cases = make_test_cases(self.loop_factory, prefix="My")
        self.assertEqual(
            sorted(cases), sorted("My" + name for name in SYNTHETIC_CLASSES.values())
        )
        for cls_name, cls in cases.items():
            with self.subTest(cls=cls_name):
                self.assertTrue(issubclass(cls, unittest.TestCase))
                self.assertEqual(cls.__name__, cls_name)
                self.assertEqual(cls.__qualname__, cls_name)
                self.assertEqual(cls.__module__, __name__)

    # @lat: [[self-tests#Mechanics#Skipped groups are left out]]
    def test_skip_groups(self):
        cases = make_test_cases(
            self.loop_factory, skip_groups=["new_loop", "loop_factory"]
        )
        self.assertEqual(list(cases), ["CreateEventLoopTests"])

    # @lat: [[self-tests#Mechanics#Unknown group is an error]]
    def test_unknown_group(self):
        with self.assertRaisesRegex(ValueError, r"\['no_such_group'\]"):
            make_test_cases(
                self.loop_factory, skip_groups=["new_loop", "no_such_group"]
            )

    # @lat: [[self-tests#Mechanics#Unsupported capability skips its tests]]
    def test_unsupported(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            cases = make_test_cases(
                self.loop_factory,
                unsupported=["feature"],
                # Skipping wins here as well.
                expected_failures=["new_loop.test_fail"],
            )
        for group, cls_name in self.each_group():
            del synthetic.loops_used[:], self.loops_made[:]
            result = run(cases[cls_name])
            self.assertTrue(result.wasSuccessful())
            self.assertEqual(names(result.skipped), ["test_fail"])
            self.assertIn("does not support feature", result.skipped[0][1])
            self.assertEqual(result.expectedFailures, [])
            self.assertEqual(len(self.loops_made), 1)

    # @lat: [[self-tests#Mechanics#A capability can need a whole group]]
    def test_unsupported_group(self):
        cases = make_test_cases(
            self.loop_factory,
            unsupported=["group_feature"],
            expected_failures=["loop_factory.test_fail"],
        )
        for group, cls_name in self.each_group():
            del self.loops_made[:]
            result = run(cases[cls_name])
            if group != "loop_factory":
                self.assertEqual(result.skipped, [])
                continue
            self.assertTrue(result.wasSuccessful())
            self.assertEqual(names(result.skipped), ["test_fail", "test_pass"])
            for _, reason in result.skipped:
                self.assertIn("does not support group_feature", reason)
            self.assertEqual(result.expectedFailures, [])
            self.assertEqual(self.loops_made, [])

    # @lat: [[self-tests#Mechanics#Supported capabilities change nothing]]
    def test_supported_by_default(self):
        cases = make_test_cases(self.loop_factory, unsupported=["other_feature"])
        for group, cls_name in self.each_group():
            result = run(cases[cls_name])
            self.assertEqual(names(result.failures), ["test_fail"])
            self.assertEqual(result.skipped, [])

    # @lat: [[self-tests#Mechanics#Unknown capability is an error]]
    def test_unknown_capability(self):
        with self.assertRaisesRegex(ValueError, r"\['no_such_feature'\]"):
            make_test_cases(
                self.loop_factory, unsupported=["feature", "no_such_feature"]
            )

    # @lat: [[self-tests#Mechanics#Skipped tests do not run]]
    def test_skip_tests(self):
        cases = make_test_cases(
            self.loop_factory,
            skip_tests=[f"{group}.test_fail" for group in SYNTHETIC_CLASSES],
        )
        for group, cls_name in self.each_group():
            del synthetic.loops_used[:], self.loops_made[:]
            result = run(cases[cls_name])
            self.assertTrue(result.wasSuccessful())
            self.assertEqual(names(result.skipped), ["test_fail"])
            # Neither the test nor its setUp ran.
            self.assertEqual(len(self.loops_made), 1)
            self.assertEqual(synthetic.loops_used, self.loops_made)

    # @lat: [[self-tests#Mechanics#Expected failure absorbs a failing test]]
    def test_expected_failure(self):
        cases = make_test_cases(
            self.loop_factory,
            expected_failures=[f"{group}.test_fail" for group in SYNTHETIC_CLASSES],
        )
        for group, cls_name in self.each_group():
            result = run(cases[cls_name])
            self.assertTrue(result.wasSuccessful())
            self.assertEqual(names(result.expectedFailures), ["test_fail"])
            self.assertEqual(result.failures, [])

    # @lat: [[self-tests#Mechanics#Passing expected failure fails the run]]
    def test_unexpected_success(self):
        cases = make_test_cases(
            self.loop_factory,
            expected_failures=[f"{group}.test_pass" for group in SYNTHETIC_CLASSES],
        )
        for group, cls_name in self.each_group():
            del synthetic.loops_used[:]
            result = run(cases[cls_name])
            self.assertFalse(result.wasSuccessful())
            self.assertEqual(names(result.unexpectedSuccesses), ["test_pass"])
            self.assertEqual(names(result.failures), ["test_fail"])
            # The test body really ran, on both the sync and async paths.
            self.assertEqual(len(synthetic.loops_used), 2)

    # @lat: [[self-tests#Mechanics#Skip wins over expected failure]]
    def test_skip_wins(self):
        ids = [f"{group}.test_fail" for group in SYNTHETIC_CLASSES]
        cases = make_test_cases(
            self.loop_factory, expected_failures=ids, skip_tests=ids
        )
        for group, cls_name in self.each_group():
            result = run(cases[cls_name])
            self.assertEqual(names(result.skipped), ["test_fail"])
            self.assertEqual(result.expectedFailures, [])

    # @lat: [[self-tests#Mechanics#Marking does not leak into the source classes]]
    def test_marking_does_not_leak(self):
        make_test_cases(
            self.loop_factory,
            expected_failures=[f"{group}.test_fail" for group in SYNTHETIC_CLASSES],
            skip_tests=[f"{group}.test_pass" for group in SYNTHETIC_CLASSES],
        )
        cases = make_test_cases(self.loop_factory)
        for group, cls_name in self.each_group():
            result = run(cases[cls_name])
            self.assertEqual(names(result.failures), ["test_fail"])
            self.assertEqual(result.skipped, [])
            self.assertEqual(result.expectedFailures, [])

    # @lat: [[self-tests#Mechanics#Unknown test ID warns]]
    def test_unknown_test_id(self):
        with self.assertWarnsRegex(UserWarning, "no such loop tests") as cm:
            cases = make_test_cases(
                self.loop_factory,
                expected_failures=["new_loop.test_fail", "new_loop.test_no_such_test"],
                skip_tests=["no_such_group.test_pass"],
            )
        self.assertEqual(cm.filename, __file__)
        message = str(cm.warning)
        self.assertIn("'new_loop.test_no_such_test'", message)
        self.assertIn("'no_such_group.test_pass'", message)
        self.assertNotIn("'new_loop.test_fail'", message)
        self.assertEqual(sorted(cases), sorted(SYNTHETIC_CLASSES.values()))

    # @lat: [[self-tests#Mechanics#IDs in skipped groups do not warn]]
    def test_ids_in_skipped_groups(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            make_test_cases(
                self.loop_factory,
                skip_groups=["new_loop"],
                expected_failures=["new_loop.test_fail", "create_event_loop.test_fail"],
                skip_tests=["new_loop.test_no_such_test"],
            )


class FixtureTests(unittest.TestCase):
    # @lat: [[self-tests#Mechanics#Tests are skipped without the ssl module]]
    def test_needs_ssl(self):
        ran = []

        class Tests(_fixtures.NeedsSsl, unittest.TestCase):
            def setUp(self):
                super().setUp()
                ran.append("setUp")

            def test(self):
                ran.append("test")

        # None in sys.modules makes the import fail.
        with mock.patch.dict(sys.modules, {"ssl": None}):
            result = run(Tests)
        self.assertTrue(result.wasSuccessful())
        self.assertEqual(len(result.skipped), 1)
        self.assertEqual(result.skipped[0][1], "No ssl module")
        self.assertEqual(ran, [])

        result = run(Tests)
        self.assertTrue(result.wasSuccessful())
        self.assertEqual(result.skipped, [])
        self.assertEqual(ran, ["setUp", "test"])

    # @lat: [[self-tests#Mechanics#asyncio.run takes the loop factory on every version]]
    def test_asyncio_run_factory(self):
        made = []
        ran_on = []

        def factory():
            loop = asyncio.new_event_loop()
            made.append(loop)
            return loop

        async def main():
            ran_on.append(asyncio.get_running_loop())
            return "result"

        class Tests(_fixtures.AsyncioRunFactory, unittest.TestCase):
            loop_factory = staticmethod(factory)

            def test(self):
                # The way a subprocess test calls it, and the way the
                # server_context tests do.
                self.assertEqual(asyncio.run(main()), "result")
                self.assertEqual(
                    asyncio.run(main(), loop_factory=self.loop_factory), "result"
                )

        original = asyncio.run
        result = run(Tests)
        self.assertTrue(result.wasSuccessful(), result.errors + result.failures)
        self.assertEqual(len(made), 2)
        self.assertEqual(ran_on, made)
        self.assertIs(asyncio.run, original)

        # What stands in for asyncio.run() on Python 3.11.
        del made[:], ran_on[:]
        self.assertEqual(_fixtures._run(main(), loop_factory=factory), "result")
        self.assertEqual(len(made), 1)
        self.assertEqual(ran_on, made)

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
                return "shutdown"

            def run_until_complete(self, awaitable):
                self.calls.append(("run_until_complete", awaitable))

            def close(self):
                self.calls.append("close")

        loop = Loop(closed=False)
        close_loop(loop)
        self.assertEqual(loop.calls, [("run_until_complete", "shutdown"), "close"])

        loop = Loop(closed=True)
        close_loop(loop)
        self.assertEqual(loop.calls, ["close"])

        # A stock loop is left to CPython's own method.
        from test.test_asyncio import utils

        loop = asyncio.new_event_loop()
        self.addCleanup(loop.close)
        with mock.patch.object(utils.TestCase, "close_loop") as cpython:
            close_loop(loop)
        cpython.assert_called_once_with(loop)
        self.assertFalse(loop.is_closed())


class ImportTests(unittest.TestCase):
    # @lat: [[self-tests#Mechanics#Importing the package does not import the tests]]
    def test_import_is_lazy(self):
        code = 'import sys, asyncio_tests; print("test.test_asyncio" in sys.modules)'
        proc = subprocess.run(
            [sys.executable, "-c", code], check=True, capture_output=True, text=True
        )
        self.assertEqual(proc.stdout.strip(), "False")


if __name__ == "__main__":
    unittest.main()
