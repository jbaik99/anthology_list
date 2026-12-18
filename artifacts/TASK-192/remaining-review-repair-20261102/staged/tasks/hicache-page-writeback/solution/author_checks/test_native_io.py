"""Real bounded CPU pipe transport, including stalls and truncated responses."""
import contextlib
import errno
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK/'tests/runtime'))
from native_io import NativeRoundtrip


class NativePipes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix='hicache-native-io-')
        cls.library = Path(cls.temporary.name)/'native_io.so'
        subprocess.run(['g++','-std=c++17','-O2','-Wall','-Wextra','-Werror',
                        '-fPIC','-shared',str(TASK/'tests/runtime/native_io.cpp'),
                        '-o',str(cls.library)],check=True,capture_output=True,timeout=60)
        cls.transport = NativeRoundtrip(cls.library)

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    @contextlib.contextmanager
    def pipes(self):
        request, sender = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
        receiver, response = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            yield request, sender, receiver, response
        finally:
            for fd in (request, sender, receiver, response):
                with contextlib.suppress(OSError):
                    os.close(fd)

    def test_partial_response_and_wait_release_python_gil(self):
        with self.pipes() as (request, sender, receiver, response):
            received = []
            def worker():
                os.set_blocking(request, True)
                received.append(os.read(request,1024))
                os.write(response,b'DO')
                time.sleep(.005)
                os.write(response,b'NE\n')
            thread = threading.Thread(target=worker)
            thread.start()
            try:
                answer=self.transport.exchange(sender,receiver,b'RUN\n',5,time.monotonic()+2)
            finally:
                thread.join(timeout=3)
            self.assertFalse(thread.is_alive())
            self.assertEqual(received,[b'RUN\n'])
            self.assertEqual(answer,b'DONE\n')

    def test_absolute_deadline_with_no_response(self):
        with self.pipes() as (_,sender,receiver,_):
            with self.assertRaises(TimeoutError):
                self.transport.exchange(sender,receiver,b'RUN\n',5,time.monotonic()+.02)

    def test_expired_deadline_does_not_release_request(self):
        with self.pipes() as (request,sender,receiver,_):
            with self.assertRaises(TimeoutError):
                self.transport.exchange(sender,receiver,b'RUN\n',5,time.monotonic()-1)
            with self.assertRaises(BlockingIOError):
                os.read(request,1024)

    def test_backpressure_on_request_obeys_same_deadline(self):
        with self.pipes() as (_,sender,receiver,_):
            with contextlib.suppress(BlockingIOError):
                while True:
                    os.write(sender,b'x'*4096)
            with self.assertRaises(TimeoutError):
                self.transport.exchange(sender,receiver,b'RUN\n',5,time.monotonic()+.02)

    def test_truncated_response_cannot_complete(self):
        with self.pipes() as (_,sender,receiver,response):
            os.write(response,b'DO')
            os.close(response)
            with self.assertRaises(OSError) as caught:
                self.transport.exchange(sender,receiver,b'RUN\n',5,time.monotonic()+2)
            self.assertEqual(caught.exception.errno,errno.EPIPE)

    def test_closed_request_is_explicit_error(self):
        with self.pipes() as (request,sender,receiver,_):
            os.close(request)
            with self.assertRaises(OSError) as caught:
                self.transport.exchange(sender,receiver,b'RUN\n',5,time.monotonic()+2)
            self.assertEqual(caught.exception.errno,errno.EPIPE)

    def test_blocking_descriptors_are_refused_before_any_io(self):
        with self.pipes() as (request,sender,receiver,_):
            os.set_blocking(sender,True)
            with self.assertRaises(OSError) as caught:
                self.transport.exchange(sender,receiver,b'RUN\n',5,time.monotonic()+2)
            self.assertEqual(caught.exception.errno,errno.EINVAL)
            with self.assertRaises(BlockingIOError):
                os.read(request,1024)

    def test_bounds_are_checked_before_entering_native_code(self):
        for command,size,deadline in ((b'',5,1.),(b'x'*1025,5,1.),
                                      (b'RUN\n',0,1.),(b'RUN\n',1025,1.),
                                      (b'RUN\n',5,float('nan'))):
            with self.subTest(size=size,deadline=deadline), self.assertRaises(ValueError):
                self.transport.exchange(-1,-1,command,size,deadline)

    def test_missing_library_is_a_setup_error_without_legacy_fallback(self):
        with self.assertRaises(OSError):
            NativeRoundtrip(Path(self.temporary.name)/'absent.so')


if __name__=='__main__':
    unittest.main()
