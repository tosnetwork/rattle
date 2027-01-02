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
  second = 1;
  cell[0] = 0;
  if (init(iat, cell) != &st || probes != 3 || st.fds[0].kind != K_NULL ||
      st.fds[1].kind != K_NULL || st.fds[2].kind != K_PIPE ||
      !st.fds[2].pipe_id)
    return 9;
  return 0;
}
