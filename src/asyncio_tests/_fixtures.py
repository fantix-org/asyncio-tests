"""Fixtures that correct CPython's test classes for use with any loop.

Each class is a mixin that goes ahead of the CPython classes it corrects in
the bases of a generated test case, as an override of its group.  They rely
on the loop seams that every generated class has, and import
``test.test_asyncio`` only while a test runs.
"""
import asyncio
import functools
import inspect
from unittest import mock

from . import _typedefs


# @lat: [[adapter#Overrides#Closing a loop that is not a BaseEventLoop]]
class CloseLoop:
    """Replace ``utils.TestCase.close_loop()``, which only works for a
    ``BaseEventLoop`` because it reads ``loop._default_executor``."""

    @staticmethod
    def close_loop(loop: asyncio.AbstractEventLoop) -> None:
        if isinstance(loop, asyncio.BaseEventLoop):
            from test.test_asyncio import utils

            utils.TestCase.close_loop(loop)
            return
        # The same with public API.  CPython's branch for a closed loop that
        # still holds an executor has no public equivalent.
        if not loop.is_closed():
            loop.run_until_complete(loop.shutdown_default_executor())
        loop.close()


# @lat: [[adapter#Overrides#Groups that leave the loop to their subclasses]]
class LoopSetUp:
    """Create the loop, for a shared class that leaves it to its subclasses.

    CPython's concrete classes do this with a hard-coded loop.  Requires
    ``test.test_asyncio.utils.TestCase`` among the bases.
    """

    def setUp(self):
        super().setUp()
        self.loop = self.new_loop()
        self.set_event_loop(self.loop)


# @lat: [[adapter#Overrides#A hard-coded loop in setUp]]
class SslSetUp:
    """Replace ``TestSSL.setUp()``, which ignores its own ``new_loop()``."""

    def setUp(self):
        from test.test_asyncio.test_ssl import TestSSL

        # What TestSSL.setUp() does, except for where the loop comes from.
        super(TestSSL, self).setUp()
        self.loop = self.new_loop()
        self.set_event_loop(self.loop)
        self.addCleanup(self.loop.close)


def _run(main: _typedefs.Coro[_typedefs.T], *, debug: bool | None = None, loop_factory: _typedefs.LoopFactory | None = None) -> _typedefs.T:
    # What asyncio.run() does from Python 3.12 on.  Its check for a running
    # loop is left to Runner.run(), which makes the same one.
    with asyncio.Runner(debug=debug, loop_factory=loop_factory) as runner:
        return runner.run(main)


# @lat: [[adapter#Overrides#Tests that call asyncio.run]]
class AsyncioRunFactory:
    """Make a bare ``asyncio.run(coro)`` in a test use the loop factory.

    Without a loop factory ``asyncio.run()`` creates a stock loop, so the
    test would not run on the loop under test at all.  Python 3.11 has no
    ``loop_factory`` parameter, so there ``asyncio.run()`` is replaced by
    one that has it.
    """

    def setUp(self) -> None:
        run = asyncio.run
        if 'loop_factory' not in inspect.signature(run).parameters:
            run = _run
        run = functools.partial(run, loop_factory=self.loop_factory)
        patcher = mock.patch.object(asyncio, 'run', run)
        patcher.start()
        self.addCleanup(patcher.stop)
        super().setUp()


# @lat: [[adapter#Overrides#Skips of the concrete classes]]
class NeedsSsl:
    """Skip the tests on an interpreter that has no ``ssl`` module."""

    def setUp(self) -> None:
        try:
            import ssl  # noqa: F401
        except ImportError:
            self.skipTest('No ssl module')
        super().setUp()


# @lat: [[adapter#Overrides#The SSL variant of server_context]]
class ServerSslContexts(NeedsSsl):
    """Run the ``ServerContextvarsTestCase`` tests over SSL."""

    def setUp(self) -> None:
        super().setUp()
        from test.test_asyncio import utils

        self.server_ssl_context = utils.simple_server_sslcontext()
        self.client_ssl_context = utils.simple_client_sslcontext()


# @lat: [[adapter#Overrides#A test that reads private transport attributes]]
class ServerContextIsReading:
    """Replace ``test_gh140947``, which reads private attributes of the
    stock transports, with the version in this package's copy."""

    def test_gh140947(self) -> None:
        from ._backports import server_context

        server_context.ServerContextvarsTestCase.test_gh140947(self)


# @lat: [[adapter#Overrides#The check for leftover file descriptors]]
class NoFdRegistrations:
    """Replace ``ReaderWriterTestsMixin.assertNoFdRegistrations()``, which
    reads private attributes of the stock selector loop.

    The check the caller gave to the entry point runs in its place.  Without
    one nothing is checked.
    """

    def assertNoFdRegistrations(self):
        if self.no_fd_registrations is not None:
            self.no_fd_registrations(self.loop)
