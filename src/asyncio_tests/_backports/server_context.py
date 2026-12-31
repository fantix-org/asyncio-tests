# SPDX-License-Identifier: PSF-2.0
#
# Copied from CPython: Lib/test/test_asyncio/test_server_context.py at commit
# df5b8df6b12c2c76754ffbcd41c6d16bd82b048c (main, 2026-12-30).  Nothing was
# changed.
#
# Everything below this header is CPython's file.

import asyncio
import contextvars
import sys
import typing
import unittest
from unittest import TestCase

from .. import _typedefs

try:
    import ssl
except ImportError:
    ssl = None

from test.test_asyncio import utils as test_utils


def tearDownModule() -> None:
    asyncio.set_event_loop(None)

class ServerContextvarsTestCase:
    loop_factory = None  # To be defined in subclasses
    server_ssl_context = None  # To be defined in subclasses for SSL tests
    client_ssl_context = None  # To be defined in subclasses for SSL tests

    def run_coro(self, coro: _typedefs.Coro[_typedefs.T]) -> _typedefs.T:
        return asyncio.run(coro, loop_factory=self.loop_factory)

    def test_start_server1(self) -> None:
        # Test that asyncio.start_server captures the context at the time of server creation
        async def test():
            var = contextvars.ContextVar("var", default="default")

            async def handle_client(
                reader: asyncio.StreamReader, 
                writer: asyncio.StreamWriter
            ) -> None:
                value = var.get()
                writer.write(value.encode())
                await writer.drain()
                writer.close()

            server = await asyncio.start_server(handle_client, '127.0.0.1', 0,
                                               ssl=self.server_ssl_context)
            # change the value
            var.set("after_server")

            async def client(addr: _typedefs.AddressType) -> str:
                reader, writer = await asyncio.open_connection(*addr,
                                                               ssl=self.client_ssl_context)
                data = await reader.read(100)
                writer.close()
                await writer.wait_closed()
                return data.decode()

            async with server:
                addr = server.sockets[0].getsockname()
                self.assertEqual(await client(addr), "default")

            self.assertEqual(var.get(), "after_server")

        self.run_coro(test())

    def test_start_server2(self) -> None:
        # Test that mutations to the context in one handler don't affect other handlers or the server's context
        async def test() -> None:
            var = contextvars.ContextVar("var", default="default")

            async def handle_client(
                reader: asyncio.StreamReader, 
                writer: asyncio.StreamWriter
            ) -> None:
                value = var.get()
                writer.write(value.encode())
                var.set("in_handler")
                await writer.drain()
                writer.close()

            server = await asyncio.start_server(handle_client, '127.0.0.1', 0,
                                               ssl=self.server_ssl_context)
            var.set("after_server")

            async def client(addr: _typedefs.AddressType) -> str:
                reader, writer = await asyncio.open_connection(*addr,
                                                               ssl=self.client_ssl_context)
                data = await reader.read(100)
                writer.close()
                await writer.wait_closed()
                return data.decode()

            async with server:
                addr = server.sockets[0].getsockname()
                self.assertEqual(await client(addr), "default")
                self.assertEqual(await client(addr), "default")
                self.assertEqual(await client(addr), "default")

            self.assertEqual(var.get(), "after_server")

        self.run_coro(test())

    def test_start_server3(self) -> None:
        # Test that mutations to context in concurrent handlers don't affect each other or the server's context
        async def test() -> None:
            var = contextvars.ContextVar("var", default="default")
            var.set("before_server")

            async def handle_client(
                reader: asyncio.StreamReader, 
                writer: asyncio.StreamWriter
            ) -> None:
                writer.write(var.get().encode())
                await writer.drain()
                writer.close()

            server = await asyncio.start_server(handle_client, '127.0.0.1', 0,
                                               ssl=self.server_ssl_context)
            var.set("after_server")

            async def client(addr: _typedefs.AddressType) -> None:
                reader, writer = await asyncio.open_connection(*addr,
                                                               ssl=self.client_ssl_context)
                data = await reader.read(100)
                self.assertEqual(data.decode(), "before_server")
                writer.close()
                await writer.wait_closed()

            async with server:
                addr = server.sockets[0].getsockname()
                async with asyncio.TaskGroup() as tg:
                    for _ in range(100):
                        tg.create_task(client(addr))

            self.assertEqual(var.get(), "after_server")

        self.run_coro(test())

    def test_create_server1(self) -> None:
        # Test that loop.create_server captures the context at the time of server creation
        # and that mutations to the context in protocol callbacks don't affect the server's context
        async def test() -> None:
            var = contextvars.ContextVar("var", default="default")

            class EchoProtocol(asyncio.Protocol):
                def connection_made(self, transport):
                    self.transport = transport
                    value = var.get()
                    var.set("in_handler")
                    self.transport.write(value.encode())
                    self.transport.close()

            server = await asyncio.get_running_loop().create_server(
                lambda: EchoProtocol(), '127.0.0.1', 0,
                ssl=self.server_ssl_context)
            var.set("after_server")

            async def client(addr: _typedefs.AddressType) -> None:
                reader, writer = await asyncio.open_connection(*addr,
                                                               ssl=self.client_ssl_context)
                data = await reader.read(100)
                self.assertEqual(data.decode(), "default")
                writer.close()
                await writer.wait_closed()

            async with server:
                addr = server.sockets[0].getsockname()
                await client(addr)

            self.assertEqual(var.get(), "after_server")

        self.run_coro(test())

    def test_create_server2(self):
        # Test that mutations to context in one protocol instance don't affect other instances or the server's context
        async def test():
            var = contextvars.ContextVar("var", default="default")

            class EchoProtocol(asyncio.Protocol):
                def __init__(self):
                    super().__init__()
                    assert var.get() == "default", var.get()
                def connection_made(self, transport: asyncio.BaseTransport) -> None:
                    self.transport = transport
                    value = var.get()
                    var.set("in_handler")
                    self.transport.write(value.encode())
                    self.transport.close()

            server = await asyncio.get_running_loop().create_server(
                lambda: EchoProtocol(), '127.0.0.1', 0,
                ssl=self.server_ssl_context)

            var.set("after_server")

            async def client(addr: _typedefs.AddressType, expected: str):
                reader, writer = await asyncio.open_connection(*addr,
                                                               ssl=self.client_ssl_context)
                data = await reader.read(100)
                self.assertEqual(data.decode(), expected)
                writer.close()
                await writer.wait_closed()

            async with server:
                addr = server.sockets[0].getsockname()
                await client(addr, "default")
                await client(addr, "default")

            self.assertEqual(var.get(), "after_server")

        self.run_coro(test())

    def test_gh140947(self) -> None:
        # See https://github.com/python/cpython/issues/140947

        cvar1 = contextvars.ContextVar("cvar1")
        cvar2 = contextvars.ContextVar("cvar2")
        cvar3 = contextvars.ContextVar("cvar3")
        results: dict[str, list[tuple[str, typing.Any]]] = {}

        def capture_context(meth: str) -> None:
            result = []
            for k,v in contextvars.copy_context().items():
                if k.name.startswith("cvar"):
                    result.append((k.name, v))
            results[meth] = sorted(result)

        class DemoProtocol(asyncio.Protocol):
            def __init__(self, on_conn_lost: asyncio.Future[bool]) -> None:
                self.transport = None
                self.on_conn_lost = on_conn_lost
                self.tasks: set[asyncio.Task[typing.Any]] = set()

            def connection_made(self, transport: asyncio.BaseTransport) -> None:
                capture_context("connection_made")
                self.transport = transport

            def data_received(self, data:bytes) -> None:
                capture_context("data_received")

                task = asyncio.create_task(self.asgi())
                self.tasks.add(task)
                task.add_done_callback(self.tasks.discard)

                self.transport.pause_reading()

            def connection_lost(self, exc: Exception | None) -> None:
                capture_context("connection_lost")
                if not self.on_conn_lost.done():
                    self.on_conn_lost.set_result(True)

            async def asgi(self) -> None:
                capture_context("asgi start")
                cvar1.set(True)
                # make sure that we only resume after the pause
                # otherwise the resume does nothing
                while self.transport.is_reading():
                    await asyncio.sleep(0.01)
                cvar2.set(True)
                self.transport.resume_reading()
                cvar3.set(True)
                capture_context("asgi end")

        async def main() -> None:
            loop = asyncio.get_running_loop()
            on_conn_lost = loop.create_future()

            server = await loop.create_server(
                lambda: DemoProtocol(on_conn_lost), '127.0.0.1', 0,
                ssl=self.server_ssl_context)
            async with server:
                addr = server.sockets[0].getsockname()
                _, writer = await asyncio.open_connection(*addr,
                                                               ssl=self.client_ssl_context)
                writer.write(b"anything")
                await writer.drain()
                writer.close()
                await writer.wait_closed()
                await on_conn_lost

        self.run_coro(main())
        self.assertDictEqual(results, {
            "connection_made": [],
            "data_received": [],
            "asgi start": [],
            "asgi end": [("cvar1", True), ("cvar2", True), ("cvar3", True)],
            "connection_lost": [],
        })


class AsyncioEventLoopTests(TestCase, ServerContextvarsTestCase):
    loop_factory = staticmethod(asyncio.new_event_loop)

@unittest.skipUnless(ssl, "SSL not available")
class AsyncioEventLoopSSLTests(AsyncioEventLoopTests):
    def setUp(self):
        super().setUp()
        self.server_ssl_context = test_utils.simple_server_sslcontext()
        self.client_ssl_context = test_utils.simple_client_sslcontext()

if sys.platform == "win32":
    class AsyncioProactorEventLoopTests(TestCase, ServerContextvarsTestCase):
        loop_factory = asyncio.ProactorEventLoop

    class AsyncioSelectorEventLoopTests(TestCase, ServerContextvarsTestCase):
        loop_factory = asyncio.SelectorEventLoop

    @unittest.skipUnless(ssl, "SSL not available")
    class AsyncioProactorEventLoopSSLTests(AsyncioProactorEventLoopTests):
        def setUp(self):
            super().setUp()
            self.server_ssl_context = test_utils.simple_server_sslcontext()
            self.client_ssl_context = test_utils.simple_client_sslcontext()

    @unittest.skipUnless(ssl, "SSL not available")
    class AsyncioSelectorEventLoopSSLTests(AsyncioSelectorEventLoopTests):
        def setUp(self):
            super().setUp()
            self.server_ssl_context = test_utils.simple_server_sslcontext()
            self.client_ssl_context = test_utils.simple_client_sslcontext()

if __name__ == "__main__":
    unittest.main()
