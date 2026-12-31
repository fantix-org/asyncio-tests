"""The registry of test groups."""
import importlib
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
    bases: tuple[typing.Any, ...] = ()
    # Fixtures of this package that correct the classes above, see
    # ``_fixtures``.
    overrides: tuple[typing.Any, ...] = ()
    # This package's copy of *tests*, for interpreters that do not have it.
    backport: str | None = None


_TESTCASE = 'unittest:TestCase'
# CPython's base class for asyncio tests.
_ASYNCIO_TESTCASE = 'test.test_asyncio.utils:TestCase'
# The class that creates and closes the loop of the test_events mixins.
_EVENTS_MIXIN = 'test.test_asyncio.test_events:EventLoopTestsMixin'
# Goes with every group that has _ASYNCIO_TESTCASE among its bases.
_CLOSE_LOOP = 'asyncio_tests._fixtures:CloseLoop'
# Added in Python 3.15, so older interpreters get the copy.
_SERVER_CONTEXT = {
    'tests': 'test.test_asyncio.test_server_context:ServerContextvarsTestCase',
    'bases': (_TESTCASE,),
    'backport': 'asyncio_tests._backports.server_context'
                ':ServerContextvarsTestCase',
}
_IS_READING = 'asyncio_tests._fixtures:ServerContextIsReading'
_NO_FD_REGISTRATIONS = 'asyncio_tests._fixtures:NoFdRegistrations'
_ASYNCIO_RUN = 'asyncio_tests._fixtures:AsyncioRunFactory'

# group name -> Group.  Group names are the stable identifiers; the classes
# and modules behind them are free to change between Python versions.
# @lat: [[adapter#Groups]]
GROUPS = {
    'events': Group(_EVENTS_MIXIN, (_ASYNCIO_TESTCASE,),
                    overrides=(_CLOSE_LOOP,)),
    # The mixin is only ever combined with EventLoopTestsMixin.
    'subprocess_protocol': Group(
        'test.test_asyncio.test_events:SubprocessTestsMixin',
        (_EVENTS_MIXIN, _ASYNCIO_TESTCASE),
        overrides=(_CLOSE_LOOP,)),
    # Added in Python 3.16, so older interpreters get the copy.  Like
    # SubprocessTestsMixin it has no setUp of its own.
    'reader_writer': Group(
        'test.test_asyncio.test_events:ReaderWriterTestsMixin',
        (_EVENTS_MIXIN, _ASYNCIO_TESTCASE),
        overrides=(_NO_FD_REGISTRATIONS, _CLOSE_LOOP),
        backport='asyncio_tests._backports.reader_writer'
                 ':ReaderWriterTestsMixin'),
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
    # The class calls asyncio.run() with a loop factory, which Python 3.11
    # does not take.
    'server_context': Group(
        **_SERVER_CONTEXT, overrides=(_ASYNCIO_RUN, _IS_READING)),
    'server_context_ssl': Group(
        **_SERVER_CONTEXT,
        overrides=('asyncio_tests._fixtures:ServerSslContexts',
                   _ASYNCIO_RUN, _IS_READING)),
    'subprocess': Group(
        'test.test_asyncio.test_subprocess:SubprocessMixin',
        (_ASYNCIO_TESTCASE,),
        overrides=(_ASYNCIO_RUN,
                   'asyncio_tests._fixtures:LoopSetUp',
                   _CLOSE_LOOP)),
    # Based on IsolatedAsyncioTestCase, so it needs no separate base.
    'locks': Group('test.test_asyncio.test_locks:LockTests'),
}


class _NoSuchClass(AttributeError):
    """A module that was imported does not have the class a reference names."""


def resolve(ref: str) -> typing.Any:
    """Return the object named by a 'module:qualname' reference."""
    module, _, qualname = ref.partition(':')
    obj = importlib.import_module(module)
    try:
        for name in qualname.split('.'):
            obj = getattr(obj, name)
    except AttributeError as exc:
        # Unlike an AttributeError raised while the module was imported.
        raise _NoSuchClass(*exc.args) from None
    return obj


# @lat: [[adapter#Backports]]
def resolve_tests(group: Group) -> typing.Any:
    """Return the class whose tests make up *group*.

    The interpreter's own class wins.  The backport stands in only when the
    interpreter does not have that class: its module is missing, or the
    module is there without the class.
    """
    try:
        return resolve(group.tests)
    except ModuleNotFoundError as exc:
        # Anything else that is missing, such as the whole ``test`` package,
        # is not what the copy is for.
        if group.backport is None or exc.name != group.tests.partition(':')[0]:
            raise
    except _NoSuchClass:
        if group.backport is None:
            raise
    return resolve(group.backport)
