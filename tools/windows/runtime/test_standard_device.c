// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
#define memset runtime_memset
#define memcpy runtime_memcpy
#include "emu.c"
void window_procedure_entry(void) {}
static struct state st;
static void *iat[256];
static u32 last, probes, second;
static void *API allocate(void *p, u64 bytes, u32 how, u32 access) {
  zero(&st, sizeof st);
  return &st;
}
static HANDLE API stream(u32 id) {
  u32 index = (u32)-10 - id;
  if (second)
    return index == 0 ? 0 : index == 1 ? INVALID_HANDLE : &st;
  return &st.fds[index];
}
static u32 API kind(HANDLE h) { return second ? 3 : 2; }
static i32 API mode(HANDLE h, u32 *out) {
  ++probes;
  last = h == &st.fds[1] ? 5 : 6;
  return h == &st.fds[2];
}
static u32 API error(void) { return last; }
static i32 API codepage(u32 cp) { return 1; }
static u32 held, closed, wrong, transfers, registrations;
static void API acquire(void *p) {
  if (p == &st.pipe_writer)
    ++registrations;
  ++held;
}
static void API release(void *p) { --held; }
static HANDLE API process(void) { return &st; }
static i32 API copy_handle(HANDLE from, HANDLE h, HANDLE to, HANDLE *out,
                           u32 access, i32 inherit, u32 flags) {
  if (!held || h != &st.fds[0] || flags != 2)
    ++wrong;
  *out = &closed;
  return 1;
}
static i32 API read_file(HANDLE h, void *buf, u32 len, u32 *got, void *over) {
  if (held || h != &closed || (st.transfers != 0) != (st.fds[0].kind == K_PIPE))
    ++wrong;
  ++transfers;
  *got = 0;
  return 1;
}
static i32 API close_handle(HANDLE h) {
  if (h != &closed)
    ++wrong;
  ++closed;
  return 1;
}
int main(void) {
  iat[SLOT_VirtualAlloc] = allocate;
  iat[SLOT_GetStdHandle] = stream;
  iat[SLOT_GetFileType] = kind;
  iat[SLOT_GetConsoleMode] = mode;
  iat[SLOT_GetLastError] = error;
  iat[SLOT_SetConsoleCP] = codepage;
  iat[SLOT_SetConsoleOutputCP] = codepage;
  u64 cell[2] = {0};
  if (init(iat, cell) != &st || probes != 3)
    return 1;
  if (st.fds[0].kind == K_CONSOLE || st.fds[0].kind == K_PIPE ||
      st.fds[0].kind == K_NULL || !st.fds[0].borrowed)
    return 2;
  if (st.fds[1].kind != K_CONSOLE || st.fds[2].kind != K_CONSOLE)
    return 3;
  struct meta m;
  if (meta_of(iat, &st.fds[0], &m) || (m.mode & 0170000) != 0020000)
    return 4;
  if (call_locked(iat, &st, 8, &(struct args){{0}}) != 0)
    return 5;
  if (do_write(iat, &st.fds[0], 0, 0, -1) != -EBADF)
    return 6;
  if (call_locked(iat, &st, 16, &(struct args){{0, 0x5401}}) != -ENOTTY)
    return 7;
  if (call_locked(iat, &st, 72, &(struct args){{0, 4, O_NONBLOCK}}) ||
      !(st.fds[0].flags & O_NONBLOCK))
    return 8;
  iat[SLOT_AcquireSRWLockShared] = iat[SLOT_AcquireSRWLockExclusive] = acquire;
  iat[SLOT_ReleaseSRWLockShared] = iat[SLOT_ReleaseSRWLockExclusive] = release;
  iat[SLOT_GetCurrentProcess] = process;
  iat[SLOT_DuplicateHandle] = copy_handle;
  iat[SLOT_ReadFile] = read_file;
  iat[SLOT_CloseHandle] = close_handle;
  u8 ch = 0;
  struct iovec vector = {&ch, 1};
  struct args args = {{0, (i64)&vector, 1, -1}};
  if (emulate(327, &args, iat, cell) || held || wrong || transfers != 1 ||
      closed != 1 || registrations)
    return 10;
  st.fds[0].kind = K_PIPE;
  if (emulate(327, &args, iat, cell) || held || wrong || transfers != 2 ||
      closed != 2 || registrations != 2 || st.transfers)
    return 11;
  /* Invalid offsets must never take the unlocked cursor path. */
  if (emulate(295, &args, iat, cell) != -EINVAL ||
      emulate(296, &args, iat, cell) != -EINVAL)
    return 12;
  args.a[3] = -2;
  if (emulate(327, &args, iat, cell) != -EINVAL ||
      emulate(328, &args, iat, cell) != -EINVAL || held || wrong ||
      transfers != 2 || closed != 2 || registrations != 2 || st.transfers)
    return 13;
  second = 1;
  cell[0] = 0;
  if (init(iat, cell) != &st || probes != 3 || st.fds[0].kind != K_NULL ||
      st.fds[1].kind != K_NULL || st.fds[2].kind != K_PIPE ||
      !st.fds[2].pipe_id)
    return 9;
  return 0;
}
