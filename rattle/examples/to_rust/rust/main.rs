// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0

// #[total]
// ensures { a ≤ result }
// ensures right { b ≤ result }
// ensures chosen { (result ≡ a) ⊎ (result ≡ b) }
fn larger(a: u8, b: u8) -> u8 {
    if a < b {
        b
    } else {
        a
    }
}

fn main() {
    for a in 0..=255u8 {
        for b in 0..=255u8 {
            println!("{}", larger(a, b));
        }
    }
}
