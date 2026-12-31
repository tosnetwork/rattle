// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0

use std::collections::HashMap;
use std::hash::{BuildHasher, DefaultHasher, Hash, Hasher};

struct Seed(u64, u64);

impl BuildHasher for Seed {
    type Hasher = DefaultHasher;

    fn build_hasher(&self) -> DefaultHasher {
        DefaultHasher::new_with_keys(self.0, self.1)
    }
}

#[derive(PartialEq, Eq)]
struct Key(u32);

impl Hash for Key {
    fn hash<H: Hasher>(&self, state: &mut H) {
        // Distinct keys deliberately share a bucket input.
        (self.0 % 8).hash(state);
    }
}

type Table = HashMap<Key, u32, Seed>;

fn check_builder(map: &Table, a: u64, b: u64) {
    let held = map.hasher();
    assert_eq!((held.0, held.1), (a, b));
    for k in 0..8 {
        let mut reference = DefaultHasher::new_with_keys(a, b);
        Key(k).hash(&mut reference);
        assert_eq!(held.hash_one(Key(k)), reference.finish());
    }
}

fn main() {
    let mut left = Table::with_hasher(Seed(1, 2));
    let mut right = Table::with_hasher(Seed(3, 4));
    for k in 0..80 {
        assert_eq!(left.insert(Key(k), k + 1), None);
        assert_eq!(right.insert(Key(k), k + 100), None);
    }
    let old = left.capacity();
    left.reserve(old + 1);
    assert!(left.capacity() > old);
    check_builder(&left, 1, 2);
    check_builder(&right, 3, 4);
    for k in 0..80 {
        assert_eq!(left.get(&Key(k)), Some(&(k + 1)));
        assert_eq!(left.insert(Key(k), k), Some(k + 1));
        assert_eq!(left.remove(&Key(k)), Some(k));
        assert_eq!(left.remove(&Key(k)), None);
        assert_eq!(right.get(&Key(k)), Some(&(k + 100)));
    }
    assert!(left.is_empty());
    assert_eq!(right.len(), 80);
    for k in (0..80).rev() {
        assert_eq!(right.remove(&Key(k)), Some(k + 100));
        assert_eq!(right.get(&Key(k)), None);
    }
    assert!(right.is_empty());
    check_builder(&left, 1, 2);
    check_builder(&right, 3, 4);
}
