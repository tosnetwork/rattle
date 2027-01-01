// Copyright 2026 TOS Network
// Inject failures at the Winsock boundary without opening a port.
#define memset runtime_memset
#define memcpy runtime_memcpy
#include "emu.c"

void window_procedure_entry(void) {}

static struct state state;
static void *imports[256];
static u32 immediate, queued;
static u32 live, calls, fail_at, locks, errors, mismatch, timed_out;
#define CHECK(x)                                                               \
  do {                                                                         \
    if (!(x))                                                                  \
      return __LINE__;                                                         \
  } while (0)

static int fault(void) {
  if (locks)
    errors++;
  return ++calls == fail_at;
}
static void API acquire(void *p) { locks++; }
static void API release(void *p) { locks--; }
static u32 API last(void) { return 10035; }
static HANDLE open_handle(u32 n) {
  if (fault())
    return (HANDLE)(i64)-1;
  live |= n;
  return (HANDLE)(u64)n;
}
static HANDLE API make_socket(i32 af, i32 type, i32 proto, void *p, u32 group,
                              u32 flags) {
  return open_handle(live ? 2 : 1);
}
static i32 API close_handle(HANDLE h) {
  if (!(live & (u32)(u64)h))
    errors++;
  live &= ~(u32)(u64)h;
  return 0;
}
static i32 API option(HANDLE h, i32 level, i32 name, const void *v, i32 len) {
  if (level != 0xffff || name != -5 || !rd32(v))
    errors++;
  return fault();
}
static i32 API bind_local(HANDLE h, const void *addr, i32 size) {
  const u8 *p = addr;
  if (size != 16 || rd32(p) != 2 || rd32(p + 4) != 0x0100007f)
    errors++;
  return fault();
}
static i32 API listen_one(HANDLE h, i32 n) { return fault(); }
static i32 API mode(HANDLE h, i32 op, u32 *on) { return fault(); }
static i32 API name_of(HANDLE h, void *addr, i32 *len) {
  zero(addr, 16);
  wr32(addr, (u32)(u64)h << 16 | 2);
  return fault();
}
static i32 API peer_of(HANDLE h, void *addr, i32 *len) {
  return name_of((HANDLE)1, addr, len);
}
static i32 API connecting(HANDLE h, const void *addr, i32 len) {
  return immediate ? 0 : -1;
}
static i32 API wait_ready(void *p, u32 n, i32 timeout) {
  struct wsapoll *w = p;
  if (timeout != 5000 || n != 1 || queued)
    errors++;
  // Client writability precedes arrival at the listener.
  if (w->socket == (HANDLE)1 && w->events == 0x100) {
    queued = !timed_out;
    w->revents = 0x100;
  } else {
    w->revents = 0x10;
  }
  return fault() ? -1 : timed_out ? 0 : 1;
}
static HANDLE API accept_peer(HANDLE h, void *addr, i32 *len) {
  zero(addr, 16);
  if (!queued)
    errors++;
  wr32(addr, mismatch ? 0x30002 : 0x20002);
  return open_handle(4);
}
static i32 API inheritance(HANDLE h, u32 mask, u32 flags) { return !fault(); }

static i64 attempt(u8 *out) {
  calls = queued = 0;
  return stream_pair(imports, &state, 1, 0x80001, 0, out);
}

int main(void) {
  imports[SLOT_AcquireSRWLockExclusive] = acquire;
  imports[SLOT_ReleaseSRWLockExclusive] = release;
  state.net[N_WSASocketW] = make_socket;
  state.net[N_closesocket] = close_handle;
  state.net[N_setsockopt] = option;
  state.net[N_bind] = bind_local;
  state.net[N_listen] = listen_one;
  state.net[N_ioctlsocket] = mode;
  state.net[N_getsockname] = name_of;
  state.net[N_getpeername] = peer_of;
  state.net[N_connect] = connecting;
  state.net[N_WSAGetLastError] = last;
  state.net[N_WSAPoll] = wait_ready;
  state.net[N_accept] = accept_peer;
  state.net[N_SetHandleInformation] = inheritance;
  u8 out[8];
  CHECK(attempt(out) == 0 && live == 6 && !locks && !errors);
  u32 steps = calls;
  CHECK(rd32(out) == 0 && rd32(out + 4) == 1);
  CHECK(!do_close(imports, &state, 0) && state.fds[1].endpoint == 1);
  CHECK(!do_close(imports, &state, 1) && !live);
  immediate = 1;
  CHECK(attempt(out) == 0 && queued && !errors);
  CHECK(!do_close(imports, &state, 0) && !do_close(imports, &state, 1));
  immediate = 0;
  memset(out, 0xaa, 8);
  for (fail_at = 1; fail_at <= steps; fail_at++) {
    CHECK(attempt(out) < 0 && !live && !locks && !errors);
    CHECK(!state.fds[0].kind && !state.fds[1].kind);
    CHECK(rd64(out) == 0xaaaaaaaaaaaaaaaaULL);
  }
  fail_at = 0;
  timed_out = 1;
  CHECK(attempt(out) == -110 && !live);
  timed_out = 0;
  mismatch = 1;
  CHECK(attempt(out) == -EIO && !live);
  mismatch = 0;
  for (int i = 1; i < MAX_FDS; i++)
    state.fds[i].kind = K_FILE;
  CHECK(attempt(out) == -EMFILE && !state.fds[0].kind && !live);
  CHECK(!locks && !errors && rd64(out) == 0xaaaaaaaaaaaaaaaaULL);
  return 0;
}
