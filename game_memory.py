"""Explicit, offline project notes shared by game development agents. Python 3.10+."""

import argparse
from contextlib import contextmanager
import errno
import json
import math
import os
from pathlib import Path
import re
import stat
import tempfile
import time

if os.name == "nt":
    import ctypes
    from ctypes import byref, wintypes
    import msvcrt
    import secrets
else:
    import fcntl


CATEGORIES = ("profile", "decision", "constraint", "reference", "budget", "experiment", "playtest")
MAX_BYTES = 256 * 1024
MAX_ENTRIES = 256
MAX_INTEGER = 2**53 - 1  # Exact in common JSON consumers.
LOCK_TIMEOUT = 3.0
KEY = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")


def _unique(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("Duplicate JSON field.")
        result[name] = value
    return result


def _parse(data):
    def integer(token):
        # Bound conversion even on Python versions without an integer digit limit.
        if len(token.lstrip("-")) > 16:
            raise ValueError("Integer exceeds the safe JSON range.")
        return int(token)

    def floating(token):
        number = float(token)
        if number == 0 and re.search("[1-9]", re.split("[eE]", token, maxsplit=1)[0]):
            raise ValueError("Nonzero JSON number underflows to zero.")
        return number

    try:
        return json.loads(data, object_pairs_hook=_unique, parse_int=integer, parse_float=floating)
    except RecursionError:
        raise ValueError("JSON nesting is too deep.") from None


def _revision(number):
    if type(number) is not int or not 0 <= number <= MAX_INTEGER:
        raise ValueError("Expected a non-negative, safe integer revision.")


def _identity(category, key):
    if type(category) is not str or category not in CATEGORIES:
        raise ValueError("Unknown game memory category.")
    if type(key) is not str or not KEY.fullmatch(key):
        raise ValueError("Use a lowercase key of 1 to 64 characters, such as target_fps or jump-buffer.")


def _text(value, limit):
    if type(value) is not str or len(value) > limit or not value.strip():
        raise ValueError(f"Expected nonblank text up to {limit} characters.")
    if re.search(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\ud800-\udfff]", value):
        raise ValueError("Invalid Unicode or control character in game memory.")


def _validated_value(category, value):
    if type(value) is str:
        _text(value, 4096)
        return value
    if category == "budget":
        if type(value) in (int, float) and 0 <= value <= MAX_INTEGER:
            return value
        raise ValueError("Use text or a finite non-negative number for a budget.")
    if category not in ("experiment", "playtest") or type(value) is not dict or not value:
        raise ValueError("Use text, or a nonempty JSON object for an experiment or playtest.")

    # Copy as we validate. Even shared containers count once per occurrence,
    # so neither the copy nor its eventual JSON expansion can grow unbounded.
    remaining = 256

    def visit(item, depth):
        nonlocal remaining
        remaining -= 1
        if depth > 6 or remaining < 0:
            raise ValueError("Experiment or playtest exceeds six levels or 256 values.")
        if type(item) is dict:
            result = {}
            for field, child in item.items():
                _text(field, 64)
                result[field] = visit(child, depth + 1)
            return result
        elif type(item) is list:
            return [visit(child, depth + 1) for child in item]
        elif type(item) is str:
            _text(item, 4096)
        elif type(item) is int:
            if not -MAX_INTEGER <= item <= MAX_INTEGER:
                raise ValueError("Integer exceeds the safe JSON range.")
        elif type(item) is float:
            if not math.isfinite(item):
                raise ValueError("Expected a finite number.")
        elif item is not None and type(item) is not bool:
            raise ValueError("Expected JSON data.")
        return item

    try:
        result = visit(value, 1)
    except RuntimeError as error:
        raise ValueError("Game memory value changed during validation.") from error
    if not result:
        raise ValueError("Expected a nonempty JSON object.")
    return result


def _validate(snapshot):
    if type(snapshot) is not dict or set(snapshot) != {"schema_version", "revision", "entries"}:
        raise ValueError("Expected schema_version, revision and entries in memory.json.")
    version = snapshot["schema_version"]
    if type(version) is not int or version != 1:
        raise ValueError("Unsupported game memory schema version. Expected 1.")
    _revision(snapshot["revision"])
    entries = snapshot["entries"]
    if not snapshot["revision"] or type(entries) is not list or len(entries) > MAX_ENTRIES:
        raise ValueError(f"Expected a positive revision and a list of up to {MAX_ENTRIES} entries.")
    seen = set()
    for entry in entries:
        if type(entry) is not dict or set(entry) != {"category", "key", "value"}:
            raise ValueError("Expected category, key and value in each entry.")
        pair = entry["category"], entry["key"]
        _identity(*pair)
        if pair in seen:
            raise ValueError("Duplicate category and key.")
        seen.add(pair)
        _validated_value(entry["category"], entry["value"])


def _check(info, *, directory=False):
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("Game memory refuses links and reparse points.")
    if directory:
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError("Expected a game memory directory.")
    # After a concurrent POSIX replace an open reader can own the last handle
    # to an unlinked but complete snapshot.
    elif not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
        raise ValueError("Expected a regular file with no hard links.")


def _folder(root):
    if isinstance(root, os.PathLike):
        root = os.fspath(root)
    if not isinstance(root, str) or not root:
        raise ValueError("Choose an existing local game directory.")
    supplied = Path(root)
    # Normalize only the starting directory. Collapsing the whole path first
    # would hide a symlink or junction immediately followed by '..'.
    root = Path(os.path.abspath(supplied.anchor or "."))
    if root.drive.startswith("\\\\") or supplied.drive.startswith("\\\\"):
        raise ValueError("Choose a local game directory.")
    for part in (*reversed(root.parents), root):
        _check(part.lstat(), directory=True)
    parts = supplied.parts[1:] if supplied.anchor else supplied.parts
    for part in parts:
        if part == "..":
            root = root.parent
        else:
            if Path(part).drive:
                raise ValueError("Choose a local game directory.")
            root = root / part
            _check(root.lstat(), directory=True)
    folder = root / ".gamedev"
    try:
        _check(folder.lstat(), directory=True)
    except FileNotFoundError:
        pass
    return folder


def _open(path, *, lock=False):
    try:
        _check(path.lstat())
    except FileNotFoundError:
        if not lock:
            raise
    flags = os.O_RDWR | os.O_CREAT if lock else os.O_RDONLY
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(path, flags, 0o600)
    try:
        _check(os.fstat(fd))
        return os.fdopen(fd, "r+b" if lock else "rb")
    except BaseException:
        os.close(fd)
        raise


@contextmanager
def _writer(folder):
    folder.mkdir(mode=0o700, exist_ok=True)
    _check(folder.lstat(), directory=True)
    # Keep a stable inode across snapshot replacements. Closing releases the
    # OS lock even after a crash. Windows can lock a byte beyond EOF.
    with _open(folder / ".memory.lock", lock=True) as handle:
        deadline = time.monotonic() + LOCK_TIMEOUT
        while True:
            try:
                if os.name == "nt":
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as error:
                if error.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                    raise
                if time.monotonic() >= deadline:
                    raise TimeoutError("Game memory is busy. Read again before retrying.") from error
                time.sleep(0.02)
        yield


def read(root):
    """Return an independent snapshot without creating any files or directories."""
    path = _folder(root) / "memory.json"
    try:
        handle = _open(path)
    except FileNotFoundError:
        return {"schema_version": 1, "revision": 0, "entries": []}
    with handle:
        data = handle.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError(f"Game memory exceeds {MAX_BYTES} bytes.")
    snapshot = _parse(data.decode("utf-8"))
    _validate(snapshot)
    return snapshot


if os.name == "nt":
    class _SecurityAttributes(ctypes.Structure):
        _fields_ = [("length", wintypes.DWORD), ("descriptor", wintypes.LPVOID),
                    ("inherit", wintypes.BOOL)]

    _kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    _security = ctypes.WinDLL("advapi32", use_last_error=True)
    _kernel.CreateFileW.restype = wintypes.HANDLE
    _kernel.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                    ctypes.POINTER(_SecurityAttributes), wintypes.DWORD,
                                    wintypes.DWORD, wintypes.HANDLE)

    def _win_check(ok):
        if not ok:
            raise ctypes.WinError(ctypes.get_last_error())

    def _user_sid():
        token = wintypes.HANDLE()
        # Current process, TOKEN_QUERY, TokenUser. TOKEN_USER starts with PSID.
        _win_check(_security.OpenProcessToken(wintypes.HANDLE(-1), 0x8, byref(token)))
        try:
            size = wintypes.DWORD()
            _security.GetTokenInformation(token, 1, None, 0, byref(size))
            if ctypes.get_last_error() != 122:  # ERROR_INSUFFICIENT_BUFFER
                raise ctypes.WinError(ctypes.get_last_error())
            user = ctypes.create_string_buffer(size.value)
            _win_check(_security.GetTokenInformation(token, 1, user, size, byref(size)))
            sid = wintypes.LPWSTR()
            _win_check(_security.ConvertSidToStringSidW(wintypes.LPVOID.from_buffer(user), byref(sid)))
            try:
                return sid.value
            finally:
                _kernel.LocalFree(sid)
        finally:
            _kernel.CloseHandle(token)

    def _require_persistent_acls(handle):
        flags = wintypes.DWORD()
        _win_check(_kernel.GetVolumeInformationByHandleW(handle, None, 0, None, None, byref(flags), None, 0))
        if not flags.value & 0x8:  # FILE_PERSISTENT_ACLS
            raise PermissionError("Game memory requires persistent Windows file permissions.")

    def _private_temp(folder):
        # Set the owner and protected, user-only DACL at creation. Tightening
        # permissions afterwards could leave another reader's handle open.
        sid = _user_sid()
        descriptor = wintypes.LPVOID()
        sddl = f"O:{sid}D:P(A;;FA;;;{sid})"
        _win_check(_security.ConvertStringSecurityDescriptorToSecurityDescriptorW(
            sddl, 1, byref(descriptor), None))
        try:
            attributes = _SecurityAttributes(ctypes.sizeof(_SecurityAttributes), descriptor, False)
            path = folder / f".memory-{secrets.token_hex(16)}.tmp"
            # GENERIC_READ | GENERIC_WRITE, no sharing, CREATE_NEW.
            raw = _kernel.CreateFileW(str(path), 0xC0000000, 0, byref(attributes), 1, 0, None)
            _win_check(raw != wintypes.HANDLE(-1).value)
        finally:
            _kernel.LocalFree(descriptor)
        handle = wintypes.HANDLE(raw)
        try:
            _require_persistent_acls(handle)
            fd = msvcrt.open_osfhandle(raw, os.O_BINARY | os.O_WRONLY)
        except BaseException:
            _kernel.CloseHandle(handle)
            path.unlink(missing_ok=True)
            raise
        return fd, path  # The descriptor now owns the handle.
else:
    def _private_temp(folder):
        return tempfile.mkstemp(dir=folder, prefix=".memory-", suffix=".tmp")


def _sync_directory(path):
    if os.name == "nt":
        return
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError as error:
        if error.errno not in (errno.EINVAL, errno.ENOTSUP, errno.EOPNOTSUPP, errno.ENOSYS):
            raise


def _save(folder, snapshot):
    _validate(snapshot)
    data = (json.dumps(snapshot, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode("utf-8")
    if len(data) > MAX_BYTES:
        raise ValueError(f"Game memory exceeds {MAX_BYTES} bytes.")
    target = folder / "memory.json"
    # The first successful write must also persist the .gamedev entry,
    # even if an earlier failed write created the directory.
    if snapshot["revision"] == 1:
        _sync_directory(folder.parent)
    fd, temporary = _private_temp(folder)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        # A Windows reader can briefly prevent a rename.
        deadline = time.monotonic() + LOCK_TIMEOUT
        while True:
            try:
                os.replace(temporary, target)
                break
            except PermissionError as error:
                if getattr(error, "winerror", None) not in (5, 32) or time.monotonic() >= deadline:
                    raise
                time.sleep(0.02)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    _sync_directory(folder)


def _change(root, category, key, value, revision):
    _revision(revision)
    folder = _folder(root)
    with _writer(folder):
        snapshot = read(folder.parent)
        if snapshot["revision"] != revision:
            raise ValueError(f"Stale revision {revision}. Read revision {snapshot['revision']} and reconcile.")
        entries = snapshot["entries"]
        for index, entry in enumerate(entries):
            if (entry["category"], entry["key"]) == (category, key):
                if value is None:
                    del entries[index]
                else:
                    entry["value"] = value
                break
        else:
            if value is None:
                raise ValueError("No such game memory entry.")
            entries.append({"category": category, "key": key, "value": value})
        snapshot["revision"] += 1
        _save(folder, snapshot)
        return snapshot


def put(root, category, key, value, *, revision):
    """Insert or replace one entry at the expected revision. Return the new snapshot."""
    _identity(category, key)
    value = _validated_value(category, value)
    return _change(root, category, key, value, revision)


def forget(root, category, key, *, revision):
    """Remove one existing entry at the expected revision. Return the new snapshot."""
    _identity(category, key)
    return _change(root, category, key, None, revision)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("show").add_argument("root")
    for action in ("put", "forget"):
        command = commands.add_parser(action)
        command.add_argument("root")
        command.add_argument("category", choices=CATEGORIES)
        command.add_argument("key")
        if action == "put":
            command.add_argument("value")
            command.add_argument("--json", action="store_true", help="Parse VALUE as JSON instead of text.")
        command.add_argument("--revision", type=int, required=True)
    args = parser.parse_args(argv)
    try:
        if args.action == "show":
            snapshot = read(args.root)
        elif args.action == "put":
            if len(args.value) > MAX_BYTES:
                raise ValueError("Game memory value exceeds the file size limit.")
            value = _parse(args.value) if args.json else args.value
            snapshot = put(args.root, args.category, args.key, value, revision=args.revision)
        else:
            snapshot = forget(args.root, args.category, args.key, revision=args.revision)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(snapshot, indent=2))


if __name__ == "__main__":
    main()
