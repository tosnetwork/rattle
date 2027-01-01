# Copyright 2026 TOS Network
"""Exercise the proof host's DLL and target checks without executing a PE."""

import unittest

from arm_proof import check_bindings


class ArmProofTests(unittest.TestCase):
    def test_bindings(self):
        imports = """Format: COFF-ARM64
Import {
  Name: antt.dll
  Symbol: rattle_shim_read (0)
  Symbol: rattle_shim_write (1)
}
Import {
  Name: kernel32.dll
  Symbol: ExitProcess (1)
}
"""
        exports = """Format: COFF-ARM64
Export {
  Name: rattle_shim_read
}
Export {
  Name: rattle_shim_write
}
"""
        self.assertEqual(check_bindings(imports, exports), 2)
        for left, right in (
            (imports.replace("antt.dll", "other.dll"), exports),
            (imports, exports.replace("write", "wrong")),
            (imports.replace("ARM64", "x86-64"), exports),
            (imports, exports.replace("ARM64", "x86-64")),
            (imports.replace("rattle_shim_read", "foreign"), exports),
            (imports.replace("write", "read"), exports),
        ):
            with self.subTest(left=left, right=right), self.assertRaises(ValueError):
                check_bindings(left, right)
