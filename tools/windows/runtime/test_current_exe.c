// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
#define memset runtime_memset
#define memcpy runtime_memcpy
#include "emu.c"
void window_procedure_entry(void) {}
static struct state st;
static void *iat[256];
static const char *image;
static u32 mode;
static u32 API module(HANDLE h, wchar *out, u32 room) {
  if (h || mode == 1)
    return 0;
  if (mode == 2)
    return room;
  u32 i = 0;
  while (image[i]) {
    out[i] = image[i] == '/' ? 92 : (u8)image[i];
    ++i;
  }
  out[i] = 0;
  return i;
}
static void *API lookup(HANDLE h, const char *name) {
  return same_text(name, "GetModuleFileNameW") ? module : 0;
}
static i32 API narrow(u32 cp, u32 flags, const wchar *w, i32 units, char *out,
                      i32 room, const char *fallback, i32 *used) {
  i32 i = 0;
  do {
    if (i >= room)
      return 0;
    out[i] = (char)w[i];
  } while (w[i++]);
  return i;
}
static i32 API widen(u32 cp, u32 flags, const char *s, i32 units, wchar *out,
                     i32 room) {
  i32 i = 0;
  do {
    if (i >= room)
      return 0;
    out[i] = (u8)s[i];
  } while (s[i++]);
  return i;
}
static char text[LINK_PATH_BYTES + 1];
static i64 read_self(u64 cap) {
  return read_link(iat, &st, -77, "/proc/self/exe", text, cap);
}
static int round_trip(const char *input, const char *expected) {
  image = input;
  i64 n = cstrlen(expected);
  text[n] = '!';
  if (read_self(sizeof text) != n || text[n] != '!')
    return 0;
  text[n] = 0;
  if (text[0] != '/' || !same_text(text, expected))
    return 0;
  const wchar base[] = {'Z', ':', 92, 'b', 0};
  const char *name = input;
  if (input[0] == '/' && input[2] == '?') {
    name += 4;
    if (name[0] == 'U')
      name = "//srv/share/x";
  }
  if (win_path(iat, &st, text, base, st.path_a) != (i64)cstrlen(name))
    return 0;
  for (u32 i = 0; name[i]; i++)
    if (st.path_a[i] != (name[i] == '/' ? 92 : (u8)name[i]))
      return 0;
  return 1;
}
int main(void) {
  st.file_kernel = &st;
  iat[SLOT_MultiByteToWideChar] = widen;
  iat[SLOT_GetProcAddress] = lookup;
  iat[SLOT_WideCharToMultiByte] = narrow;
  if (!round_trip("C:/A B/run.exe", "/c/A B/run.exe"))
    return 1;
  if (!round_trip("//?/D:/bin/x", "/d/bin/x"))
    return 2;
  if (!round_trip("//srv/share/bin/x", "/unc:/srv/share/bin/x"))
    return 3;
  if (!round_trip("//?/UNC/srv/share/x", "/unc:/srv/share/x"))
    return 4;
  text[2] = '!';
  if (read_self(2) != 2 || text[2] != '!' || read_self(0) != -EINVAL)
    return 5;
  mode = 1;
  if (read_self(4) != -ENOENT)
    return 6;
  mode = 2;
  if (read_self(4) != -ENAMETOOLONG)
    return 7;
  mode = 0;
  static char huge[LINK_PATH_BYTES + 1] = "E:/";
  for (int i = 3; i < LINK_PATH_BYTES; i++)
    huge[i] = 'x';
  image = huge;
  if (read_self(4) != -ENAMETOOLONG)
    return 8;
  if (read_link(iat, &st, -77, "/proc/self/executable", text, 3) != -EBADF)
    return 9;
  const char *bad[] = {"/unc:/",       "/unc:/srv",
                       "/unc:/srv/",   "/unc:/./disk",
                       "/unc:/?/disk", "/unc:/srv/share/file:stream"};
  for (int i = 0; i < 6; i++)
    if (win_path(iat, &st, bad[i], 0, st.path_a) != -EINVAL)
      return 10;
  return 0;
}
