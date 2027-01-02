// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Exercise both sync calls through the descriptor table with injected errors.
#define memset runtime_memset
#define memcpy runtime_memcpy
#include "emu.c"

void window_procedure_entry(void) {}
static struct state state;
static char original, temporary;
static u32 first, second, reopen_error, error;
static int missing, calls, opens, closes, invalid;

static i32 API flush(HANDLE h) {
  if (h != &original && h != &temporary)
    ++invalid;
  ++calls;
  error = h == &original ? first : second;
  return !error;
}
static u32 API last_error(void) { return error; }
static HANDLE API reopen(HANDLE h, u32 access, u32 share, u32 flags) {
  if (h != &original || access != GENERIC_WRITE || share != FILE_SHARE_ALL ||
      flags)
    ++invalid;
  ++opens;
  error = reopen_error;
  return error ? INVALID_HANDLE : &temporary;
}
static void *API lookup(HANDLE h, const char *name) {
  if (h != &state || !same_text(name, "ReOpenFile"))
    ++invalid;
  return missing ? 0 : reopen;
}
static i32 API close_handle(HANDLE h) {
  if (h != &temporary)
    ++invalid;
  ++closes;
  error = 6; // A cleanup call may change the thread's last error.
  return 1;
}

int main(void) {
  void *iat[256] = {0};
  iat[SLOT_FlushFileBuffers] = flush;
  iat[SLOT_GetLastError] = last_error;
  iat[SLOT_GetProcAddress] = lookup;
  iat[SLOT_CloseHandle] = close_handle;
  state.file_kernel = &state;
  struct fd *f = &state.fds[4];
  struct args args = {{4}};
  for (int nr = 74; nr <= 75; ++nr) {
    calls = opens = closes = first = second = reopen_error = missing = 0;
    f->kind = K_FREE;
    if (call_locked(iat, &state, nr, &args) != -EBADF)
      return 1;
    f->kind = K_FILE;
    f->handle = &original;
    f->flags = O_RDWR;
    first = 112;
    if (call_locked(iat, &state, nr, &args) != -ENOSPC)
      return 2;
    f->flags = O_WRONLY;
    first = 5;
    if (call_locked(iat, &state, nr, &args) != -EACCES || opens)
      return 3;
    first = 0;
    if (call_locked(iat, &state, nr, &args) || calls != 3)
      return 4;
    f->flags = 0;
    first = 5;
    if (call_locked(iat, &state, nr, &args) || opens != 1 || closes != 1)
      return 5;
    second = 39;
    if (call_locked(iat, &state, nr, &args) != -ENOSPC || opens != 2 ||
        closes != 2 || calls != 7)
      return 6;
    reopen_error = 32;
    if (call_locked(iat, &state, nr, &args) != -EBUSY || closes != 2)
      return 7;
    missing = 1;
    if (call_locked(iat, &state, nr, &args) != -EACCES || opens != 3)
      return 8;
    f->flags = O_PATH;
    if (call_locked(iat, &state, nr, &args) != -EBADF || calls != 9)
      return 9;
    if (invalid || f->handle != &original)
      return 10;
  }
  return 0;
}
