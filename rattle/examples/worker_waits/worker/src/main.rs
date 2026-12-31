// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0

use std::sync::mpsc::{channel, RecvTimeoutError};
use std::thread;
use std::time::Duration;

fn main() {
    let probe = std::env::args().nth(1).is_some();
    let (send, work) = channel::<u32>();
    let (reply, receive) = channel::<u32>();
    let deadline = Duration::from_secs(2);
    let worker = thread::spawn(move || {
        if probe {
            // The parent waits for this acknowledgement before sending work.
            assert!(matches!(
                work.recv_timeout(Duration::from_millis(1)),
                Err(RecvTimeoutError::Timeout)
            ));
            reply.send(0).unwrap();
        }
        let mut n = 0u32;
        while let Ok(x) = work.recv() {
            reply.send(x + 17).unwrap();
            n += 1;
        }
        n
    });
    if probe {
        assert_eq!(receive.recv_timeout(deadline).unwrap(), 0);
    }
    for i in 0..100u32 {
        send.send(i).unwrap();
        assert_eq!(receive.recv_timeout(deadline).unwrap(), i + 17);
    }
    drop(send);
    assert_eq!(worker.join().unwrap(), 100);
    assert!(matches!(
        receive.recv_timeout(deadline),
        Err(RecvTimeoutError::Disconnected)
    ));
}
