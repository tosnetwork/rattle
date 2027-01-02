// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Adapt the timed pipe cases in vromanov/rattle-windows ac1b43c499.
#define memset runtime_memset
#define memcpy runtime_memcpy
#include "emu.c"
void window_procedure_entry(void) {}
static struct state st;
static void *iat[256];
static int locked, errors, copies, closed, fail, arrival, missing;
static u64 now;
static char reader, writer, snapshot, replacement;
static void API acquire(void *p) {
  if (locked++)
    ++errors;
}
static void API release(void *p) {
  if (--locked)
    ++errors;
}
static i32 API tick(u64 *t) {
  *t = now;
  return 1;
}
static i32 API frequency(u64 *t) {
  *t = 1000;
  return 1;
}
static void API pause_ms(u32 ms) {
  if (locked || !ms || ms > 16)
    ++errors;
  now += ms;
  if (arrival)
    st.fds[0].handle = &replacement;
}
static HANDLE API self(void) { return &st; }
static i32 API duplicate(HANDLE from, HANDLE h, HANDLE to, HANDLE *out,
                         u32 access, i32 inherit, u32 flags) {
  if (!locked || (h != &reader && h != &writer) || inherit || flags != 2)
    ++errors;
  if (fail && copies == 1)
    return 0;
  *out = &snapshot;
  ++copies;
  return 1;
}
static i32 API drop(HANDLE h) {
  if (locked || h != &snapshot)
    ++errors;
  ++closed;
  return 1;
}
static u32 API last_error(void) { return 5; }
static i32 API query(HANDLE h, void *io, void *out, u32 size, u32 cls) {
  if (locked || h != &snapshot || size != 40 || cls != 24)
    ++errors;
  u32 *info = out;
  info[5] = arrival && now >= 3;
  info[7] = 8192;
  info[8] = missing ? 4 : 3;
  return 0;
}
struct entry {
  i32 fd;
  u16 want, got;
};
int main(void) {
  st.file_kernel = &st;
  st.pipe_query = query;
  iat[SLOT_QueryPerformanceCounter] = tick;
  iat[SLOT_QueryPerformanceFrequency] = frequency;
  iat[SLOT_GetLastError] = last_error;
  iat[SLOT_AcquireSRWLockShared] = iat[SLOT_AcquireSRWLockExclusive] = acquire;
  iat[SLOT_ReleaseSRWLockShared] = iat[SLOT_ReleaseSRWLockExclusive] = release;
  iat[SLOT_GetCurrentProcess] = self;
  iat[SLOT_DuplicateHandle] = duplicate;
  iat[SLOT_CloseHandle] = drop;
  iat[SLOT_Sleep] = pause_ms;
  new_fd(&st, &reader, K_PIPE, 0);
  new_fd(&st, &writer, K_PIPE, O_WRONLY);
  struct entry e[3] = {{0, 1, 4}, {1, 4, 0}, {-1, 1, 1}};
  if (do_poll(iat, &st, (u8 *)e, 1, 60) || now != 60 || e[0].got)
    return 1;
  if (do_poll(iat, &st, (u8 *)e, 3, 60) != 1 || now != 60 || e[0].got ||
      e[1].got != 4 || e[2].got)
    return 2;
  now = 0;
  arrival = 1;
  if (do_poll(iat, &st, (u8 *)e, 1, -1) != 1 || now != 3 || e[0].got != 1)
    return 3;
  st.fds[0].handle = &reader;
  missing = 1;
  if (do_poll(iat, &st, (u8 *)e, 2, 0) != 2 || e[0].got != 17 || e[1].got != 8)
    return 4;
  arrival = 0;
  e[0].want = 0;
  if (do_poll(iat, &st, (u8 *)e, 1, 0) != 1 || e[0].got != 16)
    return 5;
  if (locked || errors || copies != closed)
    return 6;
  copies = closed = 0;
  fail = 1;
  if (do_poll(iat, &st, (u8 *)e, 2, 1) != -EACCES || closed != 1 || locked ||
      errors)
    return 7;
  return 0;
}
