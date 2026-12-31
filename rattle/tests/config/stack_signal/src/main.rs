// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0

fn sum_frames(remaining: u64, values: [u64; 16]) -> u64 {
    if remaining == 0 {
        return values[0];
    }
    let index = (remaining % 16) as usize;
    let rest = sum_frames(remaining - 1, values);
    rest + values[index]
}

fn main() {
    let depth = std::env::args().nth(1).unwrap().parse::<u64>().unwrap();
    println!("started");
    println!("{}", sum_frames(depth, [1; 16]));
}
