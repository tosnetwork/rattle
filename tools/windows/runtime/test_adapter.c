// Copyright 2026 TOS Network
// Exercise adapter selection and the critical section without a live network.
#define memset runtime_memset
#define memcpy runtime_memcpy
#include "emu.c"
void window_procedure_entry(void) {}
static struct state state;
static u32 existing, writes, reads, errors, failure;
static void *imports[256];
static int held;
static void API acquire(void *lock) {
  if (lock != &state.multicast_lock || held)
    ++errors;
  held = 1;
}
static void API release(void *lock) {
  if (lock != &state.multicast_lock || !held)
    ++errors;
  held = 0;
}
static i32 API bind_ok(HANDLE h, const void *addr, i32 size) { return 0; }
static i32 API get(HANDLE h, i32 level, i32 option, void *dst, i32 *size) {
  ++reads;
  if (!held || level || option != 9 || *size != 4)
    ++errors;
  wr32(dst, existing);
  return failure;
}
static i32 API set(HANDLE h, i32 level, i32 option, const void *val, i32 size) {
  ++writes;
  if (!held || level || option != 9 || size != 4 || rd32(val) != 0x0100007f)
    ++errors;
  return 0;
}
int main(void) {
  imports[SLOT_AcquireSRWLockExclusive] = acquire;
  imports[SLOT_ReleaseSRWLockExclusive] = release;
  state.net[N_bind] = bind_ok;
  state.net[N_getsockopt] = get;
  state.net[N_setsockopt] = set;
  // Vary UDP, address family, bound address, existing route and query failure.
  for (int i = 0; i < 32; i++) {
    u8 local[28] = {2, 0, 0, 0, 127, 0, 0, 1};
    struct fd fd = {0};
    fd.datagrams = i & 1;
    if (i & 2)
      local[0] = 10;
    if (i & 4)
      local[4] = 0;
    existing = i & 8;
    failure = i & 16;
    writes = reads = 0;
    i64 a[6] = {0, (i64)local, sizeof local};
    if (socket_call(imports, &state, 49, a, &fd) != 0 || held || errors ||
        reads != ((i & 7) == 1) || writes != (i == 1))
      return 1;
  }
  struct fd tx = {0};
  u8 local[4] = {127, 0, 0, 1};
  i64 args[6] = {0, 0, 32, (i64)local, 4};
  writes = 0;
  if (socket_call(imports, &state, 54, args, &tx) || errors || held ||
      writes != 1)
    return 2;
  args[4] = 3;
  if (socket_call(imports, &state, 54, args, &tx) != -EINVAL || errors ||
      held || writes != 1)
    return 3;
  return 0;
}
