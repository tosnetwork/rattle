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

static i32 API seek(HANDLE h, i64 delta, i64 *to, u32 origin) {
  ++calls;
  if (delta < 0)
    return 0;
  if (to)
    *to = delta;
  return 1;
}

static u32 API last_error(void) { return 131; } /* ERROR_NEGATIVE_SEEK */
static i32 API truncate_file(HANDLE h) {
  ++calls;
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
  /* Adapt the errno cases in vromanov/rattle-windows ac1b43c499. */
  calls = 0;
  iat[SLOT_SetFilePointerEx] = seek;
  iat[SLOT_SetEndOfFile] = truncate_file;
  iat[SLOT_GetLastError] = last_error;
  struct fd *fd = &state.fds[4];
  fd->kind = K_FILE;
  struct args args = {{4, -100, 1}};
  if (call_locked(iat, &state, 8, &args) != -EINVAL || calls != 1)
    return 16;
  calls = 0;
  args.a[1] = 7;
  if (call_locked(iat, &state, 77, &args) != -EINVAL || calls)
    return 17;
  fd->flags = O_PATH;
  if (call_locked(iat, &state, 77, &args) != -EBADF || calls)
    return 18;
  fd->flags = O_WRONLY;
  if (call_locked(iat, &state, 77, &args) || calls != 4)
    return 19;
  calls = 0;
  fd->kind = K_PIPE;
  if (do_read(iat, fd, buf, 1, -1) != -EBADF ||
      do_vector(iat, fd, 0, 0, -1, 0) != -EBADF || calls)
    return 20;
  fd->flags = 0;
  if (do_write(iat, fd, buf, 0, -1) != -EBADF ||
      pipe_vector(iat, fd, 0, 0) != -EBADF || calls)
    return 21;
  if (do_read(iat, fd, buf, 1, -1) || calls != 1)
    return 22;
  /* Compare Linux x64 positioned calls on a valid and an invalid fd. */
  fd->kind = K_NULL;
  fd->flags = O_RDWR;
  struct iovec piece = {buf, 1};
  const int ids[] = {18, 17, 295, 296, 327, 328};
  for (int i = 0; i < 6; i++) {
    int nr = ids[i];
    for (i64 off = -2; off <= 0; ++off) {
      struct args io = {{4, nr < 19 ? (i64)buf : (i64)&piece, 1, off}};
      int invalid = off < 0 && !(nr >= 327 && off == -1);
      int result = nr == 18 || nr == 296 || nr == 328;
      if (call_locked(iat, &state, nr, &io) != (invalid ? -EINVAL : result))
        return 23 + i;
      io.a[0] = -1;
      if (call_locked(iat, &state, nr, &io) != (invalid ? -EINVAL : -EBADF))
        return 29 + i;
    }
  }
  if (calls != 1)
    return 35;
  return 0;
}
