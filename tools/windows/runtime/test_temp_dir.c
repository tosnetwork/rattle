// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Test the standard library fallback without relying on the host TMP.
#define memset runtime_memset
#define memcpy runtime_memcpy
#include "emu.c"
void window_procedure_entry(void) {}
static struct state st;
static void *iat[256];
static u32 mode, calls, opened;
static i32 API convert(u32 cp, u32 flags, const char *s, i32 n, wchar *w,
                       i32 room) {
  i32 i = 0;
  do {
    if (i == room)
      return 0;
    w[i] = (u8)s[i];
  } while (s[i++]);
  return i;
}
static u32 API temp(u32 room, wchar *w) {
  ++calls;
  if (mode == 1)
    return 0;
  if (mode == 2)
    return room;
  w[0] = 'D';
  w[1] = ':';
  w[2] = 92;
  w[3] = 0x732b;
  w[4] = 92;
  w[5] = 0;
  return 5;
}
static void *API lookup(HANDLE h, const char *name) {
  return same_text(name, "GetTempPathW") ? temp : 0;
}
static u32 API attrs(const wchar *p) { return 0xffffffffu; }
static HANDLE API open_file(const wchar *p, u32 access, u32 share,
                            void *security, u32 disp, u32 how, HANDLE t) {
  ++opened;
  return INVALID_HANDLE;
}
static u32 API error(void) { return 2; }
static int matches(const char *path, const char *want) {
  if (do_open(iat, &st, AT_FDCWD, path, 0) != -ENOENT)
    return 0;
  for (u32 i = 0;; i++) {
    u32 unit = want[i] == '*' ? 0x732b : want[i] == '/' ? 92 : (u8)want[i];
    if (st.path_a[i] != unit)
      return 0;
    if (!unit)
      return 1;
  }
}
int main(void) {
  st.file_kernel = &st;
  iat[SLOT_GetProcAddress] = lookup;
  iat[SLOT_MultiByteToWideChar] = convert;
  iat[SLOT_GetFileAttributesW] = attrs;
  iat[SLOT_CreateFileW] = open_file;
  iat[SLOT_GetLastError] = error;
  if (!matches("/tmp/file", "D:/*/file") || calls != 1)
    return 1;
  if (!matches("/tmp", "D:/*") || !matches("//tmp/", "D:/*") || calls != 3)
    return 2;
  if (!matches("/tmpnot/file", "/tmpnot/file") ||
      !matches("/c/tmp", "C:/tmp") || !matches("tmp/file", "tmp/file") ||
      calls != 3)
    return 3;
  opened = 0;
  mode = 1;
  if (do_open(iat, &st, AT_FDCWD, "/tmp/file", O_CREAT) != -ENOENT || opened)
    return 4;
  mode = 2;
  if (do_open(iat, &st, AT_FDCWD, "/tmp/file", O_CREAT) != -ENAMETOOLONG ||
      opened)
    return 5;
  return 0;
}
