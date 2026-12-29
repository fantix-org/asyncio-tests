"""The registry of test groups."""
import importlib

# group name -> base classes of the generated test case, in MRO order, each
# written as 'module:qualname'.  Group names are the stable identifiers; the
# classes and modules behind them are free to change between Python versions.
#
# The references are strings so that importing this package never imports
# ``test.test_asyncio``, which is missing from some Python distributions and
# raises ``unittest.SkipTest`` on platforms without working sockets.
# @lat: [[adapter#Groups]]
GROUPS = {
    'events': ('test.test_asyncio.test_events:EventLoopTestsMixin',
               'test.test_asyncio.utils:TestCase'),
    'sock': ('test.test_asyncio.test_sock_lowlevel:BaseSockTestsMixin',
             'test.test_asyncio.utils:TestCase'),
    'sendfile': ('test.test_asyncio.test_sendfile:SendfileTestsBase',
                 'test.test_asyncio.utils:TestCase'),
    'buffered_proto': (
        'test.test_asyncio.test_buffered_proto:BaseTestBufferedProtocol',
        'unittest:TestCase'),
    'start_server': ('test.test_asyncio.test_server:BaseStartServer',
                     'unittest:TestCase'),
    # Based on IsolatedAsyncioTestCase, so it needs no separate base.
    'locks': ('test.test_asyncio.test_locks:LockTests',),
}


def resolve(ref):
    """Return the object named by a 'module:qualname' reference."""
    module, _, qualname = ref.partition(':')
    obj = importlib.import_module(module)
    for name in qualname.split('.'):
        obj = getattr(obj, name)
    return obj
