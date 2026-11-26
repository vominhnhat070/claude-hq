"""Chạy tiến trình con có giới hạn tài nguyên: thời gian, bộ nhớ, số tiến trình, số lượng đồng thời.

Windows: một Job Object cho mỗi lần chạy, giới hạn ProcessMemoryLimit (bộ nhớ cam kết theo tiến trình),
ActiveProcessLimit (số tiến trình trong job), KILL_ON_JOB_CLOSE. Hết giờ thì TerminateJobObject, dọn cả cây.
POSIX (Linux, macOS): RLIMIT_AS, RLIMIT_CORE=0, RLIMIT_NOFILE. Tiến trình chạy trong nhóm riêng (setsid),
hết giờ thì killpg để diệt cả nhóm. Nếu máy chủ chạy bằng root thì hạ xuống user nobody trước khi exec.

Hạn chế đã biết (ghi trong ASSUMPTIONS.md): trên Windows có một khoảng rất ngắn giữa lúc khởi động tiến trình
và lúc gán vào Job Object. Không có giới hạn mạng riêng ở tầng này: việc chặn mạng dựa vào container.
"""

from __future__ import annotations

import ctypes
import os
import signal
import subprocess
import threading
from dataclasses import dataclass

from app.errors import AppError

BUSY_MESSAGE = "Máy chủ đang xử lý nhiều file cùng lúc. Thử lại sau ít phút."


@dataclass(frozen=True)
class Outcome:
    returncode: int | None
    stdout: bytes
    stderr: bytes
    timed_out: bool


def run_limited(
    cmd: list[str],
    *,
    env: dict[str, str],
    cwd: str,
    timeout: float,
    memory_bytes: int,
    max_processes: int = 1,
    slots: threading.BoundedSemaphore | None = None,
    wait_s: float = 2.0,
) -> Outcome:
    """Chạy cmd và chờ tối đa timeout giây. Không bao giờ ném lỗi vì hết giờ: trả timed_out=True.

    slots: nếu có, phải giành được một chỗ trong wait_s giây, không thì ném AppError 429.
    """
    acquired = False
    if slots is not None:
        acquired = slots.acquire(timeout=wait_s)
        if not acquired:
            raise AppError(429, BUSY_MESSAGE)
    try:
        return _run(cmd, env=env, cwd=cwd, timeout=timeout, memory_bytes=memory_bytes,
                    max_processes=max_processes)
    finally:
        if acquired:
            slots.release()


def _run(cmd, *, env, cwd, timeout, memory_bytes, max_processes) -> Outcome:
    windows = os.name == "nt"
    if windows:
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
        extra = {"creationflags": flags}
    else:
        extra = {"start_new_session": True, "preexec_fn": _posix_limits(memory_bytes)}

    try:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=cwd,
            env=env,
            close_fds=True,
            **extra,
        )
    except OSError:
        raise AppError(500, "Không khởi động được tiến trình xử lý file.") from None

    job = None
    if windows:
        try:
            job = _WinJob(memory_bytes=memory_bytes, max_processes=max_processes)
            job.assign(proc)
        except OSError:
            proc.kill()
            proc.communicate()
            if job is not None:
                job.close()
            raise AppError(500, "Không thiết lập được giới hạn tài nguyên cho tiến trình xử lý file.") from None

    timed_out = False
    try:
        try:
            stdout, stderr = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            _kill_tree(proc, job)
            stdout, stderr = proc.communicate()
        return Outcome(proc.returncode, stdout or b"", stderr or b"", timed_out)
    finally:
        if job is not None:
            job.close()  # KILL_ON_JOB_CLOSE: dọn mọi tiến trình con còn sót
        elif not windows:
            _killpg(proc.pid)


def _kill_tree(proc: subprocess.Popen, job: "_WinJob | None") -> None:
    if job is not None:
        job.terminate()
        _taskkill_tree(proc.pid)
    elif os.name != "nt":
        _killpg(proc.pid)
    try:
        proc.kill()
    except OSError:
        pass


def _taskkill_tree(pid: int) -> None:
    """Phương án dự phòng trên Windows: taskkill /T diệt cả cây tiến trình theo PID."""
    try:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True, check=False, timeout=15)
    except (OSError, subprocess.SubprocessError):
        pass


def _killpg(pid: int) -> None:
    try:
        os.killpg(pid, signal.SIGKILL)
    except (OSError, AttributeError):
        pass


def _posix_limits(memory_bytes: int):
    """Hàm chạy trong tiến trình con trước khi exec (chỉ POSIX)."""

    def apply() -> None:
        try:
            import resource

            resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
            resource.setrlimit(resource.RLIMIT_NOFILE, (256, 256))
        except (ImportError, ValueError, OSError):
            pass
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            import grp
            import pwd

            nobody = pwd.getpwnam("nobody")
            os.setgroups([])
            os.setgid(nobody.pw_gid)
            os.setuid(nobody.pw_uid)

    return apply


# ---------------------------------------------------------------- Windows: Job Object
if os.name == "nt":
    from ctypes import wintypes

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _k32.CreateJobObjectW.restype = wintypes.HANDLE
    _k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
    _k32.SetInformationJobObject.restype = wintypes.BOOL
    _k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    _k32.AssignProcessToJobObject.restype = wintypes.BOOL
    _k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    _k32.TerminateJobObject.restype = wintypes.BOOL
    _k32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    _k32.CloseHandle.restype = wintypes.BOOL
    _k32.CloseHandle.argtypes = [wintypes.HANDLE]

    class _IOCounters(ctypes.Structure):
        _fields_ = [(name, ctypes.c_ulonglong) for name in (
            "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
            "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

    class _BasicLimit(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class _ExtendedLimit(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _BasicLimit),
            ("IoInfo", _IOCounters),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
    _LIMIT_ACTIVE_PROCESS = 0x00000008
    _LIMIT_PROCESS_MEMORY = 0x00000100
    _LIMIT_DIE_ON_UNHANDLED_EXCEPTION = 0x00000400
    _LIMIT_KILL_ON_JOB_CLOSE = 0x00002000

    class _WinJob:
        """Job Object có giới hạn bộ nhớ theo tiến trình và số tiến trình con."""

        def __init__(self, memory_bytes: int, max_processes: int) -> None:
            self.handle = _k32.CreateJobObjectW(None, None)
            if not self.handle:
                raise OSError(ctypes.get_last_error(), "CreateJobObjectW")
            info = _ExtendedLimit()
            info.BasicLimitInformation.LimitFlags = (
                _LIMIT_PROCESS_MEMORY | _LIMIT_ACTIVE_PROCESS
                | _LIMIT_KILL_ON_JOB_CLOSE | _LIMIT_DIE_ON_UNHANDLED_EXCEPTION
            )
            info.BasicLimitInformation.ActiveProcessLimit = max(1, int(max_processes))
            info.ProcessMemoryLimit = int(memory_bytes)
            ok = _k32.SetInformationJobObject(
                self.handle, _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION, ctypes.byref(info), ctypes.sizeof(info)
            )
            if not ok:
                error = ctypes.get_last_error()
                self.close()
                raise OSError(error, "SetInformationJobObject")

        def assign(self, proc: subprocess.Popen) -> None:
            if not _k32.AssignProcessToJobObject(self.handle, int(proc._handle)):  # type: ignore[attr-defined]
                raise OSError(ctypes.get_last_error(), "AssignProcessToJobObject")

        def terminate(self) -> None:
            if self.handle:
                _k32.TerminateJobObject(self.handle, 1)

        def close(self) -> None:
            if getattr(self, "handle", None):
                _k32.CloseHandle(self.handle)
                self.handle = None
else:  # pragma: no cover - chỉ dùng trên Windows
    class _WinJob:  # noqa: D401 - placeholder để import không lỗi trên POSIX
        def __init__(self, *args, **kwargs) -> None:
            raise OSError("Job Object chỉ có trên Windows")
