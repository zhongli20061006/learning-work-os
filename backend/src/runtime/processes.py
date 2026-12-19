"""OS-held locks and exact process handles; no Windows Job or image-name kills."""

import os
import time
from pathlib import Path


class ServiceLock:
    def __init__(self, path: Path):
        self.path = path
        self.file = None

    def acquire(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.file = self.path.open("a+b")
        self.file.seek(0, 2)
        if self.file.tell() == 0:
            self.file.write(b"0")
            self.file.flush()
        self.file.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            self.file.close()
            self.file = None
            raise RuntimeError("Learning OS is already running for this data directory.") from exc

    def release(self):
        if self.file is None:
            return
        self.file.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(self.file.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(self.file.fileno(), fcntl.LOCK_UN)
        self.file.close()
        self.file = None


if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    kernel.GetProcessTimes.restype = wintypes.BOOL
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel.TerminateProcess.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE

    class ProcessEntry(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD),
                    ("pid", wintypes.DWORD), ("heap", ctypes.c_size_t),
                    ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                    ("parent", wintypes.DWORD), ("priority", wintypes.LONG),
                    ("flags", wintypes.DWORD), ("exe", wintypes.WCHAR * 260)]

    for name in ("Process32FirstW", "Process32NextW"):
        function = getattr(kernel, name)
        function.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessEntry)]
        function.restype = wintypes.BOOL


def _creation(handle):
    values = [wintypes.FILETIME() for _ in range(4)]
    if not kernel.GetProcessTimes(handle, *(ctypes.byref(value) for value in values)):
        raise ProcessLookupError("Cannot verify process creation time")
    return (values[0].dwHighDateTime << 32) | values[0].dwLowDateTime


def _posix_creation(pid):
    # Linux /proc start ticks, independent of executable name and PID reuse.
    return int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19])


class ProcessHandle:
    def __init__(self, pid: int, *, expected_created=None, terminate=False):
        self.pid = pid
        self.handle = None
        self.can_terminate = terminate
        if os.name == "nt":
            self.handle = kernel.OpenProcess(0x100000 | 0x1000 | (1 if terminate else 0), False, pid)
            if not self.handle:
                raise ProcessLookupError("Cannot open the owned process")
            try:
                self.created = _creation(self.handle)
            except BaseException:
                self.close()
                raise
        else:
            self.created = _posix_creation(pid)
        if expected_created is not None and self.created != expected_created:
            self.close()
            raise ProcessLookupError("Process identity changed; refusing PID reuse")

    def alive(self):
        if os.name == "nt":
            return self.handle is not None and kernel.WaitForSingleObject(self.handle, 0) == 258
        try:
            return _posix_creation(self.pid) == self.created
        except (OSError, ValueError):
            return False

    def terminate(self):
        if not self.can_terminate or self.pid == os.getpid():
            raise RuntimeError("This handle is not an owned child")
        if self.alive():
            if os.name == "nt":
                if not kernel.TerminateProcess(self.handle, 1) and self.alive():
                    raise OSError("Cannot terminate the owned process")
                if kernel.WaitForSingleObject(self.handle, 5000) != 0:
                    raise TimeoutError("Owned process did not exit")
            else:
                import signal
                os.kill(self.pid, signal.SIGKILL)

    def exited_at(self):
        if os.name != "nt" or self.alive():
            return None
        values = [wintypes.FILETIME() for _ in range(4)]
        if not kernel.GetProcessTimes(self.handle, *(ctypes.byref(value) for value in values)):
            raise ProcessLookupError("Cannot verify parent exit time")
        return (values[1].dwHighDateTime << 32) | values[1].dwLowDateTime

    def close(self):
        if os.name == "nt" and self.handle:
            kernel.CloseHandle(self.handle)
            self.handle = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def identity(self):
        return {"pid": self.pid, "created": self.created}


def process_alive(identity):
    try:
        with ProcessHandle(identity["pid"], expected_created=identity["created"]) as process:
            return process.alive()
    except (OSError, KeyError, TypeError, ValueError):
        return False


def process_snapshot():
    if os.name != "nt":
        result = []
        for path in Path("/proc").glob("[0-9]*/stat"):
            try:
                fields = path.read_text().rsplit(")", 1)[1].split()
                result.append((int(path.parent.name), int(fields[1])))
            except (OSError, ValueError):
                pass
        return result
    snapshot = kernel.CreateToolhelp32Snapshot(2, 0)
    if snapshot == ctypes.c_void_p(-1).value:
        raise OSError("Cannot snapshot Learning OS child processes")
    try:
        entry = ProcessEntry()
        entry.size = ctypes.sizeof(entry)
        if not kernel.Process32FirstW(snapshot, ctypes.byref(entry)):
            raise OSError("Cannot enumerate Learning OS child processes")
        result = [(entry.pid, entry.parent)]
        while kernel.Process32NextW(snapshot, ctypes.byref(entry)):
            result.append((entry.pid, entry.parent))
        return result
    finally:
        kernel.CloseHandle(snapshot)


class OwnedProcessTree:
    """Retain handles discovered beneath our children, including exited parents."""
    def __init__(self):
        self.handles = {}

    def add(self, process):
        expected = _creation(process._handle) if os.name == "nt" else None
        handle = ProcessHandle(process.pid, expected_created=expected, terminate=True)
        self.handles[process.pid] = handle
        return handle.identity()

    def collect(self):
        # A child PID reused after snapshot start is not the snapshotted child.
        snapshot_started = time.time_ns() // 100 + 116444736000000000 if os.name == "nt" else None
        entries = process_snapshot()
        changed = True
        while changed:
            changed = False
            for pid, parent_pid in entries:
                parent = self.handles.get(parent_pid)
                if pid in self.handles or parent is None:
                    continue
                try:
                    child = ProcessHandle(pid, terminate=True)
                except ProcessLookupError:
                    continue
                # A new child of a reused, exited parent PID is not ours.
                parent_exit = parent.exited_at()
                if (child.created < parent.created
                        or (snapshot_started is not None and child.created > snapshot_started)
                        or (not parent.alive() and (parent_exit is None or child.created > parent_exit))):
                    child.close()
                    continue
                self.handles[pid] = child
                changed = True

    def terminate_remaining(self):
        errors = []
        try:
            self.collect()
        except OSError as exc:
            errors.append(exc)
        # Parents first prevent new children; held child handles remain exact.
        for handle in list(self.handles.values()):
            try:
                handle.terminate()
            except (OSError, RuntimeError) as exc:
                errors.append(exc)
        if any(handle.alive() for handle in self.handles.values()):
            raise RuntimeError("Learning OS still owns a live child process")
        if errors:
            raise RuntimeError("Owned process cleanup failed; inspect the private startup log") from errors[0]

    def close(self):
        for handle in self.handles.values():
            handle.close()
