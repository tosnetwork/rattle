// Copyright 2026 TOS Network
// Exercise adapter selection and the critical section without a live network.
#define memset runtime_memset
#define memcpy runtime_memcpy
#include "emu.c"
void window_procedure_entry(void) {}
static struct state state;
static u32 existing, writes, reads, errors, failure;
static void *imports[256];
static int held, descriptor_lock, released;
static char replacement;
static u64 cell[2];
static void API acquire(void *lock) {
  if (lock == &state.lock) {
    if (descriptor_lock++)
      ++errors;
    return;
  }
  if (lock != &state.multicast_lock || held)
    ++errors;
  held = 1;
}
static void API release(void *lock) {
  if (lock == &state.lock) {
    if (--descriptor_lock)
      ++errors;
    return;
  }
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
static int retry_tests(void);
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
  return retry_tests();
}

// Record socket operations without warming up the host's multicast route.
static int mode, sends, opened, closed, joins, drops;
static char sender, scratch;
static void reuse_descriptor(void) {
  if (descriptor_lock || emulate(3, &(struct args){{0}}, imports, cell) ||
      new_fd(&state, released ? &sender : &replacement, K_SOCKET, 0) != 0)
    ++errors;
}
static u32 API last_error(void) {
  return mode == 1 || sends == 2 ? 10054 : 10051;
}
static i32 API send_probe(HANDLE h, const void *buf, i32 len, i32 flags,
                          const void *dst, i32 size) {
  if (h != &sender || len != 1 || *(const u8 *)buf != 42 || size != 16 ||
      (sends && (!closed || !drops)))
    ++errors;
  if (descriptor_lock || released)
    ++errors;
  ++sends;
  return mode == 2 || (sends == 2 && mode != 3) ? len : -1;
}
static i32 API local_name(HANDLE h, void *dst, i32 *size) {
  if (mode >= 15)
    reuse_descriptor();
  if (h != &sender || *size != 16 || released)
    ++errors;
  wr32((u8 *)dst + 4, mode == 4 ? 0 : 0x0100007f);
  return mode == 5;
}
static i32 API route(HANDLE h, i32 level, i32 option, void *dst, i32 *size) {
  if (h != &sender || level || option != 9 || *size != 4)
    ++errors;
  wr32(dst, mode == 6 ? 0 : 0x0100007f);
  return mode == 7;
}
static HANDLE API create(i32 family, i32 kind, i32 protocol, void *info,
                         u32 group, u32 flags) {
  if (family != 2 || kind != 2 || protocol != 17 || flags != 0x81)
    ++errors;
  ++opened;
  return mode == 8 ? INVALID_HANDLE : &scratch;
}
static i32 API bind_probe(HANDLE h, const void *addr, i32 size) {
  if (h != &scratch || size != 16 || rd32(addr) != 2 ||
      rd32((const u8 *)addr + 4))
    ++errors;
  return mode == 9;
}
static i32 API membership(HANDLE h, i32 level, i32 option, const void *value,
                          i32 size) {
  if (h != &scratch || level || size != 8 || rd32(value) != 0x030201ef ||
      rd32((const u8 *)value + 4) != 0x0100007f)
    ++errors;
  if (option == 12) {
    ++joins;
    return mode == 10;
  }
  if (option != 13 || joins != 1)
    ++errors;
  ++drops;
  return mode == 11;
}
static i32 API close_probe(HANDLE h) {
  if (h == &sender) {
    ++released;
    return 0;
  }
  if (h != &scratch)
    ++errors;
  ++closed;
  return 0;
}
static i64 send_and_reuse(void) {
  u8 group[16] = {2, 0, 0, 0, 239, 1, 2, 3};
  u8 payload = 42;
  struct args a = {{0, (i64)&payload, 1, 0, (i64)group, 16}};
  return emulate(44, &a, imports, cell);
}
static i32 API bind_and_reuse(HANDLE h, const void *addr, i32 size) {
  if (h == &scratch)
    return bind_probe(h, addr, size);
  if (mode == 16)
    reuse_descriptor();
  else if (send_and_reuse() != 1)
    ++errors;
  return 0;
}
static i32 API bind_route(HANDLE h, i32 level, i32 option, void *dst,
                          i32 *size) {
  if (held) {
    if (released || h != &sender || descriptor_lock)
      ++errors;
    wr32(dst, 0);
    return 0;
  }
  return route(h, level, option, dst, size);
}
static i32 API set_route(HANDLE h, i32 level, i32 option, const void *value,
                         i32 size) {
  if (h == &scratch)
    return membership(h, level, option, value, size);
  if (h != &sender || released || descriptor_lock)
    ++errors;
  return set(h, level, option, value, size);
}
static i32 API connect_and_reuse(HANDLE h, const void *addr, i32 size) {
  reuse_descriptor();
  return 0;
}
static i32 API report_after_reuse(HANDLE h, u32 op, const void *in, u32 len,
                                  void *out, u32 space, u32 *got, void *async,
                                  void *cb) {
  if (released || descriptor_lock || h != &sender ||
      state.fds[0].handle != &replacement)
    ++errors;
  ++writes;
  return 0;
}
static int retry_tests(void) {
  state.net[N_sendto] = send_probe;
  state.net[N_WSAGetLastError] = last_error;
  state.net[N_getsockname] = local_name;
  state.net[N_getsockopt] = route;
  state.net[N_WSASocketW] = create;
  state.net[N_bind] = bind_probe;
  state.net[N_setsockopt] = membership;
  state.net[N_closesocket] = close_probe;
  for (mode = 0; mode < 15; ++mode) {
    u8 group[16] = {2, 0, 0, 0, 239, 1, 2, 3};
    if (mode == 12)
      group[4] = 127;
    u8 payload = 42;
    struct fd tx = {0};
    tx.handle = &sender;
    tx.datagrams = mode != 13;
    i64 args[6] = {0, (i64)&payload, 1, mode == 14, (i64)group, 16};
    sends = opened = closed = joins = drops = 0;
    i64 result = socket_call(imports, &state, 44, args, &tx);
    int retry = mode == 0 || mode == 3;
    int expected = mode == 0 || mode == 2   ? 1
                   : mode == 1 || mode == 3 ? -111
                                            : -101;
    if (result != expected || errors || sends != 1 + retry ||
        opened != (retry || (mode >= 8 && mode <= 11)) ||
        closed != (opened && mode != 8) || joins != (closed && mode != 9) ||
        drops != (joins && mode != 10))
      return 10 + mode;
  }
  // Close and reuse fd 0 during the failed send, during bind and during
  // a nested send on a binding socket, and during connect. Only the last user
  // may close it.
  imports[SLOT_AcquireSRWLockShared] = acquire;
  imports[SLOT_ReleaseSRWLockShared] = release;
  state.net[N_bind] = bind_and_reuse;
  state.net[N_getsockopt] = bind_route;
  state.net[N_setsockopt] = set_route;
  cell[0] = (u64)&state;
  state.net[N_connect] = connect_and_reuse;
  state.net[N_WSAIoctl] = report_after_reuse;
  for (mode = 15; mode <= 18; ++mode) {
    sends = opened = closed = joins = drops = released = writes = 0;
    state.fds[0] =
        (struct fd){.kind = K_SOCKET, .handle = &sender, .datagrams = 1};
    u8 local[16] = {2, 0, 0, 0, 127, 0, 0, 1};
    struct args a = {{0, (i64)local, 16}};
    i64 result = mode == 15 ? send_and_reuse()
                            : emulate(mode == 18 ? 42 : 49, &a, imports, cell);
    if (result != (mode == 15) || released != 1 || errors || held ||
        descriptor_lock || state.fds[0].handle != &replacement ||
        writes != (mode != 15))
      return 10 + mode;
  }
  return 0;
}
