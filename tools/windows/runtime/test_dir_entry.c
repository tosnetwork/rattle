// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// A missing native API must not redirect a lookup to a stale path.
#define memset runtime_memset
#define memcpy runtime_memcpy
#include "emu.c"

void window_procedure_entry(void) {}
static struct state state;
static u64 storage[(sizeof(struct buffered) + DIR_BUFFER + 8) / 8];
static unsigned lookups;
static i32 API convert(u32 cp, u32 flags, const char *src, i32 n, wchar *out,
                       i32 room) {
  if (out != state.path_a || !same_text(src, "x") || room < 2)
    return 0;
  out[0] = 'x';
  out[1] = 0;
  return 2;
}
static void *API missing(HANDLE h, const char *name) {
  if (same_text(name, "GetModuleHandleA"))
    ++lookups;
  return 0;
}
static HANDLE API load(const char *name) { return &state; }

int main(void) {
  void *iat[256] = {0};
  iat[SLOT_LoadLibraryA] = load;
  iat[SLOT_GetProcAddress] = missing;
  iat[SLOT_MultiByteToWideChar] = convert;
  struct buffered *listing = (struct buffered *)storage;
  listing->data[DIR_BUFFER] = 'd';
  state.fds[4].kind = K_DIR;
  state.fds[4].buffer = listing;
  state.fds[4].handle = &state;
  struct meta m;
  if (meta_at(iat, &state, 4, "x", 0, &m) != -ENOSYS || lookups != 1)
    return 1;
  if (meta_at(iat, &state, 4, "x", 0x100, &m) != -ENOSYS || lookups != 2)
    return 2;
  if (meta_at(iat, &state, 5, "x", 0, &m) != -EBADF || lookups != 2)
    return 3;
  return 0;
}
