// Copyright 2026 Anthropic PBC
// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Modified by TOS Network in 2026.

//! Holds each Lean constant that the translator knows by name to the one that it was written for.
//! base/NAMES.tsv and the passes find constants by name, so a project that declares another constant of such a name would get the
//! base's meaning for it, and a theorem that is false in Lean could pass. base/MARKS.tsv has a SHA-256 mark of each of these constants.
//! A mark covers the kind, type and value, and the marks of all constants in them, so nothing below the name can differ either.
//! `tr marks DUMP BASE NAMES` writes the table (`run.sh marks`).
use crate::env::{Env, Name};
use crate::util::*;

pub type Mark = [u8; 32];

/// The names that the translator makes itself. A dump that declares one that the base has is refused.
fn is_made(s: &str) -> bool { s.starts_with("TrBase.") || s.ends_with(".nat") || s.ends_with(".nat_eq") }

/// Lean's names in base/NAMES.tsv, each once.
fn in_base(base: &str) -> Vec<String> {
    let mut names: Vec<String> = read(&format!("{base}/NAMES.tsv")).lines().skip(1).filter_map(|l| l.split('\t').next()).map(String::from).collect();
    names.sort();
    names.dedup();
    names
}
fn read(path: &str) -> String { std::fs::read_to_string(path).unwrap_or_else(|e| panic!("{path}: {e}")) }
fn hex(m: &Mark) -> String { m.iter().map(|b| format!("{b:02x}")).collect() }

/// What is wrong with a dump, a line for each constant. `mark` gives a constant's mark, or None if the dump doesn't declare it.
fn faults(names: &[String], table: &str, mut mark: impl FnMut(&str) -> Option<Mark>) -> Vec<String> {
    let rows: Map<&str, &str> = table.lines().skip(1).filter_map(|l| l.split_once('\t')).collect();
    let mut out = vec![];
    for s in names.iter().filter(|s| !rows.contains_key(s.as_str())) {
        if mark(s).is_some() { out.push(if is_made(s) { format!("{s}: the translator makes this name itself") } else { format!("{s}: base/MARKS.tsv has no row for it") }) }
    }
    for (s, want) in rows { if mark(s).is_some_and(|m| hex(&m) != want) { out.push(format!("{s}: not the constant that the translator was written for")) } }
    out.sort();
    out
}

/// Stops unless each known name that the dump declares is the known constant. This comes before the overrides and the twins.
pub fn check(env: &Env, base: &str) {
    let mut marks = Marks { env, done: Map::default() };
    let bad = faults(&in_base(base), &read(&format!("{base}/MARKS.tsv")), |s| marks.of(s));
    if bad.is_empty() { return }
    eprintln!("These constants would get the meaning of Lean's or Mathlib's of the same name, so nothing is translated:");
    for b in &bad { eprintln!("  {b}") }
    eprintln!("If they are the project's own, rename them. If they are Lean's or Mathlib's in another version, review the changes from `run.sh marks`, then check the base with `run.sh base`.");
    std::process::exit(2)
}

/// Writes the table for the names of base/NAMES.tsv, and for those of the file `more` that the dump declares.
pub fn write(env: &Env, base: &str, more: &str) {
    let mut marks = Marks { env, done: Map::default() };
    let known = in_base(base);
    let mut names: Vec<String> = known.iter().cloned().chain(read(more).lines().map(String::from)).filter(|s| !is_made(s)).collect();
    names.sort();
    names.dedup();
    let (mut out, mut missing) = (String::from("lean\tmark\n"), vec![]);
    for s in &names {
        match marks.of(s) { Some(m) => out += &format!("{s}\t{}\n", hex(&m)), None => if known.contains(s) { missing.push(s.as_str()) } }
    }
    if !missing.is_empty() { eprintln!("the dump doesn't declare: {}", missing.join(", ")); std::process::exit(2) }
    std::fs::write(format!("{base}/MARKS.tsv"), out).unwrap();
}

/// The marks of a dump's constants, each made when it is first needed.
struct Marks<'a> { env: &'a Env, done: Map<Name, Mark> }
impl Marks<'_> {
    fn of(&mut self, s: &str) -> Option<Mark> {
        let c = self.env.declared(s)?;
        // A block is marked after all that it uses. The stack is explicit, since the chains are long.
        let (mut stack, mut open) = (vec![c], Set::default());
        while let Some(&c) = stack.last() {
            if self.done.contains_key(&c) { stack.pop(); continue }
            let block = self.env.block_of(c);
            let mut uses: Vec<Name> = block.iter().flat_map(|&m| self.env.uses_in(m)).filter(|u| !block.contains(u) && !self.done.contains_key(u)).collect();
            uses.sort_unstable();
            uses.dedup();
            if !uses.is_empty() {
                assert!(open.insert(c), "{} uses itself", self.env.names[c as usize]);
                stack.extend(uses);
                continue;
            }
            let mut all = Sha::default();
            for &m in &block {
                all.text(&self.env.names[m as usize]);
                self.env.digest(m, &mut all, &|h, u| match block.iter().position(|&m| m == u) { Some(k) => { h.word(0); h.word(k as u32) } None => { h.word(1); h.bytes(&self.done[&u]) } });
            }
            let all = all.end();
            for &m in &block {
                let mut h = Sha::default();
                h.bytes(&all);
                h.text(&self.env.names[m as usize]);
                self.done.insert(m, h.end());
            }
        }
        self.done.get(&c).copied()
    }
}

/// SHA-256 (FIPS 180-4). The translator has no dependencies, and a mark must be hard to forge.
pub struct Sha { state: [u32; 8], part: [u8; 64], len: u64 }
impl Default for Sha {
    fn default() -> Sha { Sha { state: [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19], part: [0; 64], len: 0 } }
}
const K: [u32; 64] = [
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
];
impl Sha {
    pub fn word(&mut self, x: u32) { self.bytes(&x.to_le_bytes()) }
    /// The length comes first, so that no two lists of texts give the same bytes.
    pub fn text(&mut self, s: &str) { self.word(s.len() as u32); self.bytes(s.as_bytes()) }
    pub fn bytes(&mut self, bytes: &[u8]) {
        for &b in bytes {
            self.part[self.len as usize % 64] = b;
            self.len += 1;
            if self.len % 64 == 0 { self.block() }
        }
    }
    pub fn end(mut self) -> Mark {
        let bits = self.len * 8;
        self.bytes(&[0x80]);
        while self.len % 64 != 56 { self.bytes(&[0]) }
        self.bytes(&bits.to_be_bytes());
        let mut out = [0; 32];
        for (o, x) in out.chunks_exact_mut(4).zip(self.state) { o.copy_from_slice(&x.to_be_bytes()) }
        out
    }
    fn block(&mut self) {
        let mut w = [0u32; 64];
        for (x, b) in w.iter_mut().zip(self.part.chunks_exact(4)) { *x = u32::from_be_bytes(b.try_into().unwrap()) }
        for i in 16..64 {
            let (a, b) = (w[i - 15], w[i - 2]);
            let (a, b) = (a.rotate_right(7) ^ a.rotate_right(18) ^ a >> 3, b.rotate_right(17) ^ b.rotate_right(19) ^ b >> 10);
            w[i] = w[i - 16].wrapping_add(a).wrapping_add(w[i - 7]).wrapping_add(b);
        }
        let [mut a, mut b, mut c, mut d, mut e, mut f, mut g, mut h] = self.state;
        for i in 0..64 {
            let x = h.wrapping_add(e.rotate_right(6) ^ e.rotate_right(11) ^ e.rotate_right(25)).wrapping_add(e & f ^ !e & g).wrapping_add(K[i]).wrapping_add(w[i]);
            let y = (a.rotate_right(2) ^ a.rotate_right(13) ^ a.rotate_right(22)).wrapping_add(a & b ^ a & c ^ b & c);
            (h, g, f, e, d, c, b, a) = (g, f, e, d.wrapping_add(x), c, b, a, x.wrapping_add(y));
        }
        for (s, x) in self.state.iter_mut().zip([a, b, c, d, e, f, g, h]) { *s = s.wrapping_add(x) }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sha(parts: &[&str]) -> String {
        let mut h = Sha::default();
        for p in parts { h.bytes(p.as_bytes()) }
        hex(&h.end())
    }
    #[test]
    fn sha_gives_the_published_values() {
        assert_eq!(sha(&[]), "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
        assert_eq!(sha(&["a", "bc"]), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
        assert_eq!(sha(&["abcdbcdecdefdefgefghfghighijhijk", "ijkljklmklmnlmnomnopnopq"]), "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1");
    }
    #[test]
    fn a_known_name_must_have_the_known_mark() {
        let names: Vec<String> = ["Eq", "VAdd", "New", "Nat.add.nat"].map(String::from).into();
        let table = format!("lean\tmark\nEq\t{}\nVAdd\t{}\nAnd\t{}\n", hex(&[1; 32]), hex(&[2; 32]), hex(&[3; 32]));
        let honest = |s: &str| match s { "Eq" => Some([1; 32]), "VAdd" => Some([2; 32]), _ => None };
        assert!(faults(&names, &table, |_| None).is_empty());
        assert!(faults(&names, &table, honest).is_empty());
        assert_eq!(faults(&names, &table, |s| if s == "VAdd" { Some([9; 32]) } else { honest(s) }), ["VAdd: not the constant that the translator was written for"]);
        // A name that only the passes know, one with no row, and one that the translator makes.
        for forged in ["And", "New", "Nat.add.nat"] { assert_eq!(faults(&names, &table, |s| (s == forged).then_some([9; 32])).len(), 1, "{forged}") }
    }
    #[test]
    fn each_name_of_the_base_has_a_mark() {
        let base = concat!(env!("CARGO_MANIFEST_DIR"), "/base");
        let table = read(&format!("{base}/MARKS.tsv"));
        let rows: Set<&str> = table.lines().skip(1).filter_map(|l| Some(l.split_once('\t')?.0)).collect();
        let missing: Vec<String> = in_base(base).into_iter().filter(|s| !is_made(s) && !rows.contains(s.as_str())).collect();
        assert!(missing.is_empty(), "base/MARKS.tsv has no row for {missing:?}; `run.sh marks` writes it");
    }
}
