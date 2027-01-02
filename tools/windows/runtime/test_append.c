// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
#define memset runtime_memset
#define memcpy runtime_memcpy
#include "emu.c"

void window_procedure_entry(void) {}
static struct state state;
static void *iat[256];
static i64 position;
static int seeks, writes, invalid, appending, fail;
static HANDLE API process(void) { return &state; }
static i32 API duplicate(HANDLE src, HANDLE h, HANDLE dst, HANDLE *out,
                         u32 access, i32 inherit, u32 options) {
  *out = h;
  return 1;
}
static i32 API close_handle(HANDLE h) { return 1; }
static u32 API last_error(void) { return 112; }
static i32 API seek(HANDLE h, i64 at, i64 *saved, u32 from) {
  ++seeks;
  if (from == 1 && saved)
    *saved = position;
  else if (!from)
    position = at;
  else
    ++invalid;
  return 1;
}
static i32 API write_file(HANDLE h, const void *buf, u32 n, u32 *done,
                          void *over) {
  ++writes;
  u64 words[4];
  if (over) {
    memcpy(words, over, sizeof words);
    if (!appending || words[0] || words[1] || words[2] != ~(u64)0 || words[3])
      ++invalid;
    if (!fail)
      position = 30;
  } else if (appending)
    ++invalid;
  if (fail)
    return 0;
  position += n;
  *done = n;
  return 1;
}
#define CALL_FD(nr, ...)                                                       \
  call_locked(iat, &state, nr, &(struct args){{__VA_ARGS__}})
int main(void) {
  iat[SLOT_GetCurrentProcess] = process;
  iat[SLOT_DuplicateHandle] = duplicate;
  iat[SLOT_CloseHandle] = close_handle;
  iat[SLOT_SetFilePointerEx] = seek;
  iat[SLOT_WriteFile] = write_file;
  iat[SLOT_GetLastError] = last_error;
  for (int i = 0; i < 3; ++i)
    state.fds[i].kind = K_NULL;
  if (new_fd(&state, &state, K_FILE, O_RDWR | O_APPEND) != 3)
    return 1;
  appending = 1;
  if (CALL_FD(1, 3, (i64) "a", 1) != 1 || invalid || seeks || position != 31)
    return 2;
  position = 4;
  if (CALL_FD(18, 3, (i64) "b", 1, 0) != 1 || invalid || position != 4)
    return 3;
  fail = 1;
  if (CALL_FD(18, 3, (i64) "b", 1, 0) != -ENOSPC || position != 4)
    return 4;
  fail = 0;
  if (CALL_FD(32, 3) != 4 || CALL_FD(33, 4, 9) != 9 ||
      CALL_FD(292, 3, 7, 0) != 7)
    return 5;
  if (CALL_FD(3, 3) || new_fd(&state, &state, K_FILE, O_WRONLY | O_APPEND) != 3)
    return 6;
  if (CALL_FD(72, 9, 4, 0) || CALL_FD(72, 4, 3) != O_RDWR ||
      CALL_FD(72, 7, 3) != O_RDWR || CALL_FD(72, 3, 3) != (O_WRONLY | O_APPEND))
    return 7;
  appending = 0;
  if (CALL_FD(1, 4, (i64) "c", 1) != 1 || position != 5 || invalid)
    return 8;
  if (CALL_FD(33, 3, 9) != 9 || CALL_FD(72, 4, 4, O_APPEND) ||
      CALL_FD(72, 7, 3) != (O_RDWR | O_APPEND) || CALL_FD(72, 9, 4, 0) ||
      CALL_FD(72, 3, 3) != O_WRONLY || CALL_FD(72, 4, 3) != (O_RDWR | O_APPEND))
    return 9;
  if (CALL_FD(3, 7) || CALL_FD(3, 9) || CALL_FD(72, 4, 4, 0) ||
      CALL_FD(72, 4, 3) != O_RDWR)
    return 10;
  if (CALL_FD(33, 4, 0) || CALL_FD(72, 0, 4, O_APPEND) ||
      CALL_FD(72, 4, 3) != (O_RDWR | O_APPEND) || CALL_FD(3, 0))
    return 12;
  state.fds[5].kind = K_FILE;
  state.fds[5].flags = O_PATH;
  if (CALL_FD(72, 5, 4, O_APPEND) != -EBADF)
    return 13;
  struct iovec pieces[] = {{(u8 *)"d", 1}, {(u8 *)"e", 1}};
  if (CALL_FD(72, 4, 4, O_APPEND))
    return 14;
  appending = 1;
  for (int nr = 296; nr <= 328; nr += 32) {
    position = 17;
    if (CALL_FD(nr, 4, (i64)pieces, 2, 0x7fffffffffffffffLL) != 2 ||
        position != 17)
      return 15;
  }
  if (writes != 8 || invalid)
    return 11;
  return 0;
}
