"""Bound private service output without restarting the streaming process."""
import os
from pathlib import Path
import signal
import selectors
import time
import subprocess


class RotatingOutput:
    def __init__(self, path, limit=8 * 1024 * 1024, backups=3):
        self.path, self.limit, self.backups = Path(path), limit, backups
        if limit < 1 or backups < 1:
            raise ValueError('Invalid retention limit')
        self.stream = None
        self.open()

    def open(self):
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        self.stream = os.fdopen(fd, 'ab', buffering=0)
        self.size = os.fstat(fd).st_size

    def rotate(self):
        self.stream.close()
        for index in range(self.backups, 0, -1):
            source = self.path if index == 1 else Path(str(self.path) + f'.{index - 1}')
            if source.exists():
                os.replace(source, Path(str(self.path) + f'.{index}'))
        self.open()

    def write(self, data):
        while data:
            if self.size >= self.limit:
                self.rotate()
            count = min(len(data), self.limit - self.size)
            self.stream.write(data[:count])
            self.size += count
            data = data[count:]

    def close(self):
        self.stream.close()


def run_logged(argv, path, cwd):
    output = RotatingOutput(path)
    try:
        process = subprocess.Popen(argv, cwd=cwd, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, start_new_session=True)
    except BaseException:
        output.close()
        raise
    previous = {}
    stop_deadline = None

    def signal_group(signum):
        try:
            os.killpg(process.pid, signum)
        except ProcessLookupError:
            pass

    def forward(signum, _frame):
        nonlocal stop_deadline
        signal_group(signum)
        if stop_deadline is None:
            stop_deadline = time.monotonic() + 5

    try:
        for signum in (signal.SIGTERM, signal.SIGINT):
            previous[signum] = signal.signal(signum, forward)
        # An ffmpeg descendant can inherit stdout after the engine has died.
        # Poll the actual child as well as the pipe so Restart=on-failure works.
        os.set_blocking(process.stdout.fileno(), False)
        closing_deadline = None
        eof = False
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            while True:
                for key, _ in selector.select(.1):
                    try:
                        chunk = os.read(key.fd, 65536)
                    except BlockingIOError:
                        continue
                    if chunk:
                        output.write(chunk)
                    else:
                        selector.unregister(process.stdout)
                        eof = True
                now = time.monotonic()
                if stop_deadline is not None and now >= stop_deadline:
                    signal_group(signal.SIGKILL)
                if process.poll() is not None:
                    if closing_deadline is None:
                        signal_group(signal.SIGTERM)
                        closing_deadline = now + .5
                    if eof or now >= closing_deadline:
                        break
        code = process.wait()
        return code if code >= 0 else 128 - code
    finally:
        # Also stop descendants when the direct child has already exited.
        signal_group(signal.SIGTERM)
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            signal_group(signal.SIGKILL)
            process.wait()
        signal_group(signal.SIGKILL)
        for signum, handler in previous.items():
            signal.signal(signum, handler)
        process.stdout.close()
        output.close()
