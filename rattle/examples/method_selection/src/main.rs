// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0

trait AtMostOne {
    fn try_push(&mut self, item: u8) -> Result<(), u8>;
}

impl AtMostOne for Vec<u8> {
    fn try_push(&mut self, item: u8) -> Result<(), u8> {
        if self.is_empty() {
            self.push(item);
            Ok(())
        } else {
            Err(item)
        }
    }
}

fn main() {
    let mut dot = Vec::with_capacity(2);
    let mut named = Vec::with_capacity(2);
    let mut qualified = Vec::with_capacity(2);
    let mut by_type = Vec::with_capacity(2);
    for v in [&mut dot, &mut named, &mut qualified, &mut by_type] {
        v.push(4u8);
    }
    let _ = dot.try_push(9u8);
    let _ = AtMostOne::try_push(&mut named, 9u8);
    let _ = <Vec<u8> as AtMostOne>::try_push(&mut qualified, 9u8);
    let _ = Vec::try_push(&mut by_type, 9u8);
    println!(
        "{} {} {} {}",
        dot.len(),
        named.len(),
        qualified.len(),
        by_type.len()
    );
}
