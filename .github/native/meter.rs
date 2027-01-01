// Copyright 2026 TOS Network
//! Check the public watcher in an optimized client, without changing the library.
use antt_meter::{resident, run};
use std::{hint::black_box, sync::mpsc, thread::Builder, time::Duration};

fn main() {
    assert!(!cfg!(debug_assertions));
    let Some(before) = resident() else {
        eprintln!("meter probe: process RSS unavailable, enforcement cannot be confirmed");
        std::process::exit(2);
    };
    let limit = before + (32 << 20);
    let (tx, rx) = mpsc::sync_channel(1);
    let mut callback = None;
    let touched = run(
        Builder::new(),
        limit,
        |held| {
            callback = Some(held);
            tx.send(()).unwrap();
        },
        move |_| {
            let mut bytes = vec![0u8; 64 << 20];
            for page in bytes.chunks_mut(4096) {
                page[0] = 1;
            }
            let sample = resident().expect("worker RSS unavailable");
            rx.recv_timeout(Duration::from_secs(10))
                .expect("no over-limit callback during the allocation");
            black_box(&bytes);
            sample
        },
    )
    .unwrap()
    .unwrap();
    let over = callback.expect("no callback");
    assert!(touched >= before + (48 << 20) && over > limit);
    println!(
        r#"{{"os":"{}","before":{before},"limit":{limit},"touched":{touched},"over":{over}}}"#,
        std::env::consts::OS
    );
}
