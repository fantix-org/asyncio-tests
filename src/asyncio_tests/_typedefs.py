import asyncio
import collections.abc as cabc
import typing

P = typing.ParamSpec("P")
T = typing.TypeVar("T")
LoopFactory: typing.TypeAlias = cabc.Callable[[], asyncio.AbstractEventLoop] | type[asyncio.AbstractEventLoop]
Coro: typing.TypeAlias = cabc.Coroutine[typing.Any, typing.Any, T]
AsyncCallable: typing.TypeAlias = cabc.Callable[P, cabc.Awaitable[T]]

# This can be one of 3 things
# - AF_INET (host:str, port:int) 
# - AF_INET6 (address:str, port:int, flowinfo:int, scope_id:int) 
# - AF_UNIX: (filename:str)
AddressType: typing.TypeAlias = tuple[str, int] | tuple[str, int, int, int] | str
