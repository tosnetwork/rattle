// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Fault injection for vromanov/rattle-windows ac1b43c499 test/faults.h.
#define memset runtime_memset
#define memcpy runtime_memcpy
#include "emu.c"
void window_procedure_entry(void) {}
static struct state st;
static void *iat[256];
static u32 attrs, tag, last, setting, opened, closed, invalid, failure;
static i32 API convert(u32 cp, u32 flags, const char *s, i32 n, wchar *w,
                       i32 room) {
  w[0] = 'x';
  w[1] = 0;
  return 2;
}
static i32 API denied(const wchar *path) {
  last = 5;
  return 0;
}
static u32 API attributes(const wchar *path) { return attrs; }
static u32 API error(void) { return last; }
static HANDLE API open_name(const wchar *path, u32 access, u32 share,
                            void *security, u32 disposition, u32 how,
                            HANDLE template_handle) {
  ++opened;
  if (path != st.path_a || (access & 0x10000) == 0 || disposition != 3 ||
      share != FILE_SHARE_ALL || !(how & FILE_FLAG_OPEN_REPARSE_POINT))
    ++invalid;
  return &st;
}
static i32 API describe(HANDLE h, i32 kind, void *info, u32 size) {
  if (h != &st || kind != 9 || size != 8)
    ++invalid;
  ((u32 *)info)[0] = attrs;
  ((u32 *)info)[1] = tag;
  return 1;
}
static i32 API set_info(HANDLE h, i32 kind, const void *info, u32 size) {
  if (h != &st || kind != 21 || size != 4 || *(const u32 *)info != 0x13)
    ++invalid;
  ++setting;
  last = failure;
  return !failure;
}
static void *API lookup(HANDLE h, const char *name) { return set_info; }
static i32 API close_name(HANDLE h) {
  ++closed;
  last = 87;
  return 1;
}
static i64 remove_name(i64 nr) {
  return call_locked(iat, &st, nr, &(struct args){{(i64) "x"}});
}
int main(void) {
  st.file_kernel = &st;
  iat[SLOT_MultiByteToWideChar] = convert;
  iat[SLOT_DeleteFileW] = iat[SLOT_RemoveDirectoryW] = denied;
  iat[SLOT_GetFileAttributesW] = attributes;
  iat[SLOT_GetLastError] = error;
  iat[SLOT_CreateFileW] = open_name;
  iat[SLOT_GetFileInformationByHandleEx] = describe;
  iat[SLOT_GetProcAddress] = lookup;
  iat[SLOT_CloseHandle] = close_name;
  attrs = FILE_ATTRIBUTE_READONLY;
  if (remove_name(87) || setting != 1)
    return 1;
  if (remove_name(84) != -ENOTDIR || setting != 1)
    return 2;
  attrs |= FILE_ATTRIBUTE_DIRECTORY;
  if (remove_name(87) != -EISDIR || setting != 1)
    return 3;
  failure = 145;
  if (remove_name(84) != -ENOTEMPTY || setting != 2)
    return 4;
  attrs = 0x80;
  if (remove_name(87) != -EACCES || setting != 2)
    return 5;
  attrs = FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT |
          FILE_ATTRIBUTE_READONLY;
  tag = 0xa000000c;
  failure = 0;
  if (remove_name(87) || setting != 3)
    return 6;
  return invalid || opened != closed;
}
