// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
#define memset runtime_memset
#define memcpy runtime_memcpy
#include "emu.c"
void window_procedure_entry(void) {}
static void *iat[256];
static struct state st;
static u32 calls, last, reason;
static i32 API widen(u32 cp, u32 flags, const char *s, i32 n, wchar *out,
                     i32 room) {
  i32 i = 0;
  do {
    if (i >= room)
      return 0;
    out[i] = (u8)s[i];
  } while (s[i++]);
  return i;
}
static u32 API attrs(const wchar *p) {
  ++calls;
  last = reason;
  if (!p[1] && p[0] == 'f')
    return 0x80;
  if (!p[1] && p[0] == 'd')
    return FILE_ATTRIBUTE_DIRECTORY;
  return 0xffffffffu;
}
static u32 API error(void) { return last; }
static i32 API move(const wchar *from, const wchar *to, u32 flags) {
  last = reason;
  return 0;
}
#define RUN(n, ...) call_locked(iat, &st, n, &(struct args){{__VA_ARGS__}})
int main(void) {
  iat[SLOT_MultiByteToWideChar] = widen;
  iat[SLOT_GetFileAttributesW] = attrs;
  iat[SLOT_GetLastError] = error;
  iat[SLOT_MoveFileExW] = move;
  reason = 3;
  if (RUN(21, (i64) "f/x/y", 0) != -ENOTDIR || calls != 3)
    return 1;
  if (st.path_a[1] != 92 || st.path_a[3] != 92 || st.path_a[4] != 'y')
    return 2;
  if (RUN(21, (i64) "d/missing", 0) != -ENOENT ||
      RUN(21, (i64) "none/x", 0) != -ENOENT)
    return 3;
  calls = 0;
  if (RUN(21, (i64) "/unc:/server/share/missing", 0) != -ENOENT || calls != 1)
    return 4;
  calls = 0;
  if (RUN(21, (i64) "/c/missing", 0) != -ENOENT || calls != 1)
    return 5;
  if (RUN(82, (i64) "f", (i64) "f/x") != -ENOTDIR ||
      RUN(82, (i64) "f/x", (i64) "g") != -ENOTDIR)
    return 6;
  reason = 87;
  if (RUN(82, (i64) "f", (i64) "f/x") != -ENOTDIR ||
      RUN(82, (i64) "f", (i64) "d/x") != -EINVAL)
    return 7;
  reason = 5;
  if (RUN(21, (i64) "f/x", 0) != -EACCES)
    return 8;
  calls = 0;
  if (RUN(21, (i64) "/dev/null", 6) ||
      RUN(269, AT_FDCWD, (i64) "/dev/null", 1) != -EACCES ||
      RUN(439, AT_FDCWD, (i64) "/dev/null", 0, 0) || calls)
    return 9;
  if (RUN(21, (i64) "/dev/null-other", 0) != -EACCES || calls != 1)
    return 10;
  if (RUN(21, (i64) "/dev/null", 0x100000006ULL) ||
      RUN(269, AT_FDCWD, (i64) "/dev/null", 0x100000004ULL) ||
      RUN(439, AT_FDCWD, (i64) "/dev/null", 0x100000008ULL, 0) != -EINVAL)
    return 11;
  return 0;
}
