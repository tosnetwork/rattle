// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Verify access checks before any host operation, including empty requests.
#define memset runtime_memset
#define memcpy runtime_memcpy
#include "emu.c"

void window_procedure_entry(void) {}
static struct state state;
static unsigned calls;
static i32 API read_file(HANDLE h, void *buf, u32 n, u32 *done, void *over) {
  ++calls;
  *done = 0;
  return 1;
}

int main(void) {
  void *iat[256] = {0};
  iat[SLOT_ReadFile] = read_file;
  struct fd file = {.kind = K_FILE};
  u8 buf[256];
  for (int offset = -1; offset <= 1; ++offset) {
    for (unsigned len = 0; len <= 1; ++len) {
      for (unsigned i = 0; i < 2; ++i) {
        file.flags = i ? O_PATH : 0;
        if (do_write(iat, &file, buf, len, offset) != -EBADF)
          return 1;
        file.flags = i ? O_PATH : O_WRONLY;
        if (do_read(iat, &file, buf, len, offset) != -EBADF)
          return 2;
      }
    }
  }
  file.flags = O_WRONLY;
  if (do_vector(iat, &file, 0, 0, -1, 0) != -EBADF)
    return 10;
  file.flags = 0;
  if (do_vector(iat, &file, 0, 0, -1, 1) != -EBADF)
    return 11;
  if (calls)
    return 3;
  file.flags = O_RDWR;
  if (do_read(iat, &file, buf, 0, -1) || do_write(iat, &file, buf, 0, -1))
    return 4;
  struct meta m;
  struct fd null_file = {.kind = K_NULL, .flags = O_RDWR};
  if (meta_of(iat, &null_file, &m))
    return 5;
  fill_stat(buf, &m);
  if (rd64(buf + 40) != 259 || rd64(buf + 16) != 1)
    return 6;
  if (meta_at(iat, &state, AT_FDCWD, "/dev/null", 0, &m))
    return 7;
  fill_statx(buf, &m);
  if (rd32(buf + 128) != 1 || rd32(buf + 132) != 3)
    return 8;
  if (do_write(iat, &null_file, buf, 1, -1) != 1 ||
      do_read(iat, &null_file, buf, 1, -1))
    return 9;
  null_file.flags = O_WRONLY;
  if (do_read(iat, &null_file, buf, 0, -1) != -EBADF)
    return 12;
  null_file.flags = 0;
  if (do_write(iat, &null_file, buf, 0, -1) != -EBADF)
    return 13;
  null_file.flags = O_PATH;
  if (do_vector(iat, &null_file, 0, 0, -1, 1) != -EBADF ||
      do_vector(iat, &null_file, 0, 0, -1, 0) != -EBADF)
    return 14;
  if (m.mode != 0020666)
    return 15;
  return 0;
}
