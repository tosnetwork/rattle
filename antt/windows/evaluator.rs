// Copyright 2026 Anthropic PBC
// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Adapted from anthropics/rattle PR #1659, commit 8d3ca7598.

// Windows accounts for committed memory immediately. Use the existing small-arena
// growth path and a conservative sizing budget, even on a 64-bit machine.
#[path = "memory.rs"]
mod memory;

pub fn address_space() -> usize {
    // The judge derives its per-task heap and combined machine budget
    // from this virtual address space estimate. On 64-bit Windows a
    // 32 GiB estimate lets it retry up to a 2 GiB heap while keeping
    // small initial arenas. The configured value limit still applies.
    1 << if usize::BITS == 64 { 35 } else { 30 }
}

pub fn map(at: usize, bytes: usize) -> Option<*mut u8> {
    // roomy() chooses a 32 GiB slot for each growable array. The first call
    // starts at its base. Later calls extend only the owned, contiguous prefix.
    const SLOT: u64 = 1 << 35;
    let offset = at as u64 % SLOT;
    if offset != 0 {
        if bytes as u64 > SLOT - offset {
            return None;
        }
        let p = std::ptr::with_exposed_provenance_mut(at);
        // SAFETY: only Words::reach and Cells::wider pass interior addresses.
        return unsafe { memory::commit(p, bytes) }.then_some(p);
    }
    let size = if at == 0 {
        bytes
    } else {
        usize::try_from(SLOT).ok()?
    };
    if bytes == 0 || bytes > size {
        return None;
    }
    let p = memory::reserve(at, size)?;
    // SAFETY: this is a fresh reservation with room for the initial prefix.
    if unsafe { memory::commit(p, bytes) } {
        p.expose_provenance();
        Some(p)
    } else {
        // SAFETY: no reference escaped.
        unsafe { memory::free(p) };
        None
    }
}

pub unsafe fn munmap(p: *mut u8, _bytes: usize) {
    // SAFETY: called by the sole owner when dropping the entire array.
    unsafe { memory::free(p) };
}
