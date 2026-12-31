# SPDX-License-Identifier: PSF-2.0
#
# Copied from CPython: Lib/test/test_asyncio/test_events.py at commit
# 1551d53b490ac639bc0822a0d6ee5402ef724147 (main, 2026-12-30).  Only the class
# ReaderWriterTestsMixin was kept, together with the imports it uses.  Nothing
# inside the class was changed.
#
# Everything below this header is from CPython's file.

import asyncio
import socket
import time

from test.support import socket_helper
from test.test_asyncio import utils as test_utils


class ReaderWriterTestsMixin:
    # Behaviour of add_reader() and add_writer() shared by all event loops
    # that implement them (gh-81554).

    def assertNoFdRegistrations(self):
        # Only the loop's self-pipe is left
        fds = {key.fd for key in self.loop._selector.get_map().values()}
        self.assertEqual(fds, {self.loop._ssock.fileno()})

    def socketpair(self):
        a, b = socket.socketpair()
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        a.setblocking(False)
        b.setblocking(False)
        return a, b

    def fill_send_buffer(self, sock):
        try:
            while True:
                sock.send(b'x' * 65536)
        except BlockingIOError:
            pass

    def drain(self, sock):
        try:
            while sock.recv(65536):
                pass
        except BlockingIOError:
            pass

    def run_briefly(self, n=10):
        for _ in range(n):
            test_utils.run_briefly(self.loop)

    def test_reader_level_triggered(self):
        a, b = self.socketpair()
        calls = []
        self.loop.add_reader(a, calls.append, None)
        self.run_briefly()
        self.assertEqual(calls, [])

        b.send(b'data')
        test_utils.run_until(self.loop, lambda: calls)
        # The data was not consumed: the reader keeps being called
        test_utils.run_until(self.loop, lambda: len(calls) >= 3)

        self.assertTrue(self.loop.remove_reader(a))
        self.assertFalse(self.loop.remove_reader(a))
        del calls[:]
        self.run_briefly()
        self.assertEqual(calls, [])
        self.assertNoFdRegistrations()

    def test_reader_called_in_iteration_that_sees_it(self):
        # Like the selector event loop, the reader runs in the loop iteration
        # that finds the socket ready, not in a later one.
        a, b = self.socketpair()
        b.send(b'x')
        iterations = 0
        seen = []

        def tick():
            nonlocal iterations
            iterations += 1
            if not seen:
                self.loop.call_soon(tick)

        def reader():
            seen.append(iterations)
            a.recv(1)

        self.loop.call_soon(tick)
        self.loop.add_reader(a, reader)
        test_utils.run_until(self.loop, lambda: seen)
        self.loop.remove_reader(a)
        self.assertEqual(seen, [1])

    def test_reader_no_spurious_call_after_draining(self):
        a, b = self.socketpair()
        received = []
        spurious = []

        def reader():
            try:
                received.append(a.recv(1024))
            except BlockingIOError:
                spurious.append(None)

        self.loop.add_reader(a, reader)
        for i in range(5):
            b.send(b'%d' % i)
            test_utils.run_until(self.loop, lambda: len(received) > i)
            self.run_briefly()
        self.loop.remove_reader(a)
        self.assertEqual(b''.join(received), b'01234')
        self.assertEqual(spurious, [])

    def test_reader_eof(self):
        a, b = self.socketpair()
        got = []

        def reader():
            got.append(a.recv(1024))
            if not got[-1]:
                self.loop.remove_reader(a)

        self.loop.add_reader(a, reader)
        b.send(b'abc')
        b.close()
        test_utils.run_until(self.loop, lambda: got and got[-1] == b'')
        self.assertEqual(b''.join(got), b'abc')

    def test_reader_listening_socket(self):
        with socket.create_server((socket_helper.HOST, 0)) as server:
            server.setblocking(False)
            accepted = []

            def reader():
                conn, _ = server.accept()
                accepted.append(conn)
                self.loop.remove_reader(server)

            self.loop.add_reader(server, reader)
            with socket.create_connection(server.getsockname()):
                test_utils.run_until(self.loop, lambda: accepted)
            accepted[0].close()

    def test_writer_waits_for_buffer_space(self):
        a, b = self.socketpair()
        self.fill_send_buffer(b)
        called = []
        self.loop.add_writer(b, called.append, None)
        self.run_briefly()
        self.assertEqual(called, [])

        self.loop.add_reader(a, self.drain, a)
        test_utils.run_until(self.loop, lambda: called)
        self.loop.remove_reader(a)
        self.loop.remove_writer(b)

    def test_writer_connect(self):
        with socket.create_server((socket_helper.HOST, 0)) as server:
            sock = socket.socket()
            self.addCleanup(sock.close)
            sock.setblocking(False)
            try:
                sock.connect(server.getsockname())
            except BlockingIOError:
                pass
            called = []
            self.loop.add_writer(sock, called.append, None)
            test_utils.run_until(self.loop, lambda: called)
            self.loop.remove_writer(sock)
            self.assertEqual(sock.getsockopt(socket.SOL_SOCKET,
                                             socket.SO_ERROR), 0)

    def test_reader_and_writer_same_socket(self):
        a, b = self.socketpair()
        self.fill_send_buffer(a)
        reads = []
        writes = []
        self.loop.add_reader(a, reads.append, None)
        self.loop.add_writer(a, writes.append, None)
        self.run_briefly()
        self.assertEqual((reads, writes), ([], []))

        b.send(b'x')
        test_utils.run_until(self.loop, lambda: reads)
        self.assertEqual(writes, [])

        # Removing the reader keeps the writer registered
        self.assertTrue(self.loop.remove_reader(a))
        self.loop.add_reader(b, self.drain, b)
        test_utils.run_until(self.loop, lambda: writes)
        self.assertTrue(self.loop.remove_writer(a))
        self.assertTrue(self.loop.remove_reader(b))
        self.assertNoFdRegistrations()

    def test_remove_writer_keeps_reader(self):
        a, b = self.socketpair()
        self.fill_send_buffer(a)
        reads = []
        writes = []
        self.loop.add_reader(a, lambda: reads.append(a.recv(100)))
        self.loop.add_writer(a, writes.append, None)
        self.run_briefly()
        self.assertEqual((reads, writes), ([], []))

        self.assertTrue(self.loop.remove_writer(a))
        b.send(b'x')
        test_utils.run_until(self.loop, lambda: reads)
        self.assertEqual(reads, [b'x'])
        self.assertEqual(writes, [])

        # The writer can be added back
        self.loop.add_reader(b, self.drain, b)
        self.loop.add_writer(a, writes.append, None)
        test_utils.run_until(self.loop, lambda: writes)
        self.assertTrue(self.loop.remove_writer(a))
        self.assertTrue(self.loop.remove_reader(a))
        self.assertTrue(self.loop.remove_reader(b))
        self.assertNoFdRegistrations()

    def test_remove_writer_or_reader_not_registered(self):
        # removing one of the two callbacks on a registered socket, when
        # that particular callback was never added, returns False without
        # disturbing the one that is registered.
        a, _b = self.socketpair()
        self.loop.add_reader(a, lambda: None)
        self.assertFalse(self.loop.remove_writer(a))
        self.assertTrue(self.loop.remove_reader(a))
        self.assertNoFdRegistrations()

        self.loop.add_writer(a, lambda: None)
        self.assertFalse(self.loop.remove_reader(a))
        self.assertTrue(self.loop.remove_writer(a))
        self.assertNoFdRegistrations()

    def test_many_readers(self):
        pairs = [self.socketpair() for _ in range(5)]
        received = []

        def reader(sock):
            received.append(sock.recv(100))

        for _ in range(2):
            del received[:]
            for a, b in pairs:
                self.loop.add_reader(a, reader, a)
            for i, (a, b) in enumerate(pairs):
                b.send(b'%d' % i)
            test_utils.run_until(self.loop, lambda: len(received) == 5)
            self.run_briefly()
            self.assertEqual(sorted(received), [b'0', b'1', b'2', b'3', b'4'])

            # All can be removed, and then added again
            for a, b in pairs:
                self.assertTrue(self.loop.remove_reader(a))
            self.assertNoFdRegistrations()

    def test_add_reader_replaces_callback(self):
        a, b = self.socketpair()
        first = []
        second = []
        self.loop.add_reader(a, first.append, None)
        self.loop.add_reader(a, second.append, None)
        b.send(b'x')
        test_utils.run_until(self.loop, lambda: second)
        self.assertEqual(first, [])
        self.loop.remove_reader(a)

    def test_remove_reader_from_writer_callback(self):
        a, b = self.socketpair()
        reads = []

        def writer():
            self.loop.remove_reader(a)
            self.loop.remove_writer(a)

        b.send(b'x')
        self.loop.add_reader(a, reads.append, None)
        self.loop.add_writer(a, writer)
        self.run_briefly()
        self.assertLessEqual(len(reads), 1)
        self.assertNoFdRegistrations()

    def test_remove_closed_socket(self):
        a, _b = self.socketpair()
        self.loop.add_reader(a, lambda: None)
        a.close()
        self.assertTrue(self.loop.remove_reader(a))
        self.run_briefly()
        self.assertNoFdRegistrations()
        # Once it is no longer registered, a closed file object cannot be
        # looked up any more
        with self.assertRaisesRegex(ValueError, "Invalid file descriptor"):
            self.loop.remove_reader(a)

    def test_socket_used_by_transport(self):
        a, _b = self.socketpair()
        transport, _ = self.loop.run_until_complete(
            self.loop.connect_accepted_socket(asyncio.Protocol, a))

        def cb():
            pass

        msg = 'is used by transport'
        with self.assertRaisesRegex(RuntimeError, msg):
            self.loop.add_reader(a, cb)
        with self.assertRaisesRegex(RuntimeError, msg):
            self.loop.add_writer(a, cb)
        with self.assertRaisesRegex(RuntimeError, msg):
            self.loop.remove_reader(a)
        with self.assertRaisesRegex(RuntimeError, msg):
            self.loop.remove_writer(a)

        # Once the transport is closing, the socket is not refused any more
        transport.close()
        self.assertFalse(self.loop.remove_reader(a))
        self.assertFalse(self.loop.remove_writer(a))
        self.run_briefly()
        self.assertNoFdRegistrations()

    def test_transport_replaces_reader(self):
        # A reader registered before a transport is created for the socket
        # is replaced by the transport: it is not called any more, even
        # while the transport is paused and data is pending.
        a, b = self.socketpair()
        calls = []
        self.loop.add_reader(a, calls.append, None)
        transport, _ = self.loop.run_until_complete(
            self.loop.connect_accepted_socket(asyncio.Protocol, a))
        transport.pause_reading()
        b.send(b'data')
        self.run_briefly()
        self.assertEqual(calls, [])

        transport.close()
        self.run_briefly()
        self.assertEqual(calls, [])
        self.assertNoFdRegistrations()

    def test_cancelled_reader_handle_is_removed(self):
        # A reader whose handle was cancelled directly is removed when its
        # file descriptor becomes readable, rather than left registered (and
        # polled in a busy loop).
        a, b = self.socketpair()
        calls = []
        handle = self.loop._add_reader(a, calls.append, None)
        handle.cancel()
        b.send(b'data')

        def removed():
            try:
                self.assertNoFdRegistrations()
            except AssertionError:
                return False
            return True

        test_utils.run_until(self.loop, removed)
        self.assertEqual(calls, [])
        self.assertFalse(self.loop.remove_reader(a))

    def test_cancelled_writer_handle_is_removed(self):
        # The mirror image of test_cancelled_reader_handle_is_removed(): a
        # writer whose handle was cancelled directly is removed when its
        # file descriptor becomes writable, rather than left registered
        # (and polled in a busy loop).
        a, b = self.socketpair()
        self.fill_send_buffer(b)
        calls = []
        handle = self.loop._add_writer(b, calls.append, None)
        handle.cancel()
        self.drain(a)  # frees up b's send buffer, making it writable again

        def removed():
            try:
                self.assertNoFdRegistrations()
            except AssertionError:
                return False
            return True

        test_utils.run_until(self.loop, removed)
        self.assertEqual(calls, [])
        self.assertFalse(self.loop.remove_writer(b))

    def test_server_replaces_reader(self):
        # Likewise, a server replaces a reader registered before for its
        # listening socket: the reader is not called for new connections.
        listener = socket.create_server((socket_helper.HOST, 0))
        self.addCleanup(listener.close)
        calls = []
        self.loop.add_reader(listener, calls.append, None)
        connected = []

        class Proto(asyncio.Protocol):
            def connection_made(self, transport):
                connected.append(transport)
                transport.close()

        server = self.loop.run_until_complete(
            self.loop.create_server(Proto, sock=listener))
        with socket.create_connection(listener.getsockname()):
            test_utils.run_until(self.loop, lambda: connected)
        self.assertEqual(calls, [])

        server.close()
        self.loop.run_until_complete(server.wait_closed())
        self.assertNoFdRegistrations()

    def test_writer_woken_by_failed_connect(self):
        # As with select(), a connect() which fails makes the socket
        # writable, so that the writer can find out the error.
        # Nothing is bound to the port, so the connection is refused.  (macOS
        # drops a connection to a socket which is bound but not listening.)
        port = socket_helper.find_unused_port()
        sock = socket.socket()
        self.addCleanup(sock.close)
        sock.setblocking(False)
        with self.assertRaises(BlockingIOError):
            sock.connect((socket_helper.HOST, port))
        calls = []
        self.loop.add_writer(sock, calls.append, None)
        test_utils.run_until(self.loop, lambda: calls)
        self.assertTrue(self.loop.remove_writer(sock))
        self.assertNotEqual(
            sock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR), 0)
        self.assertNoFdRegistrations()

    def test_udp_socket(self):
        a = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(a.close)
        b = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(b.close)
        a.bind((socket_helper.HOST, 0))
        a.setblocking(False)

        writes = []
        self.loop.add_writer(a, writes.append, None)
        test_utils.run_until(self.loop, lambda: writes)
        self.assertTrue(self.loop.remove_writer(a))

        received = []
        self.loop.add_reader(a, lambda: received.append(a.recv(100)))
        self.run_briefly()
        self.assertEqual(received, [])
        b.sendto(b'data', a.getsockname())
        test_utils.run_until(self.loop, lambda: received)
        self.assertEqual(received, [b'data'])
        self.assertTrue(self.loop.remove_reader(a))
        self.assertNoFdRegistrations()

    # The following tests are adapted from GH-141834.

    def test_add_reader_invalid_argument(self):
        def cb():
            pass

        with self.assertRaisesRegex(ValueError, "Invalid file object"):
            self.loop.add_reader(object(), cb)
        with self.assertRaisesRegex(ValueError, "Invalid file object"):
            self.loop.add_writer(object(), cb)
        with self.assertRaisesRegex(ValueError, "Invalid file object"):
            self.loop.remove_reader(object())
        with self.assertRaisesRegex(ValueError, "Invalid file object"):
            self.loop.remove_writer(object())

    def test_slow_reader(self):
        # While the loop is blocked, readiness is not reported repeatedly:
        # the reader is called once, when the loop gets to run again.
        a, b = self.socketpair()
        received = []

        def reader():
            received.append(b.recv(100))

        a.sendall(b'msg')
        self.loop.add_reader(b, reader)
        # The socket is ready, but the loop is blocked for a while
        time.sleep(0.1)
        test_utils.run_until(self.loop, lambda: received)
        self.run_briefly()
        self.assertTrue(self.loop.remove_reader(b))
        self.assertEqual(received, [b'msg'])

    def test_reader_error(self):
        # Exceptions raised by a reader callback are passed to the exception
        # handler and do not stop the reader from being called again.
        a, b = self.socketpair()
        a.sendall(b'to_b')
        n_failures = 5
        calls = 0
        done = []
        errors = []

        def bad_recv(sock):
            nonlocal calls
            calls += 1
            if calls > n_failures:
                sock.recv(10)
                done.append(None)
                return
            raise Exception('Testing reader error')

        self.loop.set_exception_handler(
            lambda loop, context: errors.append(context))
        self.loop.add_reader(b, bad_recv, b)
        test_utils.run_until(self.loop, lambda: done)
        self.loop.remove_reader(b)
        self.assertEqual(calls, n_failures + 1)
        self.assertEqual(len(errors), n_failures)
        for context in errors:
            self.assertEqual(str(context['exception']), 'Testing reader error')

    def test_read_write(self):
        a, b = self.socketpair()
        sent = b'asdf'
        received = []

        def write():
            a.sendall(sent)
            self.assertTrue(self.loop.remove_writer(a))

        def read():
            received.append(b.recv(100))

        self.loop.add_reader(b, read)
        self.loop.add_writer(a, write)
        test_utils.run_until(self.loop, lambda: received)
        self.assertFalse(self.loop.remove_writer(a))
        self.assertTrue(self.loop.remove_reader(b))
        self.assertEqual(received, [sent])
        self.assertNoFdRegistrations()
