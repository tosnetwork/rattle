// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0

#[inline(never)]
fn warmup(mut x: u32) -> u32 {
    // Insert steps here.
    x
}

#[inline(never)]
fn accumulate(dst: &mut [u32; 256], src: &[u32; 256], k: u32) {
    for i in 0..256 {
        dst[i] = dst[i] + src[i] * k;
    }
}
fn main() {
    println!("{}", warmup(std::env::args().count() as u32));
    let mut dst = [1; 256];
    let mut src = [0; 256];
    for i in 0..256 {
        src[i] = i as u32;
    }
    let k = if std::env::args().count() > 1 {
        u32::MAX
    } else {
        3
    };
    for _ in 0..100_000 {
        accumulate(&mut dst, &src, k);
    }
    for i in 0..256 {
        assert_eq!(
            dst[i],
            1u32.wrapping_add((i as u32).wrapping_mul(k).wrapping_mul(100_000))
        );
    }
    println!("{}", dst[255]);
}
