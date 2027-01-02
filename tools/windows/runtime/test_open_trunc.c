// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Exercise open-time truncation without touching host files.
#define memset runtime_memset
#define memcpy runtime_memcpy
#include "emu.c"
void window_procedure_entry(void) {}
static struct state st;
static void *iat[256];
static u32 attr, last, status, disposition, cuts, closes, fail, errors, tag;
static i32 API convert(u32 cp, u32 flags, const char *s, i32 n, wchar *w,
                       i32 room) {
  w[0] = 'a';
  w[1] = 0;
  return 2;
}
static u32 API attrs(const wchar *path) { return attr; }
static u32 API error(void) { return last; }
static HANDLE API open_file(const wchar *p, u32 access, u32 share,
                            void *security, u32 mode, u32 how, HANDLE t) {
  disposition = mode;
  last = status;
  return &st;
}
static u32 API kind(HANDLE h) {
  last = 0;
  return 1;
}
static i32 API query(HANDLE h, i32 what, void *out, u32 n) {
  if (!tag) {
    last = 5;
    return 0;
  }
  ((u32 *)out)[0] = FILE_ATTRIBUTE_REPARSE_POINT;
  ((u32 *)out)[1] = tag;
  return 1;
}
static HANDLE API reopen_file(HANDLE h, u32 access, u32 share, u32 flags) {
  if (h != &st || access != GENERIC_WRITE || share != FILE_SHARE_ALL)
    ++errors;
  if (fail == 1) {
    last = 5;
    return INVALID_HANDLE;
  }
  return &attr;
}
static void *API lookup(HANDLE h, const char *name) { return reopen_file; }
static i32 API cut(HANDLE h) {
  if (h != ((st.fds[0].flags & O_ACCMODE) ? (void *)&st : (void *)&attr))
    ++errors;
  ++cuts;
  last = 5;
  return fail != 2;
}
static i32 API close_file(HANDLE h) {
  ++closes;
  last = 87;
  return 1;
}
static i64 attempt(u32 flags) {
  st.fds[0].kind = K_FREE;
  closes = cuts = 0;
  return do_open(iat, &st, AT_FDCWD, "a", flags | O_TRUNC);
}
int main(void) {
  st.file_kernel = &st;
  iat[SLOT_MultiByteToWideChar] = convert;
  iat[SLOT_GetFileAttributesW] = attrs;
  iat[SLOT_CreateFileW] = open_file;
  iat[SLOT_GetLastError] = error;
  iat[SLOT_GetFileType] = kind;
  iat[SLOT_GetFileInformationByHandleEx] = query;
  iat[SLOT_GetProcAddress] = lookup;
  iat[SLOT_SetEndOfFile] = cut;
  iat[SLOT_CloseHandle] = close_file;
  attr = 6;
  status = 183;
  if (attempt(O_CREAT | O_WRONLY) || disposition != 4 || cuts != 1 || closes)
    return 1;
  if (attempt(0) || disposition != 3 || cuts != 1 || closes != 1 ||
      st.fds[0].handle != &st)
    return 2;
  fail = 1;
  if (attempt(0) != -EACCES || cuts || closes != 1 || st.fds[0].kind != K_FREE)
    return 3;
  fail = 2;
  if (attempt(0) != -EACCES || cuts != 1 || closes != 2 ||
      st.fds[0].kind != K_FREE)
    return 4;
  status = 0;
  if (attempt(O_CREAT) || cuts || closes || disposition != 4)
    return 5;
  if (attempt(O_CREAT | O_EXCL) || cuts || disposition != 1)
    return 6;
  if (attempt(O_CREAT | O_PATH) || cuts || disposition != 3)
    return 7;
  attr = FILE_ATTRIBUTE_DIRECTORY;
  if (attempt(0) != -EISDIR || cuts)
    return 8;
  attr = FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT;
  tag = 0xa000000c;
  if (attempt(O_NOFOLLOW) != -ELOOP || cuts || closes != 1)
    return 13;
  attr = 0;
  tag = 0xa000000c;
  if (attempt(O_NOFOLLOW | O_WRONLY) != -ELOOP || cuts || closes != 1)
    return 9;
  tag = 0;
  if (attempt(O_NOFOLLOW | O_WRONLY) != -EACCES || cuts || closes != 1)
    return 10;
  for (i64 i = 0; i < MAX_FDS; i++)
    st.fds[i].kind = K_FILE;
  cuts = closes = 0;
  if (do_open(iat, &st, AT_FDCWD, "a", O_TRUNC | O_WRONLY) != -EMFILE || cuts ||
      closes != 1)
    return 12;
  return errors ? 11 : 0;
}
