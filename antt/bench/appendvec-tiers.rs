// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0

//! Run the same source against each revision from the antt directory.
//! cargo build --locked --release -p antt-appendvec
//! deps=target/release/deps
//! for file in target/release/build/libc/*/out/liblibc-*.rlib; do [ ! -f "$file" ] || deps=$(dirname "$file"); done
//! rustc --edition 2024 -O bench/appendvec-tiers.rs -L dependency="$deps" --extern antt_appendvec=target/release/libantt_appendvec.rlib -o /tmp/tiers
//! Each line reports the capacity, construction time in ns per empty index
//! (including drop), then ns per hit and per miss on a half-full index.
use antt_appendvec::AtomicIndex;
use std::hint::black_box;
use std::time::Instant;

fn hash(id: u32) -> u64 {
    u64::from(id).wrapping_mul(0x9e37_79b9_7f4a_7c15)
}

fn main() {
    for cap in [16384, 32768, 524288] {
        let now = Instant::now();
        for _ in 0..256 {
            black_box(AtomicIndex::with_capacity(black_box(cap)).unwrap());
        }
        let build = now.elapsed().as_nanos() / 256;
        let (index, mut writer) = AtomicIndex::with_capacity(cap).unwrap();
        let count = (cap / 2) as u32;
        for id in 0..count {
            writer.insert(hash(id), id).unwrap();
        }
        let probe = |offset: u32| {
            const N: u32 = 2_097_152;
            let now = Instant::now();
            let mut found = 0;
            for i in 0..N {
                let id = offset + (i.wrapping_mul(65537) & (count - 1));
                let hit = index.find(black_box(hash(id)), count, |k| k == id);
                found += u32::from(black_box(hit).is_some());
            }
            let ns = now.elapsed().as_nanos();
            assert_eq!(found, if offset == 0 { N } else { 0 });
            ns as f64 / f64::from(N)
        };
        println!("{cap} {build} {:.3} {:.3}", probe(0), probe(count));
    }
}
