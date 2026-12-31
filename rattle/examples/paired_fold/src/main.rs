// Copyright 2026 TOS Network

//! Feed two reducers from the same iterator, keeping both accumulators between batches.

fn paired_fold<I, A, B, F, G>(items: I, start: (A, B), mut left: F, mut right: G) -> (A, B)
where
    I: Iterator,
    I::Item: Copy,
    F: FnMut(A, I::Item) -> A,
    G: FnMut(B, I::Item) -> B,
{
    items.fold(start, |(a, b), item| (left(a, item), right(b, item)))
}

fn count_sum(bytes: &[u8], start: (usize, u64)) -> (usize, u64) {
    paired_fold(
        bytes.iter(),
        start,
        |n, _| n + 1,
        |sum, &byte| sum + byte as u64,
    )
}

// Include a discarded row and a repeated value. Both reducers depend on order.
fn check_stream() {
    let rows = [3u32, 0, 7, 3, 2];
    let mut visits = 0;
    let values = rows
        .iter()
        .map(|&x| {
            visits += 1;
            x
        })
        .filter(|&x| x > 0);
    let pair = paired_fold(
        values,
        (0u32, 1u32),
        |digits, x| digits * 10 + x,
        |state, x| state * 2 + x,
    );
    assert_eq!(visits, rows.len());
    assert_eq!(pair, (3732, 76));
}

fn main() {
    check_stream();
    let input = [0, 1, 255, 37, 3, 5, 2, 16];
    for end in 0..=input.len() {
        let bytes = &input[..end];
        let both = count_sum(bytes, (0, 0));
        let sum = bytes.iter().fold(0u64, |s, &v| s + v as u64);
        assert_eq!(both, (bytes.iter().count(), sum));
        for mid in 0..=end {
            let first = count_sum(&bytes[..mid], (0, 0));
            let second = count_sum(&bytes[mid..], (0, 0));
            assert_eq!(both, (first.0 + second.0, first.1 + second.1));
            assert_eq!(both, count_sum(&bytes[mid..], first));
        }
    }
}
