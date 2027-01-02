// Copyright 2026 TOS Network
// Exercise the runtime dispatch used by tests/library/net/options.rt.
#define memset runtime_memset
#define memcpy runtime_memcpy
#include "emu.c"

void window_procedure_entry(void) {}
extern int printf(const char *, ...);
__declspec(dllimport) HANDLE API LoadLibraryA(const char *);
__declspec(dllimport) void *API GetProcAddress(HANDLE, const char *);

static struct state state;
static void *imports[256];
static u64 cell[2];
#define REQUEST(nr, ...)                                                       \
  emulate(nr, &(struct args){{__VA_ARGS__}}, imports, cell)

static int probe(int explicit_interface) {
  u8 any[16] = {2}, loopback[16] = {2, 0, 0, 0, 127, 0, 0, 1};
  u8 group[16] = {2, 0, 0, 0, 239, 1, 2, 3};
  u8 membership[] = {239, 1, 2, 3, 127, 0, 0, 1};
  u8 byte = 0;
  i32 room = 16;
  u64 timeout[2] = {5, 0};
  i64 rx = REQUEST(41, 2, 0x80002, 0);
  i64 tx = REQUEST(41, 2, 0x80002, 0);
  const char *step = "socket";
  i64 result = rx < 0 ? rx : tx;
  i64 alias = -1;
  int ok = 0;
  if (result < 0)
    goto done;
#define EXPECT(label, want, nr, ...)                                           \
  do {                                                                         \
    step = label;                                                              \
    result = REQUEST(nr, __VA_ARGS__);                                         \
    if (result != (want))                                                      \
      goto done;                                                               \
  } while (0)
  EXPECT("bind receiver", 0, 49, rx, (i64)any, 16);
  if (explicit_interface)
    EXPECT("select interface", 0, 54, tx, 0, 32, (i64)(loopback + 4), 4);
  EXPECT("bind sender", 0, 49, tx, (i64)loopback, 16);
  EXPECT("read port", 0, 51, rx, (i64)any, (i64)&room);
  group[2] = any[2];
  group[3] = any[3];
  EXPECT("receive timeout", 0, 54, rx, 1, 20, (i64)timeout, 16);
  /* The emulation maps both a timeout and WSAEWOULDBLOCK to EAGAIN.
   * Check Winsock directly on the original handle to distinguish them. */
  step = "duplicate";
  result = alias = REQUEST(32, rx);
  if (alias < 0)
    goto done;
  EXPECT("enable through duplicate", 0, 72, alias, 4, O_NONBLOCK);
  EXPECT("original flags", O_RDWR | O_NONBLOCK, 72, rx, 3);
  EXPECT("unrelated socket", O_RDWR, 72, tx, 3);
  struct state *st = &state;
  step = "original nonblocking receive";
  i32 got = NET(fn_recvfrom, recvfrom)(state.fds[rx].handle, &byte, 1, 0, 0, 0);
  result = got < 0 ? NET(fn_GetLastError, WSAGetLastError)() : got;
  if (result != WSAEWOULDBLOCK)
    goto done;
  u32 off = 0;
  EXPECT("disable through original", 0, 16, rx, 0x5421, (i64)&off);
  EXPECT("duplicate flags", O_RDWR, 72, alias, 3);
  EXPECT("close duplicate", 0, 3, alias);
  alias = -1;
  u32 selected = 0;
  i32 bytes = 4;
  EXPECT("multicast interface", 0, 55, tx, 0, 32, (i64)&selected, (i64)&bytes);
  if (bytes != 4 || selected != rd32(loopback + 4))
    goto done;
  EXPECT("first send", 1, 44, tx, (i64) "1", 1, 0x4000, (i64)group, 16);
  EXPECT("join", 0, 54, rx, 0, 35, (i64)membership, 8);
  EXPECT("second send", 1, 44, tx, (i64) "2", 1, 0x4000, (i64)group, 16);
  EXPECT("receive", 1, 45, rx, (i64)&byte, 1, 0, 0, 0);
  if (byte != '2')
    goto done;
  EXPECT("leave", 0, 54, rx, 0, 36, (i64)membership, 8);
  ok = 1;
done:
  if (alias >= 0)
    REQUEST(3, alias);
  if (rx >= 0)
    REQUEST(3, rx);
  if (tx >= 0)
    REQUEST(3, tx);
  printf("runtime %s %s result=%lld post_join=%d\n",
         explicit_interface ? "explicit" : "bound", step, result, ok);
  return ok;
}

// Adapt vromanov/rattle-windows ac1b43c499 test/rest.h. Bind both
// sockets before releasing the target so the sender cannot take its port.
static int udp_refusal(int connected) {
  u8 peer[16] = {2, 0, 0, 0, 127, 0, 0, 1};
  u8 byte = 0;
  i32 room = 16;
  u64 timeout[2] = {1, 0};
  i64 target = REQUEST(41, 2, 2, 0);
  i64 tx = REQUEST(41, 2, 2, 0);
  i64 result = -1;
  int ok = 0;
  if (target < 0 || tx < 0 || REQUEST(49, target, (i64)peer, 16) ||
      REQUEST(49, tx, (i64)peer, 16) ||
      REQUEST(51, target, (i64)peer, (i64)&room) ||
      REQUEST(54, tx, 1, 20, (i64)timeout, 16) || REQUEST(3, target))
    goto done;
  target = -1;
  if (connected && REQUEST(42, tx, (i64)peer, 16))
    goto done;
  if (REQUEST(44, tx, (i64)&byte, 1, 0, connected ? 0 : (i64)peer,
              connected ? 0 : 16) != 1)
    goto done;
  result = REQUEST(45, tx, (i64)&byte, 1, 0, 0, 0);
  ok = result == (connected ? -111 : -EAGAIN);
done:
  if (tx >= 0)
    REQUEST(3, tx);
  if (target >= 0)
    REQUEST(3, target);
  printf("udp connected=%d receive=%lld ok=%d\n", connected, result, ok);
  return ok;
}

static int mixed_poll(void) {
  i32 ends[2];
  if (REQUEST(22, (i64)ends))
    return 0;
  i64 rx = REQUEST(41, 2, 2, 0);
  i64 tx = REQUEST(41, 2, 2, 0);
  u8 addr[16] = {2, 0, 0, 0, 127, 0, 0, 1}, byte = 42;
  i32 room = 16;
  struct entry {
    i32 fd;
    u16 want, got;
  } e[2] = {{ends[0], 1, 0}, {(i32)rx, 1, 0}};
  int ok = rx >= 0 && tx >= 0 && !REQUEST(49, rx, (i64)addr, 16) &&
           !REQUEST(51, rx, (i64)addr, (i64)&room) &&
           !REQUEST(7, (i64)e, 2, 30) &&
           REQUEST(44, tx, (i64)&byte, 1, 0, (i64)addr, 16) == 1 &&
           REQUEST(7, (i64)e, 2, 1000) == 1 && !e[0].got && e[1].got == 1 &&
           REQUEST(1, ends[1], (i64)&byte, 1) == 1 &&
           REQUEST(7, (i64)e, 2, 1000) == 2 && e[0].got == 1 && e[1].got == 1;
  if (rx >= 0)
    REQUEST(3, rx);
  if (tx >= 0)
    REQUEST(3, tx);
  REQUEST(3, ends[0]);
  REQUEST(3, ends[1]);
  printf("mixed pipe and socket poll ok=%d\n", ok);
  return ok;
}

// Adapt vromanov/rattle-windows ac1b43c499 test/rest.h:72-101.
static int tcp_cases(void) {
  u8 peer[16] = {2, 0, 0, 0, 127, 0, 0, 1}, buf[5] = {0};
  i32 room = 16, err = 0, bytes = 4;
  i64 listener = REQUEST(41, 2, 1, 0), client = -1, served = -1, alias = -1;
  i64 interval[2] = {0, 100000};
  i64 result = listener;
  u64 start, end, hz;
  int ok = 0;
  const char *step = "socket";
  struct {
    i32 fd;
    u16 want, got;
  } p = {0, 4, 0};
  if (listener < 0)
    goto done;
#define CHECK(label, want, nr, ...)                                            \
  do {                                                                         \
    step = label;                                                              \
    result = REQUEST(nr, __VA_ARGS__);                                         \
    if (result != (want))                                                      \
      goto done;                                                               \
  } while (0)
  CHECK("bind", 0, 49, listener, (i64)peer, 16);
  CHECK("port", 0, 51, listener, (i64)peer, (i64)&room);
  // Reserve the port without listening until the refusal is observed.
  client = REQUEST(41, 2, 1 | O_NONBLOCK, 0);
  if (client < 0)
    goto done;
  p.fd = (i32)client;
  CHECK("pending", -115, 42, client, (i64)peer, 16);
  CHECK("refused poll", 1, 7, (i64)&p, 1, 5000);
  CHECK("socket error", 0, 55, client, 1, 4, (i64)&err, (i64)&bytes);
  if (err != 111 || bytes != 4)
    goto done;
  CHECK("close refused", 0, 3, client);
  client = -1;
  CHECK("listen", 0, 50, listener, 1);
  client = REQUEST(41, 2, 1, 0);
  if (client < 0)
    goto done;
  CHECK("connect", 0, 42, client, (i64)peer, 16);
  served = REQUEST(43, listener, (i64)peer, (i64)&room);
  if (served < 0)
    goto done;
  CHECK("receive timeout", 0, 54, served, 1, 20, (i64)interval, 16);
  void **iat = imports;
  CALL(fn_Counter, QueryPerformanceFrequency)(&hz);
  CALL(fn_Counter, QueryPerformanceCounter)(&start);
  CHECK("timed read", -EAGAIN, 45, served, (i64)buf, 5, 0, 0, 0);
  CALL(fn_Counter, QueryPerformanceCounter)(&end);
  if ((end - start) * 1000 < 90 * hz)
    goto done;
  printf("tcp refused=%d timeout_ms=%llu\n", err, (end - start) * 1000 / hz);
  CHECK("dup2", 90, 33, client, 90);
  alias = 90;
  CHECK("later send", 5, 44, alias, (i64) "later", 5, 0, 0, 0);
  for (int at = 0; at < 5;) {
    step = "later receive";
    result = REQUEST(45, served, (i64)(buf + at), 5 - at, 0, 0, 0);
    if (result <= 0)
      goto done;
    at += (int)result;
  }
  for (int i = 0; i < 5; i++)
    if (buf[i] != "later"[i])
      goto done;
  CHECK("close duplicate", 0, 3, alias);
  alias = -1;
  CHECK("close peer", 0, 3, served);
  served = -1;
  step = "write after peer close";
  for (int i = 0; i < 200; i++) {
    result = REQUEST(44, client, (i64) "x", 1, 0x4000, 0, 0);
    if (result < 0)
      break;
    CALL(fn_Sleep, Sleep)(2);
  }
  ok = result == -EPIPE;
done:
  if (alias >= 0)
    REQUEST(3, alias);
  if (served >= 0)
    REQUEST(3, served);
  if (client >= 0)
    REQUEST(3, client);
  if (listener >= 0)
    REQUEST(3, listener);
  printf("tcp %s result=%lld error=%d ok=%d\n", step, result, err, ok);
  return ok;
#undef CHECK
}

int main(void) {
  cell[0] = (u64)&state;
  HANDLE kernel = LoadLibraryA("kernel32.dll");
  if (!kernel)
    return 2;
#define IMPORT(name)                                                           \
  imports[SLOT_##name] = GetProcAddress(kernel, #name);                        \
  if (!imports[SLOT_##name])                                                   \
  return 3
  IMPORT(GetCurrentProcessId);
  IMPORT(GetStdHandle);
  IMPORT(GetCurrentProcess);
  IMPORT(DuplicateHandle);
  IMPORT(CloseHandle);
  IMPORT(CreatePipe);
  IMPORT(QueryPerformanceCounter);
  IMPORT(QueryPerformanceFrequency);
  IMPORT(GetLastError);
  IMPORT(Sleep);
  IMPORT(WriteFile);
  IMPORT(LoadLibraryA);
  IMPORT(GetProcAddress);
  IMPORT(AcquireSRWLockShared);
  IMPORT(ReleaseSRWLockShared);
  IMPORT(AcquireSRWLockExclusive);
  IMPORT(ReleaseSRWLockExclusive);
  int bound = probe(0);
  int explicit_route = probe(1);
  return !bound || !explicit_route || !udp_refusal(1) || !udp_refusal(0) ||
         !mixed_poll() || !tcp_cases();
}
