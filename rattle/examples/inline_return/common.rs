// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0

use std::cell::Cell;

struct Match<'a> {
    id: u32,
    len: usize,
    path: Storage,
    drops: &'a Cell<u32>,
}

impl Drop for Match<'_> {
    fn drop(&mut self) {
        self.drops.set(self.drops.get() + 1);
    }
}

#[inline(never)]
fn lookup(id: u32, redirect: bool, drops: &Cell<u32>) -> Match<'_> {
    Match {
        id,
        len: if redirect { N } else { 0 },
        path: make(id as u8, redirect),
        drops,
    }
}

#[inline(never)]
fn consume(hit: &Match<'_>) -> u64 {
    let extra = match payload(hit) {
        None => 0,
        Some(bytes) => bytes[0] as u64 + bytes[N - 1] as u64,
    };
    hit.id as u64 + hit.len as u64 + extra
}

fn check() {
    let drops = Cell::new(0u32);
    for id in 0..256u32 {
        for present in [false, true] {
            let before = drops.get();
            let hit = lookup(id, present, &drops);
            let moved = hit;
            assert_eq!(moved.id, id);
            assert_eq!(moved.len, if present { N } else { 0 });
            match payload(&moved) {
                None => assert!(!present),
                Some(bytes) => {
                    assert!(present);
                    for i in 0..N {
                        assert_eq!(bytes[i], id as u8);
                    }
                }
            }
            assert_eq!(drops.get(), before);
            drop(moved);
            assert_eq!(drops.get(), before + 1);
        }
    }
    assert_eq!(drops.get(), 512);
}

fn main() {
    let period = std::env::args().nth(1).unwrap().parse::<u32>().unwrap();
    if period == 0 {
        check();
        return;
    }
    let drops = Cell::new(0u32);
    let mut sum = 0u64;
    for id in 0..1000000u32 {
        let hit = lookup(id, (id + 1) % period == 0, &drops);
        sum += consume(&hit);
    }
    assert_eq!(drops.get(), 1000000);
    println!("{}", sum);
}
