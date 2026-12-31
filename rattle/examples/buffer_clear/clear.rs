// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0

#[inline(never)]
fn sum(bytes: &[u8; 128]) -> u32 {
    let mut total = 0u32;
    for byte in bytes {
        total += *byte as u32;
    }
    total
}

#[inline(never)]
fn probe(value: u8) -> u32 {
    let mut bytes = [value; 128];
    let before = sum(&bytes);
    bytes.fill(0);
    assert_eq!(sum(&bytes), 0);
    before
}

#[inline(never)]
fn last_use(value: u8) -> u32 {
    let mut bytes = [value; 128];
    let before = sum(&bytes);
    bytes.fill(0);
    before
}

fn main() {
    let value = std::env::args().count() as u8;
    assert_eq!(probe(value), 128 * value as u32);
    assert_eq!(last_use(value), 128 * value as u32);
}
