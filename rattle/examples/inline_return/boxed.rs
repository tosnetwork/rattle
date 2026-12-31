// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0

type Storage = Option<Box<[u8; N]>>;

fn make(byte: u8, present: bool) -> Storage {
    if present {
        Some(Box::new([byte; N]))
    } else {
        None
    }
}

fn payload<'a>(hit: &'a Match<'_>) -> Option<&'a [u8; N]> {
    hit.path.as_deref()
}
