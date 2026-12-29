"""The registry of test groups."""
import importlib
import sys
import typing


class Group(typing.NamedTuple):
    """How the test case of one group is put together.

    Classes are written as 'module:qualname' strings, so that importing this
    package never imports ``test.test_asyncio``, which is missing from some
    Python distributions and raises ``unittest.SkipTest`` on platforms
    without working sockets.

    The generated class has the bases *overrides*, *tests*, *bases*, in
    that order.
    """

    # The class whose tests make up the group.
    tests: str
    # What that class needs below it.  Tests defined here are left out.
    bases: tuple = ()
    # Fixtures of this package that correct the classes above, see
    # ``_fixtures``.
    overrides: tuple = ()
    # The first Python version that has the tests, as a tuple to compare
    # with ``sys.version_info``.
    since: tuple = ()


_TESTCASE = 'unittest:TestCase'
# CPython's base class for asyncio tests.
_ASYNCIO_TESTCASE = 'test.test_asyncio.utils:TestCase'
# The class that creates and closes the loop of the test_events mixins.
_EVENTS_MIXIN = 'test.test_asyncio.test_events:EventLoopTestsMixin'
# Goes with every group that has _ASYNCIO_TESTCASE among its bases.
_CLOSE_LOOP = 'asyncio_tests._fixtures:CloseLoop'

# group name -> Group.  Group names are the stable identifiers; the classes
# and modules behind them are free to change between Python versions.
# @lat: [[adapter#Groups]]
GROUPS = {
    'events': Group(_EVENTS_MIXIN, (_ASYNCIO_TESTCASE,),
                    overrides=(_CLOSE_LOOP,)),
    # Like subprocess_protocol below, the mixin is only ever combined with
    # EventLoopTestsMixin.
    'reader_writer': Group(
        'test.test_asyncio.test_events:ReaderWriterTestsMixin',
        (_EVENTS_MIXIN, _ASYNCIO_TESTCASE),
        overrides=('asyncio_tests._fixtures:ProactorFdRegistrations',
                   _CLOSE_LOOP),
        since=(3, 16)),
    'subprocess_protocol': Group(
        'test.test_asyncio.test_events:SubprocessTestsMixin',
        (_EVENTS_MIXIN, _ASYNCIO_TESTCASE),
        overrides=(_CLOSE_LOOP,)),
    'sock': Group('test.test_asyncio.test_sock_lowlevel:BaseSockTestsMixin',
                  (_ASYNCIO_TESTCASE,),
                  overrides=(_CLOSE_LOOP,)),
    'sendfile': Group('test.test_asyncio.test_sendfile:SendfileTestsBase',
                      (_ASYNCIO_TESTCASE,),
                      overrides=(_CLOSE_LOOP,)),
    'buffered_proto': Group(
        'test.test_asyncio.test_buffered_proto:BaseTestBufferedProtocol',
        (_TESTCASE,)),
    'start_server': Group('test.test_asyncio.test_server:BaseStartServer',
                          (_TESTCASE,)),
    'start_tls': Group('test.test_asyncio.test_sslproto:BaseStartTLS',
                       (_TESTCASE,),
                       overrides=('asyncio_tests._fixtures:NeedsSsl',)),
    # TestSSL is itself a subclass of _ASYNCIO_TESTCASE.
    'ssl': Group('test.test_asyncio.test_ssl:TestSSL',
                 overrides=('asyncio_tests._fixtures:SslSetUp', _CLOSE_LOOP)),
    'server_context': Group(
        'test.test_asyncio.test_server_context:ServerContextvarsTestCase',
        (_TESTCASE,)),
    'server_context_ssl': Group(
        'test.test_asyncio.test_server_context:ServerContextvarsTestCase',
        (_TESTCASE,),
        overrides=('asyncio_tests._fixtures:ServerSslContexts',)),
    'subprocess': Group(
        'test.test_asyncio.test_subprocess:SubprocessMixin',
        (_ASYNCIO_TESTCASE,),
        overrides=('asyncio_tests._fixtures:AsyncioRunFactory',
                   'asyncio_tests._fixtures:LoopSetUp',
                   _CLOSE_LOOP)),
    # Based on IsolatedAsyncioTestCase, so it needs no separate base.
    'locks': Group('test.test_asyncio.test_locks:LockTests'),
}


# @lat: [[versions#Groups by version]]
def available():
    """Return the groups that exist on the running interpreter."""
    return {name: group for name, group in GROUPS.items()
            if sys.version_info >= group.since}


def resolve(ref):
    """Return the object named by a 'module:qualname' reference."""
    module, _, qualname = ref.partition(':')
    obj = importlib.import_module(module)
    for name in qualname.split('.'):
        obj = getattr(obj, name)
    return obj
