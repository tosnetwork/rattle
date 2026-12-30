// Copyright 2026 Anthropic PBC
// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Modified by TOS Network in 2026.

//! `r#` must come before an identifier other than `_`, `crate`, `self`, `Self`, or `super`.

fn of_self() {
    let r#self = 1;
}

fn of_crate() {
    let r#crate = 1;
}

fn of_super() {
    let r#super = 1;
}

fn of_self_type() {
    let r#Self = 1;
}

fn of_underscore() {
    let r#_ = 1;
}

fn of_digit() {
    let r#0 = 1;
}

fn of_lifetime() {
    'r#self: loop {}
}
