// Copyright 2026 Anthropic PBC
// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Modified by TOS Network in 2026.

// Compare the inlined operations with a separate function: inlined u16 operations must narrow
// their operands. Atomic loads keep the test from being constant-folded.

use std::sync::atomic::{AtomicU32, Ordering};

static SEED: AtomicU32 = AtomicU32::new(0);

#[inline(always)]
pub fn m_max(a: u32, b: u32) -> u32 {
    (a as u16).max(b as u16) as u32
}
#[inline(always)]
pub fn m_min(a: u32, b: u32) -> u32 {
    (a as u16).min(b as u16) as u32
}
#[inline(always)]
pub fn m_mid(a: u32, b: u32) -> u32 {
    (a as u16).midpoint(b as u16) as u32
}
#[inline(always)]
pub fn m_absdiff(a: u32, b: u32) -> u32 {
    (a as u16).abs_diff(b as u16) as u32
}

#[inline(never)]
fn reference(a: u16, b: u16) -> (u32, u32, u32, u32) {
    (
        a.max(b) as u32,
        a.min(b) as u32,
        a.midpoint(b) as u32,
        a.abs_diff(b) as u32,
    )
}

fn main() {
    let values = [
        0u32,
        1,
        32767,
        32768,
        65534,
        65535,
        65536,
        65537,
        131071,
        u32::MAX,
    ];
    for original in values {
        SEED.store(original, Ordering::Relaxed);
        let a = SEED.load(Ordering::Relaxed);
        for other in values {
            SEED.store(other, Ordering::Relaxed);
            let b = SEED.load(Ordering::Relaxed);
            let x = original & 65535;
            let y = other & 65535;
            let expected = reference(x as u16, y as u16);
            let (lo, hi) = if x < y { (x, y) } else { (y, x) };
            assert_eq!(expected, (hi, lo, (x + y) / 2, hi - lo));
            let result = (m_max(a, b), m_min(a, b), m_mid(a, b), m_absdiff(a, b));
            assert_eq!(result, expected, "{original}, {other}");
        }
    }
    println!("100 pairs");
}
