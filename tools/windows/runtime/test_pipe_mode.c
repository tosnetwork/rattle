// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Adapt vromanov/rattle-windows ac1b43c499 test/rest.h pipe_cases.
#define memset runtime_memset
#define memcpy runtime_memcpy
#include "emu.c"
void window_procedure_entry(void) {}
static struct state st;
static void *iat[256];
#define REQUEST(nr, ...)                                                       \
  call_locked(iat, &st, nr, &(struct args){{__VA_ARGS__}})
static int closed, modes, reject, held, kept, attempts, bad;
static int gated, switching;
static void API lock_writer(void *p) {
  if (gated++)
    ++bad;
}
static void API unlock_writer(void *p) {
  if (--gated)
    ++bad;
}
static i32 API quota(HANDLE h, void *io, void *out, u32 size, u32 cls) {
  if (!gated || held || size != 40 || cls != 24 || h != &kept)
    ++bad;
  ((u32 *)out)[7] = 1;
  ((u32 *)out)[8] = 3;
  return 0;
}
static u64 cell[2];
static void API acquire(void *p) {
  if (held++)
    ++bad;
}
static void API release(void *p) {
  if (--held)
    ++bad;
  if (switching) {
    int before = modes;
    u32 original = st.fds[2].flags;
    if (gated || REQUEST(72, 2, 4, original) || modes != before ||
        REQUEST(72, 2, 4, original ^ O_NONBLOCK) != -EBUSY || modes != before ||
        REQUEST(72, switching == 1, 3) != original)
      ++bad;
  }
}
static HANDLE API self(void) { return &st; }
static i32 API duplicate(HANDLE from, HANDLE h, HANDLE to, HANDLE *out,
                         u32 access, i32 inherit, u32 flags) {
  if (!held || h != (switching == 2 ? &closed : &modes) || inherit ||
      flags != 2)
    ++bad;
  *out = &kept;
  return 1;
}
static i32 API create_pipe(HANDLE *r, HANDLE *w, void *sa, u32 size) {
  *r = &closed;
  *w = &modes;
  return 1;
}
static i32 API set_mode(HANDLE h, u32 *mode, u32 *count, u32 *timeout) {
  ++modes;
  return !count && !timeout && *mode <= 1 && modes != reject;
}
static void *API lookup(HANDLE h, const char *name) { return set_mode; }
static i32 API close_handle(HANDLE h) {
  if (h == &kept)
    ++kept;
  ++closed;
  return 1;
}
static u32 API denied(void) { return 5; }
static i32 API read_pipe(HANDLE h, void *buf, u32 n, u32 *done, void *over) {
  if (held || gated || kept || h != &kept)
    ++bad;
  *done = 1;
  return 1;
}
static i32 API write_pipe(HANDLE h, const void *buf, u32 n, u32 *done,
                          void *over) {
  if (held || kept || h != &kept)
    ++bad;
  if (switching) {
    if (gated)
      ++bad;
    *done = n;
    return 1;
  }
  if (!attempts++) {
    if (REQUEST(3, 1) || new_fd(&st, &modes, K_PIPE, O_WRONLY) != 1)
      ++bad;
  }
  *done = n <= 4096 ? n : 0;
  return 1;
}
#ifdef NATIVE_PIPE
__declspec(dllimport) HANDLE API LoadLibraryA(const char *);
__declspec(dllimport) void *API GetProcAddress(HANDLE, const char *);
static int native_pipe(void) {
  HANDLE k = LoadLibraryA("kernel32.dll");
  if (!k)
    return 10;
  st.pipe_query = 0;
  st.file_kernel = k;
#define IMPORT(name)                                                           \
  if (!(iat[SLOT_##name] = GetProcAddress(k, #name)))                          \
  return 11
  IMPORT(GetProcAddress);
  IMPORT(CreatePipe);
  IMPORT(QueryPerformanceCounter);
  IMPORT(QueryPerformanceFrequency);
  IMPORT(Sleep);
  IMPORT(VirtualAlloc);
  IMPORT(VirtualFree);
  IMPORT(ReadFile);
  IMPORT(WriteFile);
  IMPORT(CloseHandle);
  IMPORT(GetLastError);
  IMPORT(DuplicateHandle);
  IMPORT(GetCurrentProcess);
  IMPORT(AcquireSRWLockShared);
  IMPORT(ReleaseSRWLockShared);
  IMPORT(AcquireSRWLockExclusive);
  IMPORT(ReleaseSRWLockExclusive);
  i32 ends[2];
  if (REQUEST(293, (i64)ends, O_NONBLOCK | O_CLOEXEC))
    return 12;
  i32 r = ends[0], w = ends[1];
  i64 alias = REQUEST(32, r);
  if (alias < 0 || REQUEST(72, alias, 4, 0) || REQUEST(72, r, 3) != 0 ||
      REQUEST(72, r, 4, O_NONBLOCK) || REQUEST(72, alias, 3) != O_NONBLOCK ||
      REQUEST(72, w, 3) != (O_WRONLY | O_NONBLOCK) || REQUEST(72, r, 1) != 1 ||
      REQUEST(72, alias, 1))
    return 13;
  // vromanov/rattle-windows test/rest.h:108-126, plus full and buffered HUP.
  struct entry {
    i32 fd;
    u16 want, got;
  } e[17] = {{r, 1, 0}, {w, 4, 0}};
  u64 start, end, hz;
  CALL(fn_Counter, QueryPerformanceFrequency)(&hz);
  CALL(fn_Counter, QueryPerformanceCounter)(&start);
  if (emulate(7, &(struct args){{(i64)e, 1, 60}}, iat, cell) || e[0].got)
    return 30;
  CALL(fn_Counter, QueryPerformanceCounter)(&end);
  if ((end - start) * 1000 < 50 * hz)
    return 31;
  for (int i = 2; i < 17; i++)
    e[i].fd = -1;
  if (do_poll(iat, &st, (u8 *)e, 17, 1000) != 1 || e[0].got || e[1].got != 4)
    return 32;
  static u8 block[4096];
  if (do_read(iat, &st.fds[alias], block, 0, -1) != 0)
    return 20;
  if (emulate(0, &(struct args){{alias, (i64)block, 1}}, iat, cell) != -EAGAIN)
    return 14;
  block[0] = 42;
  if (do_write(iat, &st.fds[w], block, 1, -1) != 1)
    return 15;
  block[0] = 0;
  if (do_read(iat, &st.fds[r], block, 1, -1) != 1 || block[0] != 42)
    return 16;
  block[0] = 0;
  int filled = 0;
  for (int i = 0; i < 1024; i++) {
    i64 n =
        emulate(1, &(struct args){{w, (i64)block, sizeof block}}, iat, cell);
    if (n == -EAGAIN && i) {
      filled = i;
      break;
    }
    if (n != sizeof block)
      return 17;
  }
  if (do_poll(iat, &st, (u8 *)e, 2, 0) != 1 || e[0].got != 1 || e[1].got)
    return 33;
  if (!filled || do_read(iat, &st.fds[r], block, 1, -1) != 1)
    return 18;
  block[0] = 42;
  struct iovec v[2] = {{block, 1}, {block + 1, 4095}};
  if (emulate(1, &(struct args){{w, (i64)block, 4096}}, iat, cell) != -EAGAIN ||
      emulate(20, &(struct args){{w, (i64)v, 2}}, iat, cell) != -EAGAIN ||
      REQUEST(3, w))
    return 21;
  if (do_poll(iat, &st, (u8 *)e, 1, 0) != 1 || e[0].got != 17)
    return 34;
  i64 left = (i64)filled * 4096 - 1;
  while (left > 0) {
    i64 n = do_read(iat, &st.fds[r], block, sizeof block, -1);
    if (n <= 0 || n > left)
      return 22;
    for (i64 i = 0; i < n; i++)
      if (block[i])
        return 23;
    left -= n;
  }
  i64 ts[2] = {1, 0};
  if (emulate(271, &(struct args){{(i64)e, 1, (i64)ts}}, iat, cell) != 1 ||
      e[0].got != 16)
    return 35;
  if (do_read(iat, &st.fds[r], block, 1, -1) != 0 || REQUEST(3, r) ||
      REQUEST(3, alias))
    return 19;
  return 0;
}
#endif
int main(void) {
  iat[SLOT_AcquireSRWLockExclusive] = lock_writer;
  iat[SLOT_ReleaseSRWLockExclusive] = unlock_writer;
  st.pipe_query = quota;
  st.file_kernel = &st;
  iat[SLOT_CreatePipe] = create_pipe;
  iat[SLOT_GetProcAddress] = lookup;
  iat[SLOT_CloseHandle] = close_handle;
  iat[SLOT_GetLastError] = denied;
  iat[SLOT_WriteFile] = write_pipe;
  i32 ends[2] = {-1, -1};
  reject = 2;
  if (REQUEST(293, (i64)ends, O_NONBLOCK) != -EACCES || closed != 2 ||
      ends[0] != -1 || ends[1] != -1 || fd_of(&st, 0) || fd_of(&st, 1))
    return 1;
  if (REQUEST(22, (i64)ends) || modes != 2)
    return 2;
  reject = 3;
  if (REQUEST(72, ends[0], 4, O_NONBLOCK) != -EACCES || REQUEST(72, ends[0], 3))
    return 3;
  if (REQUEST(72, ends[1], 4, O_NONBLOCK))
    return 4;
  static u8 block[8192];
  iat[SLOT_AcquireSRWLockShared] = acquire;
  iat[SLOT_ReleaseSRWLockShared] = release;
  iat[SLOT_GetCurrentProcess] = self;
  iat[SLOT_DuplicateHandle] = duplicate;
  cell[0] = (u64)&st;
  struct args a = {{ends[1], (i64)block, sizeof block}};
  if (REQUEST(72, 1, 4, 0))
    return 25;
  iat[SLOT_ReadFile] = read_pipe;
  st.fds[2] = st.fds[0];
  st.fds[2].handle = &switching;
  join_alias(&st, &st.fds[0], 2);
  switching = 2;
  struct args read_args = {{0, (i64)block, 1}};
  if (emulate(0, &read_args, iat, cell) != 1 || bad || kept != 1)
    return 36;
  kept = 0;
  if (REQUEST(72, 2, 4, O_NONBLOCK) || REQUEST(72, 0, 3) != O_NONBLOCK)
    return 37;
  struct iovec vec = {block, 1};
  if (emulate(19, &(struct args){{0, (i64)&vec, 1}}, iat, cell) != 1 || bad ||
      kept != 1)
    return 38;
  if (REQUEST(72, 2, 4, 0) || REQUEST(3, 2))
    return 39;
  kept = 0;
  st.fds[2] = st.fds[1];
  st.fds[2].handle = &switching;
  join_alias(&st, &st.fds[1], 2);
  switching = 1;
  if (emulate(1, &a, iat, cell) != sizeof block || bad || kept != 1)
    return 26;
  switching = kept = 0;
  if (REQUEST(72, 2, 4, O_NONBLOCK) ||
      REQUEST(72, 1, 3) != (O_WRONLY | O_NONBLOCK) || REQUEST(3, 2))
    return 27;
  if (emulate(1, &(struct args){{ends[1], (i64)block, 4096}}, iat, cell) !=
          -EAGAIN ||
      attempts || kept != 1 || gated || held || bad)
    return 24;
  kept = 0;
  if (emulate(1, &a, iat, cell) != sizeof block || attempts != 3 || kept != 1 ||
      held || bad)
    return 5;
  if (REQUEST(3, ends[0]) || REQUEST(3, ends[1]))
    return 6;
#ifdef NATIVE_PIPE
  return native_pipe();
#else
  return 0;
#endif
}
