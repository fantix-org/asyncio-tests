"""Synthetic test classes for checking the entry point's mechanics.

There is one class per way in which CPython's shared tests obtain their loop.
Each has a test that passes and a test that fails, and records the loop that
every test ran on.  The module is not named ``test_*``, so no test runner
collects it.
"""
import asyncio
import unittest

# The loops the tests below ran on, in order.
loops_used = []


class _LoopTests:

    def test_pass(self):
        loops_used.append(self.loop)

    def test_fail(self):
        loops_used.append(self.loop)
        self.fail('synthetic failure')


class CreateEventLoopMixin(_LoopTests):
    """Gets its loop the way ``test_events.EventLoopTestsMixin`` does."""

    def create_event_loop(self):
        raise NotImplementedError

    def setUp(self):
        super().setUp()
        self.loop = self.create_event_loop()
        self.addCleanup(self.loop.close)


class NewLoopMixin(_LoopTests):
    """Gets its loop the way ``functional.FunctionalTestCaseMixin`` does."""

    def new_loop(self):
        raise NotImplementedError

    def setUp(self):
        super().setUp()
        self.loop = self.new_loop()
        self.addCleanup(self.loop.close)


class LoopFactoryTests(unittest.IsolatedAsyncioTestCase):
    """Gets its loop the way ``test_locks.LockTests`` does."""

    async def test_pass(self):
        loops_used.append(asyncio.get_running_loop())

    async def test_fail(self):
        loops_used.append(asyncio.get_running_loop())
        self.fail('synthetic failure')
