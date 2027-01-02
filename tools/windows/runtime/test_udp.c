// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Connected UDP errors from vromanov/rattle-windows ac1b43c499.
#define memset runtime_memset
#define memcpy runtime_memcpy
#include "emu.c"
void window_procedure_entry(void) {}
static struct state state;
static u32 calls, report, fail, errors;
static i32 API join_peer(HANDLE h, const void *a, i32 size) {
  return fail ? -1 : 0;
}
static i32 API control(HANDLE h, u32 op, const void *input, u32 len, void *out,
                       u32 space, u32 *got, void *async, void *cb) {
  if (h != &state || op != 0x9800000c || len != 4 || out || space || !got ||
      async || cb)
    ++errors;
  ++calls;
  report = *(const u32 *)input;
  return 0;
}
static i32 API receive(HANDLE h, void *buf, i32 size, i32 flags, void *addr,
                       i32 *room) {
  return -1;
}
static u32 code = 10054;
static u32 API reset(void) { return code; }
static i32 API send_failed(HANDLE h, void *buf, i32 size, i32 flags) {
  return -1;
}
int main(void) {
  state.net[N_connect] = join_peer;
  state.net[N_WSAIoctl] = control;
  state.net[N_recvfrom] = receive;
  state.net[N_WSAGetLastError] = reset;
  u8 peer[16] = {2, 0, 1, 2, 127, 0, 0, 1};
  struct fd sock = {.handle = &state, .datagrams = 1};
  i64 args[6] = {0, (i64)peer, 16};
  fail = 1;
  if (socket_call(0, &state, 42, args, &sock) != -104 || calls)
    return 1;
  fail = 0;
  if (socket_call(0, &state, 42, args, &sock) || calls != 1 || report != 1)
    return 2;
  if (socket_call(0, &state, 45, args, &sock) != -111 ||
      socket_call(0, &state, 0, args, &sock) != -111)
    return 3;
  peer[0] = 0;
  if (socket_call(0, &state, 42, args, &sock) || calls != 2 || report)
    return 4;
  peer[0] = 2;
  sock.datagrams = 0;
  if (socket_call(0, &state, 42, args, &sock) || calls != 2 ||
      socket_call(0, &state, 45, args, &sock) != -104)
    return 5;
  state.net[N_send] = send_failed;
  if (socket_call(0, &state, 44, args, &sock) != -104)
    return 6;
  code = 10053;
  if (socket_call(0, &state, 44, args, &sock) != -EPIPE ||
      socket_call(0, &state, 1, args, &sock) != -EPIPE ||
      socket_call(0, &state, 45, args, &sock) != -103)
    return 7;
  sock.datagrams = 1;
  if (socket_call(0, &state, 44, args, &sock) != -103)
    return 8;
  code = 10054;
  if (socket_call(0, &state, 44, args, &sock) != -111)
    return 9;
  code = 10060;
  if (socket_call(0, &state, 44, args, &sock) != -EAGAIN)
    return 10;
  return errors != 0;
}
