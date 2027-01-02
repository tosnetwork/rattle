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

int main(int argc, char **argv) {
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
  IMPORT(AcquireSRWLockShared);
  IMPORT(ReleaseSRWLockShared);
  IMPORT(GetLastError);
  IMPORT(GetCurrentDirectoryW);
  IMPORT(SetCurrentDirectoryW);
  IMPORT(MultiByteToWideChar);
  IMPORT(WideCharToMultiByte);
  IMPORT(CreateFileW);
  IMPORT(CloseHandle);
  IMPORT(FlushFileBuffers);
  IMPORT(WriteFile);
  IMPORT(ReadFile);
  IMPORT(SetFilePointerEx);
  IMPORT(SetEndOfFile);
  IMPORT(DuplicateHandle);
  IMPORT(GetCurrentProcess);
  IMPORT(GetFileAttributesW);
  IMPORT(GetFileType);
  IMPORT(GetFileInformationByHandle);
  IMPORT(GetFileInformationByHandleEx);
  IMPORT(DeleteFileW);
  IMPORT(CreateDirectoryW);
  IMPORT(RemoveDirectoryW);
  IMPORT(VirtualAlloc);
  IMPORT(VirtualFree);
  IMPORT(MoveFileExW);
  /* Adapt vromanov ac1b43c499 test/faults.h:219-228. Python passes
   * inherited NUL handles as stdin and stdout to this child. */
  if (argc == 2 && same_text(argv[1], "nul")) {
    IMPORT(GetStdHandle);
    IMPORT(GetConsoleMode);
    IMPORT(SetConsoleCP);
    IMPORT(SetConsoleOutputCP);
    u8 data[16] = {0}, info[144] = {0}, ready[8] = {0, 0, 0, 0, 1};
    struct iovec vector = {data, sizeof data};
    EXPECT(0, REQUEST(0, 0, (i64)data, sizeof data));
    EXPECT(0, REQUEST(19, 0, (i64)&vector, 1));
    EXPECT(0, REQUEST(327, 0, (i64)&vector, 1, -1));
    EXPECT(-ENOTTY, REQUEST(16, 0, 0x5401));
    EXPECT(0, REQUEST(5, 0, (i64)info));
    EXPECT(0020000, rd32(info + 24) & 0170000);
    EXPECT(0, REQUEST(8, 0, 0, 0));
    EXPECT(1, REQUEST(7, (i64)ready, 1, 0));
    EXPECT(1, ready[6]);
    EXPECT(3, REQUEST(32, 0));
    EXPECT(0, REQUEST(72, 3, 4, O_NONBLOCK));
    EXPECT(O_NONBLOCK, REQUEST(72, 0, 3));
    EXPECT(0, REQUEST(0, 3, (i64)data, sizeof data));
    EXPECT(0, REQUEST(8, 3, 0, 0));
    EXPECT(-EBADF, REQUEST(1, 3, (i64)data, 0));
    EXPECT(0, REQUEST(3, 3));
    EXPECT(16, REQUEST(1, 1, (i64)data, sizeof data));
    EXPECT(16, REQUEST(20, 1, (i64)&vector, 1));
    return 0;
  }
  cell[0] = (u64)&state;
  char buf[4096];
  /* Leave standard descriptors occupied so the runtime closes the test file. */
  for (int i = 0; i < 3; ++i)
    state.fds[i].kind = K_NULL;
  if (argc == 2) {
    EXPECT(3, REQUEST(2, (i64) "race", O_WRONLY | O_APPEND));
    for (u32 i = 0; i < 5000; i++) {
      u32 record = ((u32)argv[1][0] << 24) | i;
      EXPECT(4, REQUEST(1, 3, (i64)&record, sizeof record));
    }
    EXPECT(0, REQUEST(3, 3));
    return 0;
  }
  /* Adapt vromanov ac1b43c499 test/faults.h:447-450. The workflow
   * starts links.exe from a different current directory. */
  char prefix[5] = {0, 0, 0, 0, '!'};
  i64 self_size = REQUEST(89, (i64) "/proc/self/exe", (i64)buf, sizeof buf);
  if (self_size < 11 || self_size >= (i64)sizeof buf)
    return 44;
  buf[self_size] = 0;
  if (!same_text(buf + self_size - 10, "/links.exe"))
    return 45;
  EXPECT(4, REQUEST(267, -77, (i64) "/proc/self/exe", (i64)prefix, 4));
  EXPECT('!', prefix[4]);
  for (int i = 0; i < 4; i++)
    EXPECT(buf[i], prefix[i]);
  EXPECT(-EINVAL, REQUEST(89, (i64) "/proc/self/exe", (i64)prefix, 0));
  EXPECT(3, REQUEST(2, (i64)buf, 0));
  EXPECT(2, REQUEST(0, 3, (i64)prefix, 2));
  EXPECT('M', prefix[0]);
  EXPECT('Z', prefix[1]);
  EXPECT(0, REQUEST(3, 3));
  printf(
      "current_exe reopened the running Windows PE from another directory\n");
  /* Check real UTF-16 conversion without contacting a network share. */
  const wchar network[] = {92, 92, 's', 92, 'd', 92, 0x732b, 0};
  const wchar other_base[] = {'Z', ':', 92, 'a', 0};
  EXPECT(13, linux_path(iat, network, buf, sizeof buf));
  if (!same_text(buf, "/unc:/s/d/猫"))
    return 46;
  EXPECT(7, win_path(iat, &state, buf, other_base, state.path_a));
  for (u32 i = 0; i < 8; i++)
    EXPECT(network[i], state.path_a[i]);
  printf("UNC root and UTF-8 path round trip passed\n");
  /* Adapt vromanov ac1b43c499 test/faults.h:453-464. Only this process
   * sees the temporary directory under the workflow's scratch folder. */
  typedef i32(API * set_env)(const wchar *, const wchar *);
  set_env set = (set_env)GetProcAddress(kernel, "SetEnvironmentVariableW");
  static wchar tmp[PATH_UNITS];
  const wchar key[] = {'T', 'M', 'P', 0};
  u32 length =
      CALL(fn_GetCurrentDirectoryW, GetCurrentDirectoryW)(PATH_UNITS, tmp);
  if (!set || !length || length > PATH_UNITS - 3)
    return 40;
  tmp[length++] = 92;
  tmp[length++] = 't';
  tmp[length] = 0;
  EXPECT(0, REQUEST(83, (i64) "t"));
  if (!set(key, tmp))
    return 41;
  EXPECT(3, REQUEST(2, (i64) "/tmp/made", O_CREAT | O_EXCL | O_WRONLY));
  EXPECT(5, REQUEST(1, 3, (i64) "there", 5));
  EXPECT(0, REQUEST(3, 3));
  EXPECT(3, REQUEST(2, (i64) "t/made", 0));
  EXPECT(5, REQUEST(0, 3, (i64)buf, 5));
  buf[5] = 0;
  if (!same_text(buf, "there"))
    return 42;
  EXPECT(0, REQUEST(3, 3));
  EXPECT(3, REQUEST(2, (i64) "/tmp", O_DIRECTORY));
  EXPECT(4, REQUEST(257, 3, (i64) "made", 0));
  EXPECT(0, REQUEST(3, 4));
  EXPECT(0, REQUEST(3, 3));
  EXPECT(0, REQUEST(82, (i64) "/tmp/made", (i64) "/tmp/moved"));
  EXPECT(0, REQUEST(87, (i64) "t/moved"));
  EXPECT(0, REQUEST(84, (i64) "t"));
  if (!set(key, 0))
    return 43;
  printf("Windows temporary directory mapping and relative open passed\n");
  /* Adapt vromanov ac1b43c499 test/faults.h:82-131. */
  const char *literal_names[] = {"keep", "keep.", "keep ", "..."};
  for (int i = 0; i < 4; i++) {
    EXPECT(3, REQUEST(2, (i64)literal_names[i], O_CREAT | O_EXCL | O_RDWR));
    EXPECT(1, REQUEST(1, 3, (i64) & "abcd"[i], 1));
    EXPECT(0, REQUEST(3, 3));
  }
  for (int i = 3; i >= 0; i--) {
    EXPECT(3, REQUEST(2, (i64)literal_names[i], 0));
    EXPECT(1, REQUEST(0, 3, (i64)buf, 1));
    EXPECT('a' + i, buf[0]);
    EXPECT(0, REQUEST(3, 3));
    EXPECT(0, REQUEST(87, (i64)literal_names[i]));
    if (i == 1)
      EXPECT(-ENOENT, REQUEST(87, (i64) "keep."));
  }
  EXPECT(0, REQUEST(83, (i64) "dot."));
  EXPECT(0, REQUEST(83, (i64) "dot"));
  EXPECT(-EINVAL, REQUEST(80, (i64) "dot."));
  EXPECT(3, REQUEST(2, (i64) "dot.", O_DIRECTORY));
  EXPECT(4, REQUEST(257, 3, (i64) "sub/../child ", O_CREAT | O_EXCL | O_RDWR));
  EXPECT(0, REQUEST(3, 4));
  EXPECT(0, REQUEST(3, 3));
  EXPECT(-ENOENT, REQUEST(21, (i64) "dot/child", 0));
  EXPECT(0, REQUEST(82, (i64) "dot./child ", (i64) "dot./moved."));
  EXPECT(0, REQUEST(87, (i64) "dot./moved."));
  EXPECT(0, REQUEST(84, (i64) "dot."));
  EXPECT(0, REQUEST(84, (i64) "dot"));
  char deep[304];
  for (int i = 0; i < 302; i++)
    deep[i] = (i == 100 || i == 201) ? '/' : 'q';
  deep[302] = 0;
  deep[100] = 0;
  EXPECT(0, REQUEST(83, (i64)deep));
  deep[100] = '/';
  deep[201] = 0;
  EXPECT(0, REQUEST(83, (i64)deep));
  deep[201] = '/';
  EXPECT(3, REQUEST(2, (i64)deep, O_CREAT | O_EXCL | O_RDWR));
  EXPECT(1, REQUEST(1, 3, (i64) "x", 1));
  EXPECT(0, REQUEST(3, 3));
  EXPECT(0, REQUEST(4, (i64)deep, (i64)buf));
  EXPECT(0, REQUEST(87, (i64)deep));
  deep[201] = 0;
  EXPECT(0, REQUEST(84, (i64)deep));
  deep[100] = 0;
  EXPECT(0, REQUEST(84, (i64)deep));
  printf("Windows exact names and long path passed\n");
  /* Adapt vromanov ac1b43c499 test/faults.h:133-143. */
  const char *devices[] = {"nul", "con", "COM1", "Prn", "aUx", "LPT1"};
  for (int i = 0; i < 6; i++) {
    EXPECT(-EACCES, REQUEST(2, (i64)devices[i], O_CREAT | O_TRUNC | O_WRONLY));
    EXPECT(-EACCES, REQUEST(21, (i64)devices[i], 0));
  }
  const char *ordinary_names[] = {"config",    "nulls",     "com",
                                  "clockwork", "auxiliary", "lptfile"};
  for (int i = 0; i < 6; i++) {
    EXPECT(3, REQUEST(2, (i64)ordinary_names[i], O_CREAT | O_EXCL | O_WRONLY));
    EXPECT(1, REQUEST(1, 3, (i64) "x", 1));
    EXPECT(0, REQUEST(3, 3));
    EXPECT(0, REQUEST(87, (i64)ordinary_names[i]));
  }
  printf("Windows reserved names and ordinary prefixes passed\n");
  /* Adapt vromanov ac1b43c499 test/faults.h:469-485. */
  const wchar high_name[] = {'a', 0xd800, 'z', 0};
  HANDLE half_file = CALL(fn_CreateFileW, CreateFileW)(
      high_name, GENERIC_WRITE, FILE_SHARE_ALL, 0, 1, 0x80, 0);
  if (half_file == INVALID_HANDLE)
    return 44;
  u32 half_written = 0;
  EXPECT(1,
         CALL(fn_WriteFile, WriteFile)(half_file, "half", 4, &half_written, 0));
  EXPECT(4, half_written);
  EXPECT(1, CALL(fn_CloseHandle, CloseHandle)(half_file));
  EXPECT(3, REQUEST(2, (i64) ".", O_DIRECTORY));
  i64 listed = REQUEST(217, 3, (i64)buf, sizeof buf);
  int found_half = 0;
  for (i64 pos = 0; pos < listed;) {
    if (listed - pos < 20)
      return 45;
    u32 len = rd32((u8 *)buf + pos + 16) & 65535;
    if (len < 20 || len > listed - pos || buf[pos + len - 1])
      return 46;
    char *entry = buf + pos + 19;
    if (same_text(entry, "a\xed\xa0\x80z")) {
      EXPECT(4, REQUEST(257, 3, (i64)entry, 0));
      char contents[5] = {0};
      EXPECT(4, REQUEST(0, 4, (i64)contents, 4));
      if (!same_text(contents, "half"))
        return 47;
      EXPECT(0, REQUEST(3, 4));
      found_half++;
    }
    pos += len;
  }
  EXPECT(1, found_half);
  EXPECT(0, REQUEST(3, 3));
  EXPECT(0, REQUEST(87, (i64) "a\xed\xa0\x80z"));
  const wchar low_name[] = {'b', 0xdc00, 0},
              pair_name[] = {'p', 0xd834, 0xdd1e, 0};
  const wchar *wide_names[] = {low_name, pair_name};
  const char *names[] = {"b\xed\xb0\x80", "p\xf0\x9d\x84\x9e"};
  for (int i = 0; i < 2; i++) {
    EXPECT(3, REQUEST(2, (i64)names[i], O_CREAT | O_WRONLY | O_EXCL));
    EXPECT(0, REQUEST(3, 3));
    if (CALL(fn_GetFileAttributesW, GetFileAttributesW)(wide_names[i]) ==
        0xffffffffu)
      return 48;
    EXPECT(0, REQUEST(87, (i64)names[i]));
  }
  const char *invalid_names[] = {"q\xed\xa0\xb4\xed\xb4\x9e", "q\xc0\xaf",
                                 "q\xff"};
  for (int i = 0; i < 3; i++)
    EXPECT(-EINVAL, REQUEST(2, (i64)invalid_names[i], O_CREAT | O_WRONLY));
  printf("Windows filename units round trip passed\n");
  /* Adapt vromanov ac1b43c499 test/faults.h:427-439. */
  EXPECT(3, REQUEST(2, (i64) "ordinary", O_CREAT | O_WRONLY | O_EXCL));
  EXPECT(0, REQUEST(3, 3));
  EXPECT(-ENOTDIR, REQUEST(2, (i64) "ordinary/x", 0));
  EXPECT(-ENOTDIR,
         REQUEST(2, (i64) "ordinary/x", O_CREAT | O_TRUNC | O_WRONLY));
  EXPECT(-ENOTDIR, REQUEST(2, (i64) "ordinary/x", O_DIRECTORY));
  EXPECT(-ENOTDIR, REQUEST(4, (i64) "ordinary/x", (i64)buf));
  EXPECT(-ENOTDIR, REQUEST(83, (i64) "ordinary/x/y"));
  EXPECT(-ENOTDIR, REQUEST(87, (i64) "ordinary/x"));
  EXPECT(-ENOTDIR, REQUEST(82, (i64) "ordinary", (i64) "ordinary/x"));
  EXPECT(-ENOTDIR, REQUEST(82, (i64) "ordinary/x", (i64) "moved"));
  EXPECT(-ENOTDIR, REQUEST(21, (i64) "ordinary/x", 0));
  EXPECT(-ENOENT, REQUEST(2, (i64) "missing/x", 0));
  EXPECT(-ENOENT, REQUEST(82, (i64) "missing/x", (i64) "moved"));
  EXPECT(0, REQUEST(88, (i64) "ordinary", (i64) "parent-link"));
  EXPECT(-ENOTDIR, REQUEST(21, (i64) "parent-link/x", 0));
  EXPECT(0, REQUEST(87, (i64) "ordinary"));
  EXPECT(-ENOENT, REQUEST(21, (i64) "parent-link/x", 0));
  EXPECT(-ENOENT, REQUEST(2, (i64) "parent-link/x", 0));
  EXPECT(0, REQUEST(87, (i64) "parent-link"));
  EXPECT(0, REQUEST(21, (i64) "/dev/null", 6));
  EXPECT(-EACCES, REQUEST(269, AT_FDCWD, (i64) "/dev/null", 1));
  EXPECT(0, REQUEST(439, AT_FDCWD, (i64) "/dev/null", 0, 0));
  EXPECT(-EINVAL, REQUEST(21, (i64) "/dev/null", 8));
  printf(
      "intermediate file, missing directory and null access checks passed\n");
  /* Adapt vromanov/rattle-windows ac1b43c499 test/faults.h:359-380.
   * A second name must keep its data and read-only attribute. */
  EXPECT(3, REQUEST(2, (i64) "readonly", O_CREAT | O_WRONLY));
  EXPECT(1, REQUEST(1, 3, (i64) "q", 1));
  EXPECT(0, REQUEST(3, 3));
  EXPECT(0, REQUEST(86, (i64) "readonly", (i64) "other-name"));
  EXPECT(0, REQUEST(90, (i64) "readonly", 0444));
  EXPECT(-EACCES, REQUEST(2, (i64) "readonly", O_WRONLY | O_TRUNC));
  EXPECT(-EACCES, REQUEST(2, (i64) "readonly", O_TRUNC));
  EXPECT(0, REQUEST(263, AT_FDCWD, (i64) "readonly", 0));
  EXPECT(-ENOENT, REQUEST(2, (i64) "readonly", 0));
  EXPECT(-EACCES, REQUEST(2, (i64) "other-name", O_WRONLY));
  EXPECT(3, REQUEST(2, (i64) "other-name", 0));
  EXPECT(1, REQUEST(0, 3, (i64)buf, 1));
  EXPECT('q', buf[0]);
  EXPECT(0, REQUEST(3, 3));
  EXPECT(0, REQUEST(87, (i64) "other-name"));
  EXPECT(0, REQUEST(83, (i64) "full"));
  EXPECT(3, REQUEST(2, (i64) "full/child", O_CREAT | O_WRONLY));
  EXPECT(0, REQUEST(3, 3));
  /* Directory chmod is a no-op. Set and read back the actual Windows bit. */
  typedef i32(API * mark_file)(const wchar *, u32);
  mark_file mark = (mark_file)GetProcAddress(kernel, "SetFileAttributesW");
  const wchar full_name[] = {'f', 'u', 'l', 'l', 0};
  if (!mark || !mark(full_name, FILE_ATTRIBUTE_READONLY))
    return 30;
  u32 attrs = CALL(fn_GetFileAttributesW, GetFileAttributesW)(full_name);
  if (attrs == 0xffffffffu || !(attrs & FILE_ATTRIBUTE_READONLY))
    return 31;
  EXPECT(0, REQUEST(88, (i64) "full", (i64) "folder-link"));
  EXPECT(-ELOOP, REQUEST(2, (i64) "folder-link", O_NOFOLLOW | O_TRUNC));
  EXPECT(0, REQUEST(87, (i64) "folder-link"));
  EXPECT(-EISDIR, REQUEST(87, (i64) "full"));
  EXPECT(-ENOTEMPTY, REQUEST(84, (i64) "full"));
  EXPECT(0, REQUEST(87, (i64) "full/child"));
  EXPECT(0, REQUEST(263, AT_FDCWD, (i64) "full", AT_REMOVEDIR));
  printf("read-only unlink, hard link and directory removal passed\n");
  /* Adapt vromanov ac1b43c499 test/rest.h and test/harness.c. */
  EXPECT(3, REQUEST(2, (i64) "over", O_CREAT | O_WRONLY));
  EXPECT(1, REQUEST(1, 3, (i64) "o", 1));
  EXPECT(0, REQUEST(3, 3));
  EXPECT(3, REQUEST(2, (i64) "over", 0));
  EXPECT(4, REQUEST(2, (i64) "new", O_CREAT | O_WRONLY));
  EXPECT(1, REQUEST(1, 4, (i64) "n", 1));
  EXPECT(0, REQUEST(3, 4));
  EXPECT(-EEXIST,
         REQUEST(316, AT_FDCWD, (i64) "new", AT_FDCWD, (i64) "over", 1));
  EXPECT(0, REQUEST(264, AT_FDCWD, (i64) "new", AT_FDCWD, (i64) "over"));
  EXPECT(1, REQUEST(0, 3, (i64)buf, 1));
  EXPECT('o', buf[0]);
  EXPECT(0, REQUEST(3, 3));
  EXPECT(-ENOENT, REQUEST(2, (i64) "new", 0));
  EXPECT(3, REQUEST(2, (i64) "over", 0));
  EXPECT(1, REQUEST(0, 3, (i64)buf, 1));
  EXPECT('n', buf[0]);
  EXPECT(0, REQUEST(3, 3));
  EXPECT(0, REQUEST(90, (i64) "over", 0444));
  EXPECT(3, REQUEST(2, (i64) "again", O_CREAT | O_WRONLY));
  EXPECT(1, REQUEST(1, 3, (i64) "r", 1));
  EXPECT(0, REQUEST(3, 3));
  EXPECT(0, REQUEST(82, (i64) "again", (i64) "over"));
  EXPECT(0, REQUEST(83, (i64) "one"));
  EXPECT(0, REQUEST(83, (i64) "two"));
  EXPECT(0, REQUEST(88, (i64) "two", (i64) "to-two"));
  EXPECT(-ENOTDIR, REQUEST(82, (i64) "one", (i64) "to-two"));
  EXPECT(-EISDIR, REQUEST(82, (i64) "to-two", (i64) "one"));
  EXPECT(3, REQUEST(89, (i64) "to-two", (i64)buf, sizeof buf));
  EXPECT(0, REQUEST(87, (i64) "to-two"));
  EXPECT(-ENOTDIR, REQUEST(82, (i64) "one", (i64) "over"));
  EXPECT(-EISDIR, REQUEST(82, (i64) "over", (i64) "one"));
  EXPECT(3, REQUEST(2, (i64) "over", 0));
  EXPECT(1, REQUEST(0, 3, (i64)buf, 1));
  EXPECT('r', buf[0]);
  EXPECT(0, REQUEST(3, 3));
  EXPECT(0, REQUEST(82, (i64) "over", (i64) "one/child"));
  EXPECT(0, REQUEST(82, (i64) "one", (i64) "two"));
  EXPECT(0, REQUEST(83, (i64) "one"));
  EXPECT(-ENOTEMPTY, REQUEST(82, (i64) "one", (i64) "two"));
  EXPECT(0, REQUEST(82, (i64) "two", (i64) "two"));
  EXPECT(3, REQUEST(2, (i64) "two/child", 0));
  EXPECT(1, REQUEST(0, 3, (i64)buf, 1));
  EXPECT('r', buf[0]);
  EXPECT(0, REQUEST(3, 3));
  EXPECT(0, REQUEST(87, (i64) "two/child"));
  EXPECT(0, REQUEST(84, (i64) "two"));
  EXPECT(0, REQUEST(84, (i64) "one"));
  printf("rename over open file, read-only file and empty directory passed\n");
  /* Adapt vromanov ac1b43c499 test/faults.h. Keep the same file and
   * attributes through O_TRUNC, even for a read-only descriptor. */
  const wchar cut_name[] = {'c', 'u', 't', 0};
  EXPECT(3, REQUEST(2, (i64) "cut", O_CREAT | O_TRUNC | O_EXCL | O_WRONLY));
  EXPECT(1, REQUEST(1, 3, (i64) "q", 1));
  EXPECT(0, REQUEST(3, 3));
  EXPECT(0, REQUEST(86, (i64) "cut", (i64) "alias-cut"));
  EXPECT(0, REQUEST(88, (i64) "cut", (i64) "link-cut"));
  EXPECT(-ELOOP, REQUEST(2, (i64) "link-cut", O_NOFOLLOW | O_TRUNC));
  EXPECT(-EEXIST, REQUEST(2, (i64) "cut", O_CREAT | O_EXCL | O_TRUNC));
  EXPECT(3, REQUEST(2, (i64) "cut", O_PATH | O_TRUNC));
  EXPECT(0, REQUEST(3, 3));
  EXPECT(-EISDIR, REQUEST(2, (i64) ".", O_TRUNC));
  if (!mark(cut_name, 6))
    return 38;
  EXPECT(3, REQUEST(2, (i64) "alias-cut", 0));
  EXPECT(1, REQUEST(0, 3, (i64)buf, 1));
  EXPECT('q', buf[0]);
  EXPECT(4, REQUEST(2, (i64) "cut", O_CREAT | O_TRUNC | O_RDWR));
  EXPECT(0, REQUEST(8, 3, 0, 2));
  EXPECT(1, REQUEST(1, 4, (i64) "z", 1));
  EXPECT(0, REQUEST(3, 4));
  EXPECT(4, REQUEST(2, (i64) "cut", O_TRUNC));
  EXPECT(-EBADF, REQUEST(1, 4, (i64) "x", 1));
  EXPECT(0, REQUEST(0, 4, (i64)buf, 1));
  EXPECT(0, REQUEST(8, 3, 0, 2));
  EXPECT(0, REQUEST(3, 4));
  EXPECT(0, REQUEST(3, 3));
  attrs = CALL(fn_GetFileAttributesW, GetFileAttributesW)(cut_name);
  if (attrs == 0xffffffffu || (attrs & 6) != 6 || !mark(cut_name, 0x80))
    return 39;
  EXPECT(0, REQUEST(87, (i64) "link-cut"));
  EXPECT(0, REQUEST(87, (i64) "alias-cut"));
  EXPECT(0, REQUEST(87, (i64) "cut"));
  printf("hidden and system truncation preserved attributes and identity\n");
  EXPECT(3, REQUEST(2, (i64) "append", O_CREAT | O_RDWR | O_APPEND));
  EXPECT(2, REQUEST(1, 3, (i64) "ab", 2));
  EXPECT(0, REQUEST(8, 3, 0, 0));
  EXPECT(1, REQUEST(1, 3, (i64) "c", 1));
  EXPECT(3, REQUEST(8, 3, 0, 1));
  EXPECT(1, REQUEST(18, 3, (i64) "d", 1, 0));
  EXPECT(3, REQUEST(8, 3, 0, 1));
  EXPECT(4, REQUEST(32, 3));
  EXPECT(0, REQUEST(72, 4, 4, 0));
  EXPECT(0, REQUEST(8, 3, 0, 0));
  EXPECT(1, REQUEST(1, 3, (i64) "x", 1));
  EXPECT(0, REQUEST(72, 3, 4, O_APPEND));
  EXPECT(1, REQUEST(1, 4, (i64) "y", 1));
  EXPECT(0, REQUEST(8, 3, 0, 0));
  EXPECT(5, REQUEST(0, 3, (i64)buf, sizeof buf));
  buf[5] = 0;
  if (!same_text(buf, "xbcdy"))
    return 14;
  EXPECT(0, REQUEST(77, 4, 2));
  EXPECT(2, REQUEST(8, 3, 0, 2));
  EXPECT(0, REQUEST(3, 4));
  EXPECT(0, REQUEST(3, 3));
  EXPECT(3, REQUEST(2, (i64) "append", O_WRONLY | O_APPEND | O_TRUNC));
  EXPECT(0, REQUEST(8, 3, 0, 2));
  EXPECT(0, REQUEST(3, 3));
  EXPECT(0, REQUEST(87, (i64) "append"));
  EXPECT(3, REQUEST(2, (i64) "position", O_CREAT | O_EXCL | O_RDWR));
  EXPECT(3, REQUEST(1, 3, (i64) "abc", 3));
  EXPECT(1, REQUEST(8, 3, 1, 0));
  u8 byte = 'z';
  struct iovec part = {&byte, 1};
  const int positioned[] = {18, 17, 295, 296, 327, 328};
  for (int i = 0; i < 6; i++) {
    int nr = positioned[i];
    i64 data = nr < 19 ? (i64)&byte : (i64)&part;
    EXPECT(-EINVAL, REQUEST(nr, 3, data, 1, -2));
    if (nr < 327)
      EXPECT(-EINVAL, REQUEST(nr, 3, data, 1, -1));
    EXPECT(1, REQUEST(8, 3, 0, 1));
  }
  EXPECT(3, REQUEST(17, 3, (i64)buf, 3, 0));
  buf[3] = 0;
  if (!same_text(buf, "abc"))
    return 50;
  EXPECT(1, REQUEST(327, 3, (i64)&part, 1, -1));
  EXPECT('b', byte);
  EXPECT(1, REQUEST(328, 3, (i64)&part, 1, -1));
  EXPECT(3, REQUEST(8, 3, 0, 1));
  EXPECT(1, REQUEST(17, 3, (i64)&byte, 1, 2));
  EXPECT('b', byte);
  EXPECT(0, REQUEST(3, 3));
  EXPECT(0, REQUEST(87, (i64) "position"));
  printf("Windows positioned offsets and vector cursor passed\n");
  /* Both sync forms must still work through the original handle after
   * renaming the file, including the read-only reopen path. */
  EXPECT(3, REQUEST(2, (i64) "sync", O_CREAT | O_WRONLY));
  EXPECT(1, REQUEST(1, 3, (i64) "x", 1));
  EXPECT(0, REQUEST(74, 3));
  EXPECT(0, REQUEST(75, 3));
  EXPECT(0, REQUEST(3, 3));
  EXPECT(3, REQUEST(2, (i64) "sync", 0));
  EXPECT(0, REQUEST(82, (i64) "sync", (i64) "renamed"));
  EXPECT(0, REQUEST(75, 3));
  EXPECT(0, REQUEST(74, 3));
  EXPECT(0, REQUEST(5, 3, (i64)buf));
  EXPECT(1, rd64((u8 *)buf + 48));
  EXPECT(0, REQUEST(3, 3));
  EXPECT(0, REQUEST(87, (i64) "renamed"));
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
  EXPECT(100, REQUEST(72, 3, 1030, 100));
  EXPECT(1, REQUEST(72, 100, 1));
  EXPECT(4, REQUEST(32, 3));
  EXPECT(0, REQUEST(3, 3));
  EXPECT(3, REQUEST(33, 100, 3));
  EXPECT(0, REQUEST(72, 3, 1));
  EXPECT(0, REQUEST(3, 100));
  EXPECT(5, REQUEST(257, 4, (i64) "today", 0));
  EXPECT(0, REQUEST(3, 5));
  if (REQUEST(217, 4, (i64)buf, sizeof buf) <= 0)
    return 15;
  EXPECT(0, REQUEST(3, 4));
  EXPECT(0, REQUEST(217, 3, (i64)buf, sizeof buf));
  EXPECT(0, REQUEST(82, (i64) "logs", (i64) "old"));
  EXPECT(0, REQUEST(83, (i64) "logs"));
  EXPECT(0, REQUEST(83, (i64) "logs/today"));
  EXPECT(0, REQUEST(262, 3, (i64) "today", (i64)buf, 0x100));
  EXPECT(0100000, rd32((u8 *)buf + 24) & 0170000);
  EXPECT(-ENOENT, REQUEST(262, 3, (i64) "absent", (i64)buf, 0x100));
  EXPECT(0, REQUEST(262, 3, (i64) "link", (i64)buf, 0x100));
  EXPECT(0120000, rd32((u8 *)buf + 24) & 0170000);
  EXPECT(0, REQUEST(262, 3, (i64) "link", (i64)buf, 0));
  EXPECT(0100000, rd32((u8 *)buf + 24) & 0170000);
  EXPECT(0, REQUEST(3, 3));
  EXPECT(0, REQUEST(87, (i64) "old/link"));
  EXPECT(0, REQUEST(87, (i64) "old/today"));
  EXPECT(0, REQUEST(84, (i64) "old"));
  EXPECT(0, REQUEST(84, (i64) "logs/today"));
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
  wr16(raw + 22, 0xd800);
  EXPECT(3, link_target(iat, &state, 24, buf, 3));
  buf[3] = 0;
  if (!same_text(buf, "\xed\xa0\x80"))
    return 49;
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
  EXPECT(0, REQUEST(83, (i64) "dot."));
  EXPECT(0, REQUEST(88, (i64) "../data", (i64) "dot./link"));
  EXPECT(7, REQUEST(89, (i64) "dot./link", (i64)buf, sizeof buf));
  buf[7] = 0;
  if (!same_text(buf, "../data"))
    return 52;
  EXPECT(0, REQUEST(83, (i64) "dot./link/child"));
  EXPECT(0, REQUEST(84, (i64) "data/child"));
  EXPECT(0, REQUEST(87, (i64) "dot./link"));
  EXPECT(0, REQUEST(84, (i64) "dot."));
  EXPECT(0, REQUEST(84, (i64) "data"));
  EXPECT(3, REQUEST(2, (i64) "data", O_CREAT | O_EXCL | O_RDWR));
  EXPECT(0, REQUEST(3, 3));
  EXPECT(0, REQUEST(83, (i64) "data."));
  EXPECT(0, REQUEST(88, (i64) "data.", (i64) "dir-link"));
  EXPECT(5, REQUEST(89, (i64) "dir-link", (i64)buf, sizeof buf));
  buf[5] = 0;
  if (!same_text(buf, "data."))
    return 53;
  EXPECT(0, REQUEST(83, (i64) "dir-link/child"));
  EXPECT(0, REQUEST(84, (i64) "data./child"));
  EXPECT(0, REQUEST(87, (i64) "dir-link"));
  EXPECT(0, REQUEST(84, (i64) "data."));
  EXPECT(0, REQUEST(87, (i64) "data"));
  printf("Windows exact directory symlink probes passed\n");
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
