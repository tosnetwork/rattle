// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0

type Storage = [u8; N];

fn make(byte: u8, present: bool) -> Storage {
    [if present { byte } else { 0 }; N]
}

fn payload<'a>(hit: &'a Match<'_>) -> Option<&'a [u8; N]> {
    if hit.len == 0 {
        None
    } else {
        Some(&hit.path)
    }
}
