# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0

import unittest

from check_sdk import generate

TABLE = """pub const WINDOWS_DLLS: &[&str] = &["KERNEL32.dll"];
pub const WINDOWS_IMPORTS: &[(u8, &str)] = &[
    (0, "SetConsoleOutputCP"),
    (0, "TlsAlloc"),
];
"""
RUNTIME = """#define CALL(type, name) ((type)(iat[SLOT_##name]))
typedef int i32;
typedef i32(API *fn_SetConsoleCP)(unsigned);
CALL(
    fn_SetConsoleCP, SetConsoleOutputCP)(65001);
"""
ASM = "call [r15 + IAT_TlsAlloc]"


class SdkTests(unittest.TestCase):
    def test_shared_typedef_and_assembly_export(self):
        source = generate(TABLE, RUNTIME, ASM)
        self.assertIn(
            "matches(runtime::fn_SetConsoleCP{}, &::SetConsoleOutputCP)", source
        )
        self.assertIn('exported("KERNEL32.dll", "TlsAlloc")', source)
        self.assertEqual(source.count("static_assert"), 1)

    def test_unmatched(self):
        for table, runtime, assembly in (
            (TABLE, RUNTIME, ""),
            (TABLE.replace("TlsAlloc", "TlsFree"), RUNTIME, ASM),
            (TABLE.replace("(0,", "(1,"), RUNTIME, ASM),
            (TABLE, RUNTIME.replace("typedef i32", "// typedef i32"), ASM),
            (TABLE, RUNTIME + "CALL(bad, TlsAlloc)();", ASM),
        ):
            with (
                self.subTest(table=table, runtime=runtime, assembly=assembly),
                self.assertRaises(ValueError),
            ):
                generate(table, runtime, assembly)
