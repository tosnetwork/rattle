// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Adapt vromanov/rattle-windows ac1b43c499 test/faults.h names_cases.
#define memset runtime_memset
#define memcpy runtime_memcpy
#include "emu.c"
void window_procedure_entry(void) {}
static struct state st;
static void *iat[256];
static const char *here = "C:/a/b";
static int changed, fail;
static u32 API cwd(u32 room, wchar *out) {
  if (fail)
    return room;
  if (cstrlen(here) >= room)
    return (u32)cstrlen(here) + 1;
  u32 n = 0;
  while (here[n] && n + 1 < room) {
    out[n] = here[n] == '/' ? 92 : (u8)here[n];
    ++n;
  }
  out[n] = 0;
  return n;
}
static u32 API drive(const wchar *s, u32 room, wchar *out, wchar **last) {
  if (s[0] != 'D' || s[1] != ':' || s[2] || last)
    return 0;
  const char *save = here;
  here = "D:/other";
  u32 n = cwd(room, out);
  here = save;
  return n;
}
static const char *probe, *original;
static int classified;
static int equals(const wchar *w, const char *s) {
  while (*s) {
    if (*w++ != (*s == '/' ? 92 : (u8)*s))
      return 0;
    ++s;
  }
  return !*w;
}
static u32 API attributes(const wchar *w) {
  return equals(w, probe) ? FILE_ATTRIBUTE_DIRECTORY : 0xffffffffu;
}
static u8 API create_link(const wchar *link, const wchar *text, u32 flags) {
  classified = (flags & 1) && equals(text, original);
  return 1;
}
static void *API lookup(HANDLE h, const char *name) {
  if (same_text(name, "CreateSymbolicLinkW"))
    return create_link;
  return same_text(name, "GetFullPathNameW") ? drive : 0;
}
static i32 API change(const wchar *path) {
  ++changed;
  return 1;
}
static int matches(const char *s, const char *expected) {
  i64 n = win_path(iat, &st, s, 0, st.path_a);
  if (n != (i64)cstrlen(expected))
    return 0;
  for (i64 i = 0; i <= n; i++)
    if (st.path_a[i] != (expected[i] == '/' ? 92 : (u8)expected[i]))
      return 0;
  return 1;
}
int main(void) {
  st.file_kernel = &st;
  iat[SLOT_GetProcAddress] = lookup;
  iat[SLOT_GetCurrentDirectoryW] = cwd;
  iat[SLOT_SetCurrentDirectoryW] = change;
  if (!matches("one.", "//?/C:/a/b/one.") ||
      !matches("one ", "//?/C:/a/b/one ") || !matches("...", "//?/C:/a/b/..."))
    return 1;
  if (!matches("x././y//../z", "//?/C:/a/b/x./z") ||
      !matches("../../../../x ", "//?/C:/x ") ||
      !matches("/c/../x.", "//?/C:/x.") ||
      !matches("D:x.", "//?/D:/other/x.") ||
      !matches("/root/x.", "//?/C:/root/x."))
    return 2;
  if (!matches("/unc:/srv/share/../x.", "//?/UNC/srv/share/x."))
    return 3;
  here = "//srv/share/base";
  if (!matches("../../x.", "//?/UNC/srv/share/x.") ||
      !matches("/folder/one ", "//?/UNC/srv/share/folder/one "))
    return 4;
  if (call_locked(iat, &st, 80, &(struct args){{(i64) "dot./sub"}}) !=
          -EINVAL ||
      changed)
    return 5;
  if (call_locked(iat, &st, 80, &(struct args){{(i64) ".."}}) || changed != 1)
    return 6;
  fail = 1;
  if (win_path(iat, &st, "one.", 0, st.path_a) != -ENAMETOOLONG)
    return 7;
  char long_name[257];
  for (int i = 0; i < 256; i++)
    long_name[i] = 'q';
  long_name[256] = 0;
  fail = 0;
  if (win_path(iat, &st, long_name, 0, st.path_a) != -ENAMETOOLONG)
    return 8;
  /* The relative input alone fits, but its current directory does not. */
  long_name[240] = 0;
  if (win_path(iat, &st, long_name, 0, st.path_a) !=
      6 + (i64)cstrlen(here) + 1 + 240)
    return 9;
  iat[SLOT_GetFileAttributesW] = attributes;
  here = "C:/a/b";
  probe = "//?/C:/a/b/data";
  original = "../data";
  if (make_link(iat, &st, 1, AT_FDCWD, original, AT_FDCWD, "dot./link") ||
      !classified)
    return 10;
  probe = "//?/C:/a/b/data.";
  original = "data.";
  if (make_link(iat, &st, 1, AT_FDCWD, original, AT_FDCWD, "link") ||
      !classified)
    return 11;
  probe = "//?/UNC/srv/share/data";
  original = "../../data/";
  if (make_link(iat, &st, 1, AT_FDCWD, original, AT_FDCWD,
                "/unc:/srv/share/dot./link") ||
      !classified)
    return 12;
  return 0;
}
