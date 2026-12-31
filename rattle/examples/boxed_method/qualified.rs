// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0

trait Which {
    fn which(&self) -> u32;
}

impl Which for str {
    fn which(&self) -> u32 {
        11
    }
}

impl Which for u8 {
    fn which(&self) -> u32 {
        22
    }
}

impl<T: ?Sized + Which> Which for Box<T> {
    fn which(&self) -> u32 {
        33
    }
}

fn main() {
    let text: Box<str> = "test".into();
    let number = Box::new(8u8);
    println!(
        "{} {} {} {}",
        text.which(),
        (*text).which(),
        <str as Which>::which(&*text),
        <Box<str> as Which>::which(&text)
    );
    println!(
        "{} {} {} {}",
        number.which(),
        (*number).which(),
        <u8 as Which>::which(&*number),
        <Box<u8> as Which>::which(&number)
    );
}
