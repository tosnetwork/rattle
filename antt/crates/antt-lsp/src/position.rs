// Copyright 2026 Anthropic PBC
// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Modified by TOS Network in 2026.

//! Byte offsets ↔ the protocol's positions (zero-based line, UTF-16 code-unit column).

use serde_json::{Value, json};
use std::borrow::Cow;
use std::sync::OnceLock;

const STEP: usize = 1024;

struct LongLine {
    start: usize,
    // Absolute byte offset and UTF-16 column, at character boundaries.
    marks: OnceLock<Vec<(usize, u32)>>,
}

/// Line starts of one text, for converting both ways.
pub struct LineIndex<'a> {
    text: Cow<'a, str>,
    long: Vec<LongLine>,
    /// Byte offset of the first character of each line (line 0 starts at 0).
    starts: Vec<usize>,
}

impl<'a> LineIndex<'a> {
    pub fn new(text: &'a str) -> LineIndex<'a> {
        Self::index(Cow::Borrowed(text))
    }

    pub(crate) fn owned(text: String) -> LineIndex<'static> {
        LineIndex::index(Cow::Owned(text))
    }

    pub(crate) fn text(&self) -> &str {
        &self.text
    }

    fn index(text: Cow<'a, str>) -> Self {
        let mut starts = vec![0];
        for (i, b) in text.bytes().enumerate() {
            // LSP counts LF, CRLF and a lone CR as one line break each.
            if b == b'\n' || (b == b'\r' && text.as_bytes().get(i + 1) != Some(&b'\n')) {
                starts.push(i + 1);
            }
        }
        let mut long = Vec::new();
        for (line, &start) in starts.iter().enumerate() {
            let end = starts.get(line + 1).copied().unwrap_or(text.len());
            if end - start > STEP {
                long.push(LongLine {
                    start,
                    marks: OnceLock::new(),
                });
            }
        }
        LineIndex { text, starts, long }
    }

    // Only index a long line once it is queried. Short lines need no extra storage.
    fn checkpoint(
        &self,
        start: usize,
        end: usize,
        before: impl Fn(&(usize, u32)) -> bool,
    ) -> (usize, u32) {
        if end - start <= STEP {
            return (start, 0);
        }
        let line = self
            .long
            .binary_search_by_key(&start, |line| line.start)
            .unwrap();
        let marks = self.long[line].marks.get_or_init(|| {
            let mut marks = vec![(start, 0)];
            let mut next = STEP;
            let mut units = 0;
            for (i, c) in self.text[start..end].char_indices() {
                if i >= next {
                    marks.push((start + i, units));
                    next = i + STEP;
                }
                units += c.len_utf16() as u32;
            }
            marks
        });
        marks[marks.partition_point(before) - 1]
    }

    /// The line a byte offset is on (clamped into the text).
    pub fn line_of(&self, offset: usize) -> usize {
        let offset = offset.min(self.text.len());
        match self.starts.binary_search(&offset) {
            Ok(l) => l,
            Err(l) => l - 1,
        }
    }

    /// (line, UTF-16 column) of a byte offset (clamped into the text; an offset inside a
    /// multi-byte character or a CRLF counts as its start).
    pub fn position(&self, offset: usize) -> (u32, u32) {
        let mut offset = offset.min(self.text.len());
        while !self.text.is_char_boundary(offset) {
            offset -= 1;
        }
        let line = self.line_of(offset);
        let (start, end) = self.line_span(line);
        let offset = offset.min(end);
        let (from, units) = self.checkpoint(start, end, |&(byte, _)| byte <= offset);
        let col: usize = self.text[from..offset].chars().map(char::len_utf16).sum();
        (line as u32, units + col as u32)
    }

    pub fn position_json(&self, offset: usize) -> Value {
        let (line, character) = self.position(offset);
        json!({"line": line, "character": character})
    }

    pub fn range_json(&self, start: usize, end: usize) -> Value {
        // A diagnostic on the CR alone would otherwise shrink to an empty range.
        let end = if start < end && self.text.as_bytes().get(end - 1..=end) == Some(b"\r\n") {
            end + 1
        } else {
            end
        };
        json!({"start": self.position_json(start), "end": self.position_json(end)})
    }

    /// The byte offset of a protocol position (clamped to the line's end).
    pub fn offset(&self, line: u32, character: u32) -> usize {
        let line = line as usize;
        if line >= self.starts.len() {
            return self.text.len();
        }
        let (start, end) = self.line_span(line);
        let (from, mut units) = self.checkpoint(start, end, |&(_, col)| col <= character);
        for (i, c) in self.text[from..end].char_indices() {
            if units >= character {
                return from + i;
            }
            units += c.len_utf16() as u32;
        }
        end
    }

    /// The byte range of line `line`, without its newline.
    pub fn line_span(&self, line: usize) -> (usize, usize) {
        let start = self.starts[line];
        let mut end = self.starts.get(line + 1).map_or(self.text.len(), |&e| e);
        let b = self.text.as_bytes();
        if end > start && b[end - 1] == b'\n' {
            end -= 1;
        }
        if end > start && b[end - 1] == b'\r' {
            end -= 1;
        }
        (start, end)
    }
}
