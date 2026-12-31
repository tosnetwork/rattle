// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0

use std::sync::Mutex;
use std::thread;

fn main() -> u8 {
    let handle = thread::spawn(|| 42u8);
    let value: u8 = handle.join().unwrap();
    let mutex = Mutex::new(value);
    let guard = mutex.lock().unwrap();
    if *guard == 42 { 0 } else { 1 }
}
