// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
#define memset runtime_memset
#define memcpy runtime_memcpy
#include "emu.c"

void window_procedure_entry(void) {}
static struct state state;
static void *iat[256];
static u64 storage[(1 << 17) + 8];
static unsigned copies, closed, freed, bad, sockets;
static int fail;
static i32 API pipe_handles(HANDLE *in, HANDLE *out, void *sa, u32 bytes) {
  *in = &closed;
  *out = &copies;
  return 1;
}
static HANDLE API process(void) { return &state; }
static u32 API pid(void) { return 1; }
static i32 API duplicate(HANDLE src, HANDLE h, HANDLE dst, HANDLE *out,
                         u32 access, i32 inherit, u32 options) {
  if (!h || h == INVALID_HANDLE || options != 2 || inherit)
    ++bad;
  ++copies;
  *out = &copies;
  return !fail;
}
static i32 API close_handle(HANDLE h) {
  ++closed;
  return 1;
}
static u32 API last_error(void) { return 5; }
static i32 API duplicate_socket(HANDLE s, u32 id, void *info) { return 0; }
static HANDLE API make_socket(i32 af, i32 type, i32 proto, void *info,
                              u32 group, u32 flags) {
  ++sockets;
  return &sockets;
}
static u32 mode, socket_error;
static u32 API wsa_error(void) { return socket_error; }
static i32 API nonblock(HANDLE h, i32 cmd, u32 *value) {
  if ((u32)cmd != 0x8004667e || *value > 1)
    ++bad;
  if (fail) {
    socket_error = 10013;
    return -1;
  }
  mode = *value;
  return 0;
}
static HANDLE API accept_socket(HANDLE s, void *addr, i32 *len) {
  ++sockets;
  return &sockets;
}
static i32 API inherit(HANDLE h, u32 mask, u32 flags) { return 1; }
static i32 API release_socket(HANDLE s) {
  socket_error = 10022;
  --sockets;
  return 0;
}
static void *API allocate(void *base, u64 n, u32 type, u32 protect) {
  if (n > sizeof storage)
    return 0;
  return storage;
}
static i32 API release(void *ptr, u64 size, u32 mode) {
  if (ptr != storage)
    ++bad;
  ++freed;
  return 1;
}
static u32 API no_attrs(const wchar *path) { return 0xffffffffu; }
static HANDLE API no_path(const wchar *path, u32 access, u32 share,
                          void *security, u32 mode, u32 flags,
                          HANDLE template_handle) {
  return INVALID_HANDLE;
}
#define SYS(n, ...) call_locked(iat, &state, n, &(struct args){{__VA_ARGS__}})
#define CHECK(x)                                                               \
  do {                                                                         \
    if (!(x))                                                                  \
      return __LINE__;                                                         \
  } while (0)
int main(void) {
  iat[SLOT_CreatePipe] = pipe_handles;
  iat[SLOT_GetCurrentProcess] = process;
  iat[SLOT_GetCurrentProcessId] = pid;
  iat[SLOT_DuplicateHandle] = duplicate;
  iat[SLOT_CloseHandle] = close_handle;
  iat[SLOT_GetLastError] = last_error;
  iat[SLOT_VirtualAlloc] = allocate;
  iat[SLOT_VirtualFree] = release;
  iat[SLOT_GetFileAttributesW] = no_attrs;
  iat[SLOT_CreateFileW] = no_path;
  state.net[N_WSADuplicateSocketW] = duplicate_socket;
  state.net[N_WSASocketW] = make_socket;
  state.net[N_closesocket] = release_socket;
  state.net[N_accept] = accept_socket;
  state.net[N_SetHandleInformation] = inherit;
  state.net[N_ioctlsocket] = nonblock;
  state.net[N_WSAGetLastError] = wsa_error;
  for (int i = 0; i < 3; i++)
    state.fds[i].kind = K_NULL;
  CHECK(new_fd(&state, &state, K_FILE, O_RDWR) == 3);
  CHECK(SYS(72, 3, 1030, 100) == 100);
  CHECK(SYS(72, 3, 0, 100) == 101);
  CHECK(SYS(72, 3, 0, -1) == -EINVAL && SYS(72, 3, 0, MAX_FDS) == -EINVAL);
  CHECK(SYS(72, 3, 0, MAX_FDS - 1) == MAX_FDS - 1);
  CHECK(SYS(72, 3, 0, MAX_FDS - 1) == -EMFILE && copies == 3);
  CHECK(SYS(72, 100, 1) == 1 && SYS(72, 101, 1) == 0);
  CHECK(SYS(72, 100, 2, 0) == 0 && SYS(72, 100, 1) == 0);
  CHECK(SYS(33, 3, 3) == 3 && SYS(292, 3, 3, 0) == -EINVAL);
  CHECK(SYS(292, 3, 4, 1) == -EINVAL && SYS(33, 3, -1) == -EBADF &&
        copies == 3);
  CHECK(SYS(292, 3, 0, 0x80000) == 0 && SYS(72, 0, 1) == 1);
  CHECK(SYS(3, 0) == 0 && closed == 1);
  CHECK(SYS(33, 1, 0) == 0 && copies == 4);
  fail = 1;
  CHECK(SYS(33, 3, 0) == -EACCES && state.fds[0].kind == K_NULL && closed == 1);
  fail = 0;
  CHECK(SYS(2, (i64) "/etc/hosts", O_CLOEXEC) == 4 && SYS(32, 4) == 5);
  CHECK(SYS(72, 4, 1) == 1 && SYS(72, 5, 1) == 0);
  char buf[8] = {0};
  CHECK(SYS(0, 4, (i64)buf, 4) == 4 && same_text(buf, "\n127"));
  CHECK(SYS(17, 5, (i64)buf, 4, 0) == 4 && same_text(buf, "\n127"));
  CHECK(SYS(0, 5, (i64)buf, 4) == 4 && same_text(buf, ".0.0"));
  CHECK(SYS(33, 5, 4) == 4 && SYS(3, 5) == 0 && !freed);
  CHECK(SYS(0, 4, (i64)buf, 4) == 4 && same_text(buf, ".1 l"));
  CHECK(SYS(3, 4) == 0 && freed == 1);
  CHECK(new_fd(&state, &state, K_SOCKET, O_RDWR) == 4);
  sockets = 1;
  state.fds[4].datagrams = 1;
  CHECK(SYS(33, 4, 100) == 100 && sockets == 2 && closed == 2);
  CHECK(state.fds[100].kind == K_SOCKET && state.fds[100].datagrams == 1);
  CHECK(SYS(72, 100, 4, O_NONBLOCK) == 0 && mode == 1);
  CHECK(SYS(72, 4, 3) == (O_RDWR | O_NONBLOCK));
  u32 on = 0;
  fail = 1;
  CHECK(SYS(16, 4, 0x5421, (i64)&on) == -EACCES && mode == 1);
  CHECK(SYS(72, 100, 4, 0) == -EACCES &&
        SYS(72, 100, 3) == (O_RDWR | O_NONBLOCK));
  CHECK(SYS(41, 2, 1 | SOCK_NONBLOCK, 0) == -EACCES && sockets == 2);
  i64 args[6] = {4, 0, 0, SOCK_NONBLOCK};
  CHECK(socket_call(iat, &state, 288, args, &state.fds[4]) == -EACCES &&
        sockets == 2);
  fail = 0;
  CHECK(SYS(16, 4, 0x5421, (i64)&on) == 0 && mode == 0 &&
        SYS(72, 100, 3) == O_RDWR);
  CHECK(SYS(32, 100) == 5 && SYS(3, 4) == 0);
  CHECK(new_fd(&state, &state, K_SOCKET, O_RDWR) == 4);
  ++sockets;
  CHECK(SYS(72, 5, 4, O_NONBLOCK) == 0 &&
        SYS(72, 100, 3) == (O_RDWR | O_NONBLOCK));
  CHECK(SYS(72, 4, 3) == O_RDWR && SYS(3, 5) == 0);
  CHECK(SYS(3, 4) == 0 && SYS(3, 100) == 0 && !sockets && !bad);
  i32 ends[2];
  CHECK(SYS(293, (i64)ends, O_CLOEXEC) == 0);
  CHECK(SYS(72, ends[0], 1) == 1 && SYS(72, ends[1], 1) == 1);
  for (int i = 0; i < MAX_FDS; i++)
    state.fds[i].kind = K_NULL;
  CHECK(SYS(22, (i64)ends) == -EMFILE && closed == 4);
  state.fds[0].kind = K_FREE;
  CHECK(SYS(22, (i64)ends) == -EMFILE && closed == 6 &&
        state.fds[0].kind == K_FREE);
  return 0;
}
