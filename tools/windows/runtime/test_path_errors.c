// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
#define memset runtime_memset
#define memcpy runtime_memcpy
#include "emu.c"
void window_procedure_entry(void) {}
static void *iat[256];
static struct state st;
static u32 calls, last, reason;
static u32 probes;
static void *API lookup(HANDLE module, const char *name) {
  if (module == &st && same_text(name, "GetFullPathNameW"))
    ++probes;
  return 0; /* Exercise normal lookup when the optional API is absent. */
}
static u32 API attrs(const wchar *p) {
  ++calls;
  last = reason;
  if (!p[1] && p[0] == 'l')
    return FILE_ATTRIBUTE_REPARSE_POINT;
  if (!p[1] && p[0] == 'f')
    return 0x80;
  if (!p[1] && p[0] == 'd')
    return FILE_ATTRIBUTE_DIRECTORY;
  return 0xffffffffu;
}
static int target, opens, closes, wrong;
static HANDLE API follow(const wchar *p, u32 access, u32 share, void *sa,
                         u32 how, u32 flags, HANDLE template_handle) {
  ++opens;
  if (p[0] != 'l' || p[1] || access != FILE_READ_ATTRIBUTES ||
      share != FILE_SHARE_ALL || how != 3 ||
      flags != FILE_FLAG_BACKUP_SEMANTICS)
    ++wrong;
  return target ? &target : INVALID_HANDLE;
}
static i32 API info(HANDLE h, i32 cls, void *out, u32 size) {
  if (h != &target || cls != 9 || size != 8)
    ++wrong;
  ((u32 *)out)[0] = target == 2 ? FILE_ATTRIBUTE_DIRECTORY : 0x80;
  return target != 3;
}
static i32 API close_target(HANDLE h) {
  if (h != &target)
    ++wrong;
  ++closes;
  return 1;
}
static u32 API error(void) { return last; }
static i32 API move(const wchar *from, const wchar *to, u32 flags) {
  last = reason;
  return 0;
}
#define RUN(n, ...) call_locked(iat, &st, n, &(struct args){{__VA_ARGS__}})
int main(void) {
  st.file_kernel = &st;
  iat[SLOT_GetProcAddress] = lookup;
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
  if (RUN(21, (i64) "/dev/null-other", 0) != -EACCES || calls != 1 ||
      probes != 1)
    return 10;
  if (RUN(21, (i64) "/dev/null", 0x100000006ULL) ||
      RUN(269, AT_FDCWD, (i64) "/dev/null", 0x100000004ULL) ||
      RUN(439, AT_FDCWD, (i64) "/dev/null", 0x100000008ULL, 0) != -EINVAL)
    return 11;
  reason = 3;
  iat[SLOT_CreateFileW] = follow;
  iat[SLOT_GetFileInformationByHandleEx] = info;
  iat[SLOT_CloseHandle] = close_target;
  for (target = 0; target < 4; target++) {
    if (RUN(21, (i64) "l/x", 0) != (target == 1 ? -ENOTDIR : -ENOENT) ||
        opens != target + 1 || closes != target || wrong || st.path_a[1] != 92)
      return 12 + target;
  }
  return 0;
}
