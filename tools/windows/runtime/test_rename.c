// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Reproduce blocked replacements without changing any host files.
#define memset runtime_memset
#define memcpy runtime_memcpy
#include "emu.c"
void window_procedure_entry(void) {}
static struct state st;
static void *iat[256];
static u32 src, dst, last, fail, opened, closed, attempts, changes, errors;
static i32 API convert(u32 cp, u32 flags, const char *s, i32 n, wchar *w,
                       i32 room) {
  w[0] = s[0];
  w[1] = 0;
  return 2;
}
static u32 API attributes(const wchar *path) {
  return path[0] == 'a' ? src : dst;
}
static u32 API error(void) { return last; }
static i32 API move(const wchar *from, const wchar *to, u32 flags) {
  ++attempts;
  last = (flags & 1) ? 5 : 183;
  return 0;
}
static HANDLE API open_source(const wchar *path, u32 access, u32 share,
                              void *security, u32 disposition, u32 how,
                              HANDLE template_handle) {
  ++opened;
  if (access == FILE_READ_ATTRIBUTES && (how & FILE_FLAG_OPEN_REPARSE_POINT))
    return path[0] == 'a' ? &src : &dst;
  if (path[0] != 'a' || !(access & 0x10000) || disposition != 3 ||
      share != FILE_SHARE_ALL || !(how & FILE_FLAG_OPEN_REPARSE_POINT))
    ++errors;
  return &st;
}
static i32 API classify(HANDLE h, i32 kind, void *out, u32 bytes) {
  if ((h != &src && h != &dst) || kind != 9 || bytes != 8)
    ++errors;
  ((u32 *)out)[0] = h == &src ? src : dst;
  ((u32 *)out)[1] = 0xa000000c;
  return 1;
}
static i32 API set_info(HANDLE h, i32 kind, const void *info, u32 size) {
  const u8 *p = info;
  if (h != &st || kind != 22 || size < 24 ||
      rd32(p) != (3u | ((dst & 1) ? 0x40 : 0)) || rd64(p + 8) ||
      rd32(p + 16) != 2 || p[20] != 'b' || p[21] || p[22] || p[23])
    ++errors;
  ++changes;
  last = fail;
  return !fail;
}
static void *API lookup(HANDLE h, const char *name) { return set_info; }
static i32 API close_source(HANDLE h) {
  ++closed;
  last = 87;
  return 1;
}
static i64 rename_case(i64 flags) {
  return call_locked(
      iat, &st, 316,
      &(struct args){{AT_FDCWD, (i64) "a", AT_FDCWD, (i64) "b", flags}});
}
int main(void) {
  st.file_kernel = &st;
  iat[SLOT_MultiByteToWideChar] = convert;
  iat[SLOT_MoveFileExW] = move;
  iat[SLOT_GetFileAttributesW] = attributes;
  iat[SLOT_GetLastError] = error;
  iat[SLOT_CreateFileW] = open_source;
  iat[SLOT_GetProcAddress] = lookup;
  iat[SLOT_GetFileInformationByHandleEx] = classify;
  iat[SLOT_CloseHandle] = close_source;
  src = 0x80;
  dst = FILE_ATTRIBUTE_READONLY;
  if (rename_case(2) != -EINVAL || attempts)
    return 7;
  if (rename_case(0) || changes != 1)
    return 1;
  if (rename_case(1) != -EEXIST || changes != 1)
    return 2;
  src = FILE_ATTRIBUTE_DIRECTORY;
  u32 before = attempts;
  if (rename_case(0) != -ENOTDIR || attempts != before)
    return 3;
  dst = FILE_ATTRIBUTE_DIRECTORY;
  src = 0x80;
  if (rename_case(0) != -EISDIR || attempts != before)
    return 4;
  src = dst;
  fail = 145;
  if (rename_case(0) != -ENOTEMPTY || changes != 2)
    return 5;
  fail = 5;
  if (rename_case(0) != -EACCES || changes != 3)
    return 6;
  before = attempts;
  src |= FILE_ATTRIBUTE_REPARSE_POINT;
  if (rename_case(0) != -EISDIR || attempts != before)
    return 8;
  dst = src;
  src = FILE_ATTRIBUTE_DIRECTORY;
  if (rename_case(0) != -ENOTDIR || attempts != before)
    return 9;
  src = 0x80;
  fail = 0;
  if (rename_case(0) || changes != 4)
    return 10;
  return opened != closed || errors;
}
