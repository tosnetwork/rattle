// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Adapt the 5,000-message case from vromanov/rattle-windows ac1b43c499.
#define memset runtime_memset
#define memcpy runtime_memcpy
#include "emu.c"

void window_procedure_entry(void) {}
static struct state state;
static void *iat[256];
static struct event buffers[2][8192];
static unsigned locked, errors, allocated, freed, fail;
static void API acquire(void *p) {
  if (p != &state.events_lock || locked++)
    ++errors;
}
static void API release(void *p) {
  if (p != &state.events_lock || locked-- != 1)
    ++errors;
}
static void *API allocate(void *p, u64 bytes, u32 flags, u32 protect) {
  if (!locked || p || flags != 0x3000 || protect != 4 ||
      bytes > sizeof buffers[0]) {
    ++errors;
    return 0;
  }
  if (fail)
    return 0;
  return buffers[allocated++ % 2];
}
static i32 API discard(void *p, u64 bytes, u32 flags) {
  if (!locked || p != buffers[freed++ % 2] || bytes || flags != 0x8000)
    ++errors;
  return 1;
}

#define MESSAGE 0x8000
static i64 API answer(HANDLE window, u32 msg, u64 w, i64 l) {
  if (locked)
    ++errors;
  return 7;
}

static i64 next(u8 *out) {
  struct args args = {{(i64)out}};
  return win32(iat, &state, 0x7004, &args);
}

static int take(HANDLE h, u64 n) {
  u8 out[32];
  return next(out) == 1 && rd64(out) == (u64)h && rd64(out + 8) == MESSAGE &&
         rd64(out + 16) == n && rd64(out + 24) == ~n;
}

static void send_range(unsigned from, unsigned to) {
  for (u64 n = from; n < to; ++n)
    if (window_procedure(&state, MESSAGE, n, (i64)~n, &state) != 7)
      ++errors;
}

#ifdef NATIVE_EVENT_WINDOW
extern int message_window(void);
void use_native(void *alloc, void *drop, void *lock, void *unlock) {
  state.events = 0;
  state.events_head = state.events_room = 0;
  iat[SLOT_VirtualAlloc] = alloc;
  iat[SLOT_VirtualFree] = drop;
  iat[SLOT_AcquireSRWLockExclusive] = lock;
  iat[SLOT_ReleaseSRWLockExclusive] = unlock;
}
i64 forward_message(HANDLE window, u64 n) {
  return window_procedure(window, MESSAGE, n, (i64)~n, &state);
}
int read_message(HANDLE window, u64 n) { return take(window, n); }
#endif

int main(void) {
  iat[SLOT_AcquireSRWLockExclusive] = acquire;
  iat[SLOT_ReleaseSRWLockExclusive] = release;
  iat[SLOT_VirtualAlloc] = allocate;
  iat[SLOT_VirtualFree] = discard;
  state.iat = iat;
  state.procedure_default = answer;
  u8 out[32];
  if (next(out))
    return 1;
  send_range(0, 900);
  for (u64 n = 0; n < 800; ++n)
    if (!take(&state, n))
      return 2;
  // Wrap the initial queue. A failed expansion must leave it readable.
  send_range(900, 1824);
  fail = 1;
  send_range(1824, 1825);
  fail = 0;
  if (state.events_count != 1024 || !take(&state, 800))
    return 3;
  send_range(1824, 5801);
  for (u64 n = 801; n < 5801; ++n)
    if (!take(&state, n))
      return 4;
  if (next(out) || allocated != 3 || freed != 2 || errors || locked)
    return 5;
  // At the cap, no allocation or write may take place.
  state.events_room = state.events_count = EVENTS_MOST;
  send_range(5801, 5802);
  if (errors || locked || state.events_count != EVENTS_MOST)
    return 8;
  state.events_count = 0;
  state.events_room = 8192;
#ifdef NATIVE_EVENT_WINDOW
  if (!message_window())
    return 6;
  if (state.events_room != 8192 ||
      !CALL(fn_VirtualFree, VirtualFree)(state.events, 0, 0x8000))
    return 7;
#endif
  return errors || locked || next(out);
}
