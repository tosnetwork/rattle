# Copyright 2026 TOS Network
"""Check the preview kit's move between its two sample builds."""

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from package import relocate


def denied(code):
    error = PermissionError("rename")
    error.winerror = code
    return error


class RelocationTests(unittest.TestCase):
    @patch("package.sleep")
    def test_transient(self, wait):
        kit = Mock()
        target = Path("另一份 Rattle kit")
        kit.rename.side_effect = [denied(5), denied(32), target]
        self.assertEqual(relocate(kit, target), target)
        self.assertEqual(wait.call_count, 2)
        self.assertEqual(kit.rename.call_count, 3)
        for call in kit.rename.call_args_list:
            self.assertEqual(call.args, (target,))

    @patch("package.sleep")
    def test_permanent(self, wait):
        kit = Mock()
        error = denied(5)
        kit.rename.side_effect = error
        with self.assertRaises(PermissionError) as raised:
            relocate(kit, Path("target"))
        self.assertIs(raised.exception, error)
        self.assertEqual(kit.rename.call_count, 6)
        self.assertEqual(wait.call_count, 5)

    @patch("package.sleep")
    def test_unrelated(self, wait):
        for error in (denied(1314), PermissionError(), FileExistsError()):
            kit = Mock()
            kit.rename.side_effect = error
            with self.assertRaises(type(error)):
                relocate(kit, Path("target"))
            kit.rename.assert_called_once()
        wait.assert_not_called()

    @unittest.skipUnless(os.name == "nt", "requires Windows sharing semantics")
    def test_directory_handle(self):
        import ctypes
        from ctypes import wintypes as w

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        create = kernel.CreateFileW
        create.argtypes = [
            w.LPCWSTR,
            w.DWORD,
            w.DWORD,
            w.LPVOID,
            w.DWORD,
            w.DWORD,
            w.HANDLE,
        ]
        create.restype = w.HANDLE
        close = kernel.CloseHandle
        close.argtypes = [w.HANDLE]
        close.restype = w.BOOL
        with TemporaryDirectory() as folder:
            kit = Path(folder) / "kit"
            kit.mkdir()
            target = kit.with_name("另一份 Rattle kit")
            # OPEN_EXISTING and FILE_FLAG_BACKUP_SEMANTICS, without FILE_SHARE_DELETE.
            handle = create(str(kit), 1, 3, None, 3, 0x02000000, None)
            if handle == w.HANDLE(-1).value:
                raise ctypes.WinError(ctypes.get_last_error())

            def release(delay):
                nonlocal handle
                if handle is not None:
                    self.assertTrue(close(handle))
                    handle = None

            try:
                with patch("package.sleep", side_effect=release) as wait:
                    self.assertEqual(relocate(kit, target), target)
                    wait.assert_called()
                self.assertTrue(target.is_dir())
                self.assertFalse(kit.exists())
            finally:
                release(0)
