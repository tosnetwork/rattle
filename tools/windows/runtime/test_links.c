// Copyright 2026 TOS Network
// Run in an empty temporary directory on native Windows.
#define memset runtime_memset
#define memcpy runtime_memcpy
#include "emu.c"

extern int printf(const char *, ...);
__declspec(dllimport) HANDLE API LoadLibraryA(const char *);
__declspec(dllimport) void *API GetProcAddress(HANDLE, const char *);
__declspec(dllimport) i32 API GetProcessHandleCount(HANDLE, u32 *);
__declspec(dllimport) HANDLE API GetCurrentProcess(void);
void window_procedure_entry(void) {}

static struct state state;
static void *iat[256];
static u64 cell[2];
#define REQUEST(nr, ...) emulate(nr, &(struct args){{__VA_ARGS__}}, iat, cell)
#define EXPECT(want, call)                                                     \
  do {                                                                         \
    i64 result = (call);                                                       \
    if (result != (want)) {                                                    \
      printf("line %d result %lld expected %lld\n", __LINE__, result,          \
             (i64)(want));                                                     \
      return 1;                                                                \
    }                                                                          \
  } while (0)

static int long_paths(void) {
  char name[101], path[4096], initial[4096];
  for (int i = 0; i < 100; i++)
    name[i] = 'd';
  name[100] = 0;
  i64 length = REQUEST(79, (i64)initial, sizeof initial);
  if (length <= 0 || length > 3600)
    return 4;
  for (int depth = 1; depth <= 4; ++depth) {
    printf("depth %d expected path bytes %lld\n", depth, length + 101 * depth);
    EXPECT(0, REQUEST(83, (i64)name));
    EXPECT(0, REQUEST(80, (i64)name));
    EXPECT(length + 101 * depth, REQUEST(79, (i64)path, sizeof path));
    for (int i = 0; i < length - 1; ++i)
      EXPECT(initial[i], path[i]);
    for (int i = 0; i < depth * 101; ++i)
      EXPECT(i % 101 ? 'd' : '/', path[length - 1 + i]);
  }
  EXPECT(3, REQUEST(2, (i64) "leaf", O_CREAT | O_WRONLY));
  EXPECT(0, REQUEST(3, 3));
  EXPECT(3, REQUEST(2, (i64) ".", O_DIRECTORY));
  if (REQUEST(217, 3, (i64)path, sizeof path) <= 0)
    return 5;
  EXPECT(0, REQUEST(3, 3));
  EXPECT(0, REQUEST(87, (i64) "leaf"));
  for (int depth = 4; depth; --depth) {
    EXPECT(0, REQUEST(80, (i64) ".."));
    EXPECT(0, REQUEST(84, (i64)name));
  }
  EXPECT(length, REQUEST(79, (i64)path, sizeof path));
  return 0;
}

int main(int argc, char **argv) {
  (void)argv;
  HANDLE kernel = LoadLibraryA("kernel32.dll");
  if (!kernel)
    return 2;
#define IMPORT(name)                                                           \
  iat[SLOT_##name] = GetProcAddress(kernel, #name);                            \
  if (!iat[SLOT_##name])                                                       \
  return 3
  IMPORT(LoadLibraryA);
  IMPORT(GetProcAddress);
  IMPORT(AcquireSRWLockExclusive);
  IMPORT(ReleaseSRWLockExclusive);
  IMPORT(GetLastError);
  IMPORT(MultiByteToWideChar);
  IMPORT(WideCharToMultiByte);
  IMPORT(CreateFileW);
  IMPORT(CloseHandle);
  IMPORT(GetFileAttributesW);
  IMPORT(GetFileType);
  IMPORT(GetFileInformationByHandle);
  IMPORT(GetFileInformationByHandleEx);
  IMPORT(DeleteFileW);
  IMPORT(CreateDirectoryW);
  IMPORT(GetCurrentDirectoryW);
  IMPORT(SetCurrentDirectoryW);
  IMPORT(RemoveDirectoryW);
  IMPORT(VirtualAlloc);
  IMPORT(VirtualFree);
  IMPORT(MoveFileExW);
  cell[0] = (u64)&state;
  char buf[4096];
  /* Leave standard descriptors occupied so the runtime closes the test file. */
  for (int i = 0; i < 3; ++i)
    state.fds[i].kind = K_NULL;
  if (argc == 2)
    return long_paths();
  EXPECT(3, REQUEST(2, (i64) "clock", O_CREAT | O_WRONLY));
  i64 times[4] = {-6, 999999750, 2000000000, 999999999};
  EXPECT(0, REQUEST(280, 3, (i64) "", (i64)times, AT_EMPTY_PATH));
  EXPECT(0, REQUEST(5, 3, (i64)buf));
  EXPECT(-6, (i64)rd64((u8 *)buf + 72));
  EXPECT(999999700, rd64((u8 *)buf + 80));
  EXPECT(2000000000, rd64((u8 *)buf + 88));
  EXPECT(999999900, rd64((u8 *)buf + 96));
  EXPECT(0, REQUEST(3, 3));
  EXPECT(0, REQUEST(87, (i64) "clock"));
  /* Reusing the original pathname must not redirect DirEntry metadata. */
  EXPECT(0, REQUEST(83, (i64) "logs"));
  EXPECT(3, REQUEST(2, (i64) "logs/today", O_CREAT | O_WRONLY));
  EXPECT(0, REQUEST(3, 3));
  EXPECT(0, REQUEST(88, (i64) "today", (i64) "logs/link"));
  EXPECT(3, REQUEST(2, (i64) "logs", O_DIRECTORY));
  EXPECT(0, REQUEST(82, (i64) "logs", (i64) "old"));
  EXPECT(0, REQUEST(83, (i64) "logs"));
  EXPECT(0, REQUEST(262, 3, (i64) "today", (i64)buf, 0x100));
  EXPECT(-ENOENT, REQUEST(262, 3, (i64) "absent", (i64)buf, 0x100));
  EXPECT(0, REQUEST(262, 3, (i64) "link", (i64)buf, 0x100));
  EXPECT(0120000, rd32((u8 *)buf + 24) & 0170000);
  EXPECT(0, REQUEST(262, 3, (i64) "link", (i64)buf, 0));
  EXPECT(0100000, rd32((u8 *)buf + 24) & 0170000);
  EXPECT(0, REQUEST(3, 3));
  EXPECT(0, REQUEST(87, (i64) "old/link"));
  EXPECT(0, REQUEST(87, (i64) "old/today"));
  EXPECT(0, REQUEST(84, (i64) "old"));
  EXPECT(0, REQUEST(84, (i64) "logs"));
  /* Synthetic records exercise the counted-name boundaries independently
   * of the filesystem. No malformed record may write to the destination. */
  u8 *raw = (u8 *)state.path_b;
  zero(raw, sizeof state.path_b);
  buf[0] = '!';
  EXPECT(-EIO, link_target(iat, &state, 7, buf, 1));
  EXPECT(-EINVAL, link_target(iat, &state, 24, buf, 1));
  wr32(raw, 0xa000000c);
  wr32(raw + 4, 16);
  wr32(raw + 16, 1);
  EXPECT(-EIO, link_target(iat, &state, 23, buf, 1));
  wr16(raw + 8, 1);
  wr16(raw + 10, 2);
  EXPECT(-EIO, link_target(iat, &state, 24, buf, 1));
  wr16(raw + 8, 4);
  EXPECT(-EIO, link_target(iat, &state, 24, buf, 1));
  wr16(raw + 8, 2);
  EXPECT(-EIO, link_target(iat, &state, 24, buf, 1));
  if (buf[0] != '!')
    return 9;
  wr16(raw + 22, 'x');
  EXPECT(1, link_target(iat, &state, 24, buf, 1));
  if (buf[0] != 'x')
    return 10;
  /* External links can exceed std's final 4096-byte buffer. */
  wr16(raw + 8, 0);
  for (int i = 0; i < 1500; ++i)
    wr16(raw + 20 + 2 * i, 0x4e00);
  wr32(raw + 4, 3012);
  wr16(raw + 10, 3000);
  buf[0] = '!';
  EXPECT(-ENAMETOOLONG, link_target(iat, &state, 3020, buf, 256));
  EXPECT(-ENAMETOOLONG, link_target(iat, &state, 3020, buf, sizeof buf));
  if (buf[0] != '!')
    return 14;
  wr32(raw + 4, 2742);
  wr16(raw + 10, 2730);
  EXPECT(4095, link_target(iat, &state, 2750, 0, 0));
  EXPECT(256, link_target(iat, &state, 2750, buf, 256));
  char target[1024];
  for (int i = 0; i < 1023; i++)
    target[i] = 't';
  target[1023] = 0;
  EXPECT(0, REQUEST(83, (i64) "sub"));
  EXPECT(0, REQUEST(83, (i64) "data"));
  EXPECT(0, REQUEST(88, (i64) "../data", (i64) "sub/link"));
  EXPECT(-EEXIST, REQUEST(88, (i64) "../data", (i64) "sub/link"));
  EXPECT(7, REQUEST(89, (i64) "sub/link", (i64)buf, sizeof buf));
  buf[7] = 0;
  if (!same_text(buf, "../data"))
    return 4;
  EXPECT(0, REQUEST(83, (i64) "sub/link/child"));
  EXPECT(0, REQUEST(84, (i64) "data/child"));
  EXPECT(0, REQUEST(87, (i64) "sub/link"));
  EXPECT(0, REQUEST(88, (i64) "../data/", (i64) "sub/trailing"));
  EXPECT(8, REQUEST(89, (i64) "sub/trailing", (i64)buf, sizeof buf));
  buf[8] = 0;
  if (!same_text(buf, "../data/"))
    return 15;
  EXPECT(0, REQUEST(83, (i64) "sub/trailing/child"));
  EXPECT(0, REQUEST(84, (i64) "data/child"));
  EXPECT(0, REQUEST(87, (i64) "sub/trailing"));
  EXPECT(0, REQUEST(84, (i64) "data"));
  EXPECT(0, REQUEST(84, (i64) "sub"));
  EXPECT(0, REQUEST(266, (i64)target, AT_FDCWD, (i64) "broken"));
  buf[255] = '!';
  EXPECT(255, REQUEST(267, AT_FDCWD, (i64) "broken", (i64)buf, 255));
  if (buf[255] != '!')
    return 5;
  EXPECT(1023, REQUEST(89, (i64) "broken", (i64)buf, sizeof buf));
  buf[1023] = 0;
  if (!same_text(buf, target))
    return 6;
  EXPECT(-EINVAL, REQUEST(89, (i64) "broken", (i64)buf, 0));
  EXPECT(0, REQUEST(87, (i64) "broken"));
  EXPECT(-ENOENT, REQUEST(89, (i64) "broken", (i64)buf, sizeof buf));
  EXPECT(0, REQUEST(88, (i64) "a/\xc3\xa9", (i64) "unicode"));
  buf[3] = '!';
  EXPECT(3, REQUEST(89, (i64) "unicode", (i64)buf, 3));
  if ((u8)buf[2] != 0xc3 || buf[3] != '!')
    return 11;
  EXPECT(4, REQUEST(89, (i64) "unicode", (i64)buf, sizeof buf));
  buf[4] = 0;
  if (!same_text(buf, "a/\xc3\xa9"))
    return 7;
  u32 before, after;
  if (!GetProcessHandleCount(GetCurrentProcess(), &before))
    return 12;
  for (int i = 0; i < 512; i++) {
    EXPECT(4, REQUEST(89, (i64) "unicode", (i64)buf, sizeof buf));
    EXPECT(-ENOENT, REQUEST(89, (i64) "absent", (i64)buf, sizeof buf));
  }
  if (!GetProcessHandleCount(GetCurrentProcess(), &after) || after > before)
    return 13;
  EXPECT(0, REQUEST(87, (i64) "unicode"));
  HANDLE h = CALL(fn_CreateFileW, CreateFileW)((const wchar *)L"file",
                                               GENERIC_WRITE, 7, 0, 1, 0, 0);
  if (h == INVALID_HANDLE)
    return 8;
  CALL(fn_CloseHandle, CloseHandle)(h);
  EXPECT(-EINVAL, REQUEST(89, (i64) "file", (i64)buf, sizeof buf));
  EXPECT(0, REQUEST(265, AT_FDCWD, (i64) "file", AT_FDCWD, (i64) "same", 0));
  EXPECT(-EEXIST, REQUEST(86, (i64) "file", (i64) "same"));
  EXPECT(0, REQUEST(87, (i64) "same"));
  EXPECT(0, REQUEST(87, (i64) "file"));
  printf("Windows link operations passed\n");
  return 0;
}
