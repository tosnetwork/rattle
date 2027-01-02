// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Check Windows path identity without creating host files.
#define memset runtime_memset
#define memcpy runtime_memcpy
#include "emu.c"
void window_procedure_entry(void) {}
static struct state st;
static void *iat[256];
static i32 API strict(u32 cp, u32 flags, const char *s, i32 count, wchar *out,
                      i32 room) {
  return 0; /* Old MB_ERR_INVALID_CHARS conversion rejects isolated halves. */
}
static u32 API cwd(u32 room, wchar *out) {
  if (room < 4)
    return 4;
  out[0] = 'C';
  out[1] = ':';
  out[2] = 92;
  out[3] = 0;
  return 3;
}
int main(void) {
  iat[SLOT_GetCurrentDirectoryW] = cwd;
  iat[SLOT_MultiByteToWideChar] = strict;
  char bytes[32];
  const char *name = "h\xed\xa0\x80z\xed\xb0\x80\xf0\x9d\x84\x9e";
  if (win_path(iat, &st, name, 0, st.path_a) != 6)
    return 1;
  const wchar expected[] = {'h', 0xd800, 'z', 0xdc00, 0xd834, 0xdd1e, 0};
  for (u32 i = 0; i < 7; i++)
    if (st.path_a[i] != expected[i])
      return 2;
  if (linux_path(iat, expected, bytes, sizeof bytes) != 12 ||
      !same_text(bytes, name))
    return 3;
  if (linux_path(iat, expected, bytes, 12) != -ERANGE ||
      linux_path(iat, expected, bytes, 13) != 12)
    return 4;
  if (name_units(name, 12, st.path_a, 6) != 6 ||
      name_units(name, 12, st.path_a, 5) != -ENAMETOOLONG ||
      name_units("x", 1, st.path_a, 1) != 1 ||
      filename_bytes(expected, 6, bytes, 12) != 12 ||
      filename_bytes(expected, 6, bytes, 11) != -ERANGE)
    return 7;
  const char *bad[] = {"\xed\xa0\xb4\xed\xb4\x9e",
                       "\xc0\xaf",
                       "\xff",
                       "\xed\xa0",
                       "\xf4\x90\x80\x80",
                       "\xe0\x80\xaf",
                       "\x80",
                       "\xf0\x80\x80\xaf",
                       "\xed\x20\x80"};
  for (u32 i = 0; i < sizeof bad / sizeof bad[0]; ++i)
    if (win_path(iat, &st, bad[i], 0, st.path_a) != -EINVAL)
      return 5;
  wchar unit[2] = {0, 0};
  for (u32 c = 1; c <= 65535; c++) {
    if (c == 92 || c == '/' || c == ':')
      continue;
    unit[0] = (wchar)c;
    i64 len = c == ' ' ? 8 : 1; /* A trailing space needs a verbatim path. */
    if (linux_path(iat, unit, bytes, sizeof bytes) < 1 ||
        win_path(iat, &st, bytes, 0, st.path_a) != len ||
        st.path_a[len - 1] != c)
      return 6;
  }
  return 0;
}
