// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0

const N: usize = 128;
const CELLS: usize = N * N;

#[inline(never)]
fn multiply(a: &[i32; CELLS], b: &[i32; CELLS], c: &mut [i32; CELLS]) {
    for i in 0..N {
        for k in 0..N {
            let x = a[i * N + k];
            for j in 0..N {
                c[i * N + j] += x * b[k * N + j];
            }
        }
    }
}

fn main() {
    let mode = std::env::args().nth(1).unwrap().parse::<u32>().unwrap();
    let mut a = [0i32; CELLS];
    let mut b = [0i32; CELLS];
    let mut c = [0i32; CELLS];
    if mode < 2 {
        for p in 0..CELLS {
            a[p] = (p % 97) as i32 - 48;
            b[p] = (p % 89) as i32 - 44;
        }
    } else {
        a[0] = if mode == 2 { i32::MAX } else { i32::MIN };
        b[N - 1] = if mode == 2 { 2 } else { 1 };
        if mode == 3 {
            c[N - 1] = -1;
        }
    }
    let rounds = if mode == 1 { 32 } else { 1 };
    for _ in 0..rounds {
        multiply(&a, &b, &mut c);
    }
    if mode == 1 {
        let mut sum = 0i64;
        for p in 0..CELLS {
            sum += c[p] as i64;
        }
        println!("{}", sum);
    } else {
        for p in 0..CELLS {
            println!("{}", c[p]);
        }
    }
}
