// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Check name classification before any filesystem operation.
#define memset runtime_memset
#define memcpy runtime_memcpy
#include "emu.c"
void window_procedure_entry(void) {}
static struct state st;
static void *iat[256];
static const char *expected;
static int wrong, calls;
static u32 answer;
static u32 API full_path(const wchar *path, u32 n, wchar *out, wchar **file) {
  ++calls;
  if (n != 32 || file)
    ++wrong;
  u32 i = 0;
  while (expected[i] && path[i] == (u8)expected[i])
    ++i;
  if (expected[i] || path[i])
    ++wrong;
  out[0] = out[1] = out[3] = 92;
  out[2] = '.';
  return answer;
}
static void *API lookup(HANDLE module, const char *name) {
  if (module != &st || !same_text(name, "GetFullPathNameW"))
    ++wrong;
  return full_path;
}
#define PATH(s, base) win_path(iat, &st, s, base, st.path_a)
int main(void) {
  st.file_kernel = &st;
  iat[SLOT_GetProcAddress] = lookup;
  answer = 7;
  const char *names[] = {"NuL",  "pRn",    "CON",    "aux",    "COM1",
                         "lpt9", "CLOCK$", "CONIN$", "CONOUT$"};
  for (int i = 0; i < 9; i++) {
    expected = names[i];
    if (PATH(names[i], 0) != -EACCES || calls != i + 1 || wrong)
      return 1;
  }
  expected = "C:\\x\\con.txt";
  const wchar base[] = {'C', ':', 92, 'x', 0};
  if (PATH("con.txt", base) != -EACCES || PATH("/c/x/con.txt", 0) != -EACCES ||
      wrong || calls != 11)
    return 2;
  expected = "C:aux";
  if (PATH("C:aux", 0) != -EACCES || wrong || calls != 12)
    return 3;
  expected = "con";
  if (PATH("con/", 0) != -EACCES || wrong || calls != 13)
    return 4;
  if (PATH("a", 0) != 1 || PATH("co", 0) != 2 || PATH("config/a", 0) != 8 ||
      PATH("\\\\.\\pipe\\config", 0) < 0 || calls != 13)
    return 5;
  /* A short output buffer reports the required size. Its contents are
   * undefined. */
  expected = "config";
  answer = 33;
  if (PATH("config", 0) != 6 || wrong || calls != 14)
    return 6;
  answer = 0;
  if (PATH("config", 0) != 6 || wrong || calls != 15)
    return 7;
  answer = 7;
  if (convert_path(iat, &st, "con", 0, st.path_a) != 3 || calls != 15)
    return 8;
  return 0;
}
