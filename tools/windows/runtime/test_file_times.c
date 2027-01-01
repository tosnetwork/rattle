// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Exercise the exact empty-path utimensat form emitted by File::set_times.
#define memset runtime_memset
#define memcpy runtime_memcpy
#include "emu.c"

void window_procedure_entry(void) {}
static struct state state;
static unsigned loads, writes, samples;
static u64 values[5];
static HANDLE API load(const char *name) {
  ++loads;
  return (HANDLE)&state;
}
static i32 API set(HANDLE h, i32 kind, const void *src, u32 bytes) {
  if (h != (HANDLE)&values || kind || bytes != 40)
    return 0;
  ++writes;
  for (int i = 0; i < 5; i++)
    values[i] = ((const u64 *)src)[i];
  return 1;
}
static void *API lookup(HANDLE h, const char *name) {
  return same_text(name, "SetFileInformationByHandle") ? set : 0;
}
static void API now(u64 *n) { *n = UNIX_EPOCH + 17 + samples++; }
int main(void) {
  void *iat[256] = {0};
  iat[SLOT_LoadLibraryA] = load;
  iat[SLOT_GetProcAddress] = lookup;
  iat[SLOT_GetSystemTimePreciseAsFileTime] = now;
  state.fds[4].kind = K_FILE;
  state.fds[4].handle = (HANDLE)&values;
  i64 times[4] = {-6, 999999750, 2000000000, 999999999};
  struct args a = {{4, (i64) "", (i64)times, AT_EMPTY_PATH}};
  if (call_locked(iat, &state, 280, &a) || writes != 1)
    return 1;
  i64 sec;
  u32 ns;
  split_time(values[1], &sec, &ns);
  if (sec != -6 || ns != 999999700)
    return 2;
  split_time(values[2], &sec, &ns);
  if (sec != 2000000000 || ns != 999999900)
    return 3;
  times[1] = 0x3ffffffe;
  times[3] = 0x3fffffff;
  if (call_locked(iat, &state, 280, &a) || values[1] ||
      values[2] != UNIX_EPOCH + 17 || loads != 1)
    return 4;
  times[1] = 1000000000;
  if (call_locked(iat, &state, 280, &a) != -EINVAL)
    return 5;
  times[1] = 0;
  times[0] = 0x7fffffffffffffffLL;
  if (call_locked(iat, &state, 280, &a) != -ERANGE)
    return 6;
  times[0] = -11644473600LL;
  if (call_locked(iat, &state, 280, &a) != -ERANGE)
    return 7;
  a.a[2] = 0;
  if (call_locked(iat, &state, 280, &a) || values[1] != UNIX_EPOCH + 18 ||
      values[2] != values[1] || values[4])
    return 8;
  a.a[2] = (i64)times;
  times[1] = 0x3ffffffe;
  times[3] = 0x3ffffffe;
  if (call_locked(iat, &state, 280, &a) || writes != 3 || samples != 2)
    return 10;
  a.a[3] = 0x100;
  if (call_locked(iat, &state, 280, &a) != -EINVAL)
    return 11;
  a.a[3] = 0;
  if (call_locked(iat, &state, 280, &a) != -ENOENT)
    return 12;
  a.a[3] = AT_EMPTY_PATH;
  times[1] = 100;
  times[3] = -1;
  if (call_locked(iat, &state, 280, &a) != -EINVAL || writes != 3)
    return 13;
  times[3] = 0x3ffffffe;
  if (call_locked(iat, &state, 280, &a) || values[1] != 1 || values[2])
    return 14;
  a.a[0] = 7;
  if (call_locked(iat, &state, 280, &a) != -EBADF || writes != 4)
    return 9;
  _Alignas(8) u8 input[33];
  wr64(input + 1, (u64)-1);
  wr64(input + 9, 999999900);
  wr64(input + 17, 1);
  wr64(input + 25, 200);
  a.a[0] = 4;
  a.a[2] = (i64)(input + 1);
  if (call_locked(iat, &state, 280, &a) || writes != 5 ||
      values[1] != UNIX_EPOCH - 1 || values[2] != UNIX_EPOCH + 10000002)
    return 15;
  return 0;
}
