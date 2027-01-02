// Copyright 2026 Anthropic PBC
// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0

/* Rattle Windows runtime: the Linux system calls that std makes, on top of
 * Win32.
 *
 * Compiled with mingw-w64 into position-independent machine code that follows
 * dispatch.S in the same routine (see build_runtime.py). It has no relocations,
 * no C library and no writable static data: its state is one block that it
 * allocates on the first call and keeps in the runtime's cell.
 *
 * Linux descriptors are indexes into a table of Windows handles. Paths are
 * UTF-8 with '/'; an absolute Linux path "/c/x/y" means "C:\x\y", and "C:/x" or
 * "C:\x" are taken as they are. Paths that Windows gives back (getcwd) are
 * given in the "/c/x" form, so std sees absolute paths. */

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long long u64;
typedef long long i64;
typedef int i32;
typedef u16 wchar;
typedef void *HANDLE;

#define API __attribute__((ms_abi))
#define NOINLINE __attribute__((noinline))

/* ------------------------------------------------------------------ the import
 * table */
/* Offsets come from build_runtime.py through iat.h, as slot numbers. */
#include "iat.h"
#define CALL(type, name) ((type)(iat[SLOT_##name]))

typedef void *(API *fn_VirtualAlloc)(void *, u64, u32, u32);
typedef i32(API *fn_VirtualFree)(void *, u64, u32);
typedef HANDLE(API *fn_CreateFileW)(const wchar *, u32, u32, void *, u32, u32,
                                    HANDLE);
typedef i32(API *fn_CloseHandle)(HANDLE);
typedef i32(API *fn_ReadFile)(HANDLE, void *, u32, u32 *, void *);
typedef i32(API *fn_WriteFile)(HANDLE, const void *, u32, u32 *, void *);
typedef i32(API *fn_SetFilePointerEx)(HANDLE, i64, i64 *, u32);
typedef i32(API *fn_SetEndOfFile)(HANDLE);
typedef i32(API *fn_FlushFileBuffers)(HANDLE);
typedef u32(API *fn_GetFileType)(HANDLE);
typedef u32(API *fn_GetFileAttributesW)(const wchar *);
typedef i32(API *fn_CreateDirectoryW)(const wchar *, void *);
typedef i32(API *fn_RemoveDirectoryW)(const wchar *);
typedef i32(API *fn_DeleteFileW)(const wchar *);
typedef i32(API *fn_MoveFileExW)(const wchar *, const wchar *, u32);
typedef u32(API *fn_GetCurrentDirectoryW)(u32, wchar *);
typedef i32(API *fn_SetCurrentDirectoryW)(const wchar *);
typedef i32(API *fn_MultiByteToWideChar)(u32, u32, const char *, i32, wchar *,
                                         i32);
typedef i32(API *fn_WideCharToMultiByte)(u32, u32, const wchar *, i32, char *,
                                         i32, const char *, i32 *);
typedef u32(API *fn_GetLastError)(void);
typedef i32(API *fn_DuplicateHandle)(HANDLE, HANDLE, HANDLE, HANDLE *, u32, i32,
                                     u32);
typedef HANDLE(API *fn_GetCurrentProcess)(void);
typedef i32(API *fn_CreatePipe)(HANDLE *, HANDLE *, void *, u32);
typedef u32(API *fn_GetCurrentProcessId)(void);
typedef u32(API *fn_GetCurrentThreadId)(void);
typedef i32(API *fn_GetConsoleMode)(HANDLE, u32 *);
typedef u32(API *fn_GetActiveProcessorCount)(u16);
typedef void(API *fn_SRWLock)(void *);
typedef HANDLE(API *fn_GetStdHandle)(u32);
typedef i32(API *fn_GetFileInformationByHandle)(HANDLE, void *);
typedef i32(API *fn_GetFileInformationByHandleEx)(HANDLE, i32, void *, u32);
typedef i32(API *fn_SetConsoleCP)(u32);
typedef i32(API *fn_GetComputerNameA)(char *, u32 *);
typedef HANDLE(API *fn_LoadLibraryA)(const char *);
typedef void *(API *fn_GetProcAddress)(HANDLE, const char *);
typedef i32(API *fn_VirtualProtect)(void *, u64, u32, u32 *);
typedef i64(API *fn_DefWindowProcW)(HANDLE, u32, u64, i64);
typedef void(API *fn_PostQuitMessage)(i32);
typedef u64(API *fn_any)(u64, u64, u64, u64, u64, u64, u64, u64, u64, u64, u64,
                         u64, u64, u64, u64, u64);

/* ------------------------------------------------------------------ errors */
enum {
  EPERM = 1,
  ENOENT = 2,
  EINTR = 4,
  EIO = 5,
  EBADF = 9,
  EAGAIN = 11,
  ENOMEM = 12,
  EACCES = 13,
  EBUSY = 16,
  EEXIST = 17,
  EXDEV = 18,
  ENOTDIR = 20,
  EISDIR = 21,
  EINVAL = 22,
  EMFILE = 24,
  ENOTTY = 25,
  ENOSPC = 28,
  ESPIPE = 29,
  EPIPE = 32,
  ERANGE = 34,
  ENAMETOOLONG = 36,
  ENOSYS = 38,
  ENOTEMPTY = 39,
};

static i64 errno_of(u32 e) {
  switch (e) {
  case 2:
  case 3:
  case 15:
  case 161:
  case 123:
    return -ENOENT; /* file, path, drive, bad name */
  case 5:
  case 19:
    return -EACCES;
  case 6:
    return -EBADF;
  case 8:
  case 14:
    return -ENOMEM;
  case 17:
    return -EXDEV;
  case 32:
  case 33:
    return -EBUSY;
  case 39:
  case 112:
    return -ENOSPC;
  case 80:
  case 183:
    return -EEXIST;
  case 87:
  case 131: /* ERROR_NEGATIVE_SEEK */
    return -EINVAL;
  case 109:
  case 232:
    return -EPIPE;
  case 145:
    return -ENOTEMPTY;
  case 206:
    return -ENAMETOOLONG;
  case 267:
    return -ENOTDIR;
  default:
    return -EIO;
  }
}

/* ------------------------------------------------------------------ state */
#define MAX_FDS 4096
#define DIR_BUFFER 65536
#define PATH_UNITS 32768

enum {
  K_FREE = 0,
  K_FILE,
  K_DIR,
  K_CONSOLE,
  K_PIPE,
  K_NULL,
  K_SOCKET,
  K_MEMORY,
  K_DEVICE
};

#define NET_FUNCTIONS 21

/* Shared by directory and memory-file duplicates. Access, including
 * the reference count, is serialized by the descriptor lock. */
struct buffered {
  u32 refs, used, at, done;
  u8 data[];
};

static struct buffered *new_buffer(void **iat, u64 bytes) {
  struct buffered *b =
      CALL(fn_VirtualAlloc, VirtualAlloc)(0, sizeof(*b) + bytes, 0x3000, 4);
  if (b)
    b->refs = 1;
  return b;
}

struct fd {
  HANDLE handle;
  u32 kind;
  u32 flags; /* Linux open flags */
  struct buffered *buffer;
  u32 next_alias; /* File, pipe or socket, next duplicate's slot plus one, or
                     zero */
  u32 borrowed, cloexec;
  u32 datagrams; /* a socket of datagrams */
  u64 pipe_id;   /* stable across duplicates and descriptor reuse */
  u64 endpoint;  /* 0 ordinary, 1 peer closed, otherwise a stream pair ID */
};

#define EVENTS 1024
#define EVENTS_MOST (1u << 20) /* 32 MiB */

struct event {
  u64 window, message, wparam, lparam;
};

/* Stack records for datagram operations that can use the same handle
 * across several Winsock calls. All list changes hold the descriptor lock.
 * A closing descriptor is reusable immediately, its HANDLE only after the
 * last outstanding operation. */
struct socket_use {
  struct socket_use *next, **link;
  HANDLE handle;
  int closing;
};

struct pipe_transfer {
  struct pipe_transfer *next;
  u64 id;
};

struct state {
  void *lock; /* SRWLOCK */
  void **iat;
  void *events_lock; /* SRWLOCK, for the window procedure's queue */
  u32 events_head, events_count, events_room;
  struct event *events;
  struct event first_events[EVENTS];
  u8 *procedure; /* the window procedure's thunk */
  HANDLE user32;
  void *procedure_default, *procedure_quit;
  u32 keeps_open;          /* WM_CLOSE is left to the program */
  u32 typed_at, typed_end; /* what was read from the console and not yet given,
                              in `typed` */
  u8 typed[4096];
  void *
      net[NET_FUNCTIONS]; /* Winsock's functions, in the order of the N_ enum */
  void *multicast_lock;   /* serialize default interface selection with explicit
                             changes */
  struct socket_use *active;
  u64 next_pair;
  HANDLE file_kernel;
  u64 next_pipe;
  struct pipe_transfer *transfers;
  void *pipe_query, *pipe_writer; /* NtQueryInformationFile and SRWLOCK */
  struct fd fds[MAX_FDS];
  wchar path_a[PATH_UNITS]; /* scratch for one path, under the lock */
  wchar path_b[PATH_UNITS];
  /* Both paths are converted before assembling FILE_RENAME_INFO. */
  union {
    u64 rename_info[PATH_UNITS / 4 + 4];
    wchar path_input[PATH_UNITS];
  };
};

#define O_ACCMODE 3
#define O_WRONLY 1
#define O_RDWR 2
#define O_CREAT 0x40
#define O_EXCL 0x80
#define O_TRUNC 0x200
#define O_APPEND 0x400
#define O_DIRECTORY 0x10000
#define O_CLOEXEC 0x80000
#define O_PATH 0x200000
#define AT_FDCWD (-100)
#define AT_REMOVEDIR 0x200
#define AT_EMPTY_PATH 0x1000

static void *zero(void *p, u64 n) {
  u8 *b = p;
  while (n--)
    *b++ = 0;
  return p;
}

/* gcc may call these for struct copies even when freestanding. */
__attribute__((used)) void *memset(void *p, int c, u64 n) {
  u8 *b = p;
  while (n--)
    *b++ = (u8)c;
  return p;
}
__attribute__((used)) void *memcpy(void *d, const void *s, u64 n) {
  u8 *a = d;
  const u8 *b = s;
  while (n--)
    *a++ = *b++;
  return d;
}

static struct state *init(void **iat, u64 *cell) {
  struct state *st =
      CALL(fn_VirtualAlloc, VirtualAlloc)(0, sizeof(struct state), 0x3000, 4);
  if (!st)
    return 0;
  for (u32 i = 0; i < 3; i++) {
    HANDLE h = CALL(fn_GetStdHandle, GetStdHandle)((u32)(-10 - (i32)i));
    st->fds[i].handle = h;
    st->fds[i].borrowed = 1;
    /* Adapt vromanov/rattle-windows ac1b43c499. NUL and serial ports
     * are character devices too. A write-only console may deny a mode
     * query, so keep ERROR_ACCESS_DENIED on the console path. */
    int missing = !h || h == (HANDLE)(i64)-1;
    u32 type = missing ? 0 : CALL(fn_GetFileType, GetFileType)(h);
    u32 mode;
    int console =
        type == 2 && (CALL(fn_GetConsoleMode, GetConsoleMode)(h, &mode) ||
                      CALL(fn_GetLastError, GetLastError)() == 5);
    st->fds[i].kind = missing     ? K_NULL
                      : console   ? K_CONSOLE
                      : type == 2 ? K_DEVICE
                      : type == 3 ? K_PIPE
                                  : K_FILE;
    if (st->fds[i].kind == K_PIPE)
      st->fds[i].pipe_id = ++st->next_pipe;
    st->fds[i].flags = i == 0 ? 0 : O_WRONLY;
  }
  CALL(fn_SetConsoleCP, SetConsoleOutputCP)(65001); /* UTF-8 on the console */
  CALL(fn_SetConsoleCP, SetConsoleCP)(65001);
  st->iat = iat;
  /* Two threads may both make the program's first call here: the one that comes
   * second takes the other's. */
  u64 first = __sync_val_compare_and_swap(&cell[0], 0, (u64)st);
  if (first) {
    CALL(fn_VirtualFree, VirtualFree)(st, 0, 0x8000);
    return (struct state *)first;
  }
  return st;
}

/* A descriptor is a 32-bit argument, whose register's upper half says nothing.
 */
static struct fd *fd_of(struct state *st, i64 fd) {
  fd = (i32)fd;
  if (fd < 0 || fd >= MAX_FDS || st->fds[fd].kind == K_FREE)
    return 0;
  return &st->fds[fd];
}

static i64 new_fd(struct state *st, HANDLE h, u32 kind, u32 flags) {
  for (i64 i = 0; i < MAX_FDS; i++) {
    if (st->fds[i].kind == K_FREE) {
      zero(&st->fds[i], sizeof(struct fd));
      st->fds[i].handle = h;
      st->fds[i].kind = kind;
      if (kind == K_PIPE)
        st->fds[i].pipe_id = ++st->next_pipe;
      st->fds[i].flags = flags & ~(u32)O_CLOEXEC;
      st->fds[i].cloexec = !!(flags & O_CLOEXEC);
      return i;
    }
  }
  return -EMFILE;
}

/* ------------------------------------------------------------------ paths */
static u64 cstrlen(const char *s) {
  u64 n = 0;
  while (s[n])
    n++;
  return n;
}

static void *file_api(void **iat, struct state *st, const char *name);
typedef u32(API *fn_GetTempPathW)(u32, wchar *);

/* Adapted from vromanov/rattle-windows ac1b43c499. */
/* A name of Windows is units of UTF-16, where half of a pair may stand alone.
   std's names are bytes: such a half is the three bytes that its number takes
   in UTF-8 ("WTF-8"), so that a name that was listed is the name that opens.
   Other bytes that are no UTF-8 are no name, and nor is a pair written as two
   halves, which would be a second spelling of a name. */
static i64 name_units(const char *from, u64 count, wchar *out, u64 room) {
  const u8 *s = (const u8 *)from;
  u64 at = 0;
  int high = 0;
  for (u64 i = 0; i < count;) {
    u32 c = s[i], more = c < 0x80             ? 0
                         : (c & 0xe0) == 0xc0 ? 1
                         : (c & 0xf0) == 0xe0 ? 2
                         : (c & 0xf8) == 0xf0 ? 3
                                              : 4;
    if (more == 4 || i + more >= count)
      return -EINVAL;
    if (more)
      c &= 0x3f >> more;
    for (u32 k = 1; k <= more; k++) {
      if ((s[i + k] & 0xc0) != 0x80)
        return -EINVAL;
      c = c << 6 | (s[i + k] & 0x3f);
    }
    if ((more == 1 && c < 0x80) || (more == 2 && c < 0x800) ||
        (more == 3 && c < 0x10000) || c > 0x10ffff)
      return -EINVAL;
    if (high && c >= 0xdc00 && c < 0xe000)
      return -EINVAL;
    high = c >= 0xd800 && c < 0xdc00;
    if (at + (c >= 0x10000 ? 2 : 1) > room)
      return -ENAMETOOLONG;
    if (c >= 0x10000) {
      out[at++] = (wchar)(0xd800 + ((c - 0x10000) >> 10));
      out[at++] = (wchar)(0xdc00 + ((c - 0x10000) & 0x3ff));
    } else
      out[at++] = (wchar)c;
    i += more + 1;
  }
  return (i64)at;
}

/* The other way: the bytes of `count` units, or -ERANGE if `room` doesn't take
 * them. */
static i64 filename_bytes(const wchar *w, u64 count, char *out, u64 room) {
  u64 at = 0;
  for (u64 i = 0; i < count; i++) {
    u32 c = w[i];
    if (c >= 0xd800 && c < 0xdc00 && i + 1 < count && w[i + 1] >= 0xdc00 &&
        w[i + 1] < 0xe000)
      c = 0x10000 + ((c - 0xd800) << 10) + (w[++i] - 0xdc00);
    u32 more = c < 0x80 ? 0 : c < 0x800 ? 1 : c < 0x10000 ? 2 : 3;
    if (at + more + 1 > room)
      return -ERANGE;
    out[at++] =
        (char)(more ? (0xf00 >> (more + 1) & 0xff) | (c >> (6 * more)) : c);
    for (u32 k = more; k; k--)
      out[at++] = (char)(0x80 | ((c >> (6 * (k - 1))) & 0x3f));
  }
  return (i64)at;
}

/* Converts a Linux path to a Windows one in `out` (PATH_UNITS units). `base` is
 * the directory that a relative path is in, or 0 for the current directory.
 * Returns the length, or a negative errno. */
static i64 convert_path(void **iat, struct state *st, const char *path,
                        const wchar *base, wchar *out) {
  u64 n = cstrlen(path);
  if (n == 0)
    return -ENOENT;
  if (n >= PATH_UNITS / 2)
    return -ENAMETOOLONG;
  u64 at = 0;
  const char *p = path;
  /* /unc:/ is absolute to std and cannot collide with a legal local
   * directory. Keep //name local as before. Require server and share. */
  int share = n >= 6 && p[0] == '/' && p[1] == 'u' && p[2] == 'n' &&
              p[3] == 'c' && p[4] == ':' && p[5] == '/';
  if (share) {
    u64 begin = 6;
    for (u32 k = 0; k < 2; k++) {
      u64 end = begin;
      while (end < n && p[end] != '/') {
        if (p[end] == '\\' || p[end] == '?')
          return -EINVAL;
        ++end;
      }
      if (end == begin ||
          (p[begin] == '.' &&
           (end == begin + 1 || (end == begin + 2 && p[begin + 1] == '.'))))
        return -EINVAL;
      if (!k && end == n)
        return -EINVAL;
      begin = end + 1;
    }
  }
  /* std takes a path apart at '/' alone. So a program that refuses ".." in a
     name that it was given wouldn't see one next to a '\\', which Windows takes
     for a separator too. Nor would it see a colon, which on Windows names a
     hidden stream of a file. Neither gets through here. */
  for (u64 i = 0; i < n; i++) {
    if (p[i] == ':' && !(share && i == 4) &&
        !(i == 1 && ((p[0] | 0x20) >= 'a' && (p[0] | 0x20) <= 'z')))
      return -EINVAL;
    if (p[i] == '.' && p[i + 1] == '.') {
      int starts = i == 0 || p[i - 1] == '/' || p[i - 1] == '\\',
          ends = p[i + 2] == 0 || p[i + 2] == '/' || p[i + 2] == '\\';
      if (starts && ends && ((i && p[i - 1] == '\\') || p[i + 2] == '\\'))
        return -EINVAL;
    }
  }
  if (share) {
    out[at++] = '\\';
    out[at++] = '\\';
    p += 6;
  } else if (p[0] == '/') {
    /* On Linux "//x" is "/x", and on Windows another computer's share. */
    while (p[1] == '/' || p[1] == '\\')
      p++;
    /* "/c" or "/c/..." is drive C. "/" alone, or "/x/..." with a longer first
       part, is the current drive's root. */
    /* Adapted from vromanov/rattle-windows ac1b43c499. The standard
     * library falls back to /tmp. Leave /c/tmp and /tmpnot alone. */
    if (p[1] == 't' && p[2] == 'm' && p[3] == 'p' && (!p[4] || p[4] == '/')) {
      fn_GetTempPathW get = (fn_GetTempPathW)file_api(iat, st, "GetTempPathW");
      if (!get || !(at = get(PATH_UNITS, out)))
        return -ENOENT;
      if (at >= PATH_UNITS)
        return -ENAMETOOLONG;
      p += 4;
      while (*p == '/')
        ++p;
      /* GetTempPathW includes the final separator. Reserve enough space
       * for the UTF-8 suffix even if every byte becomes a wide unit. */
      if (cstrlen(p) >= PATH_UNITS - at)
        return -ENAMETOOLONG;
    } else if (((p[1] >= 'a' && p[1] <= 'z') || (p[1] >= 'A' && p[1] <= 'Z')) &&
               (p[2] == '/' || p[2] == 0)) {
      out[at++] = (wchar)(p[1] & ~0x20);
      out[at++] = ':';
      out[at++] = '\\';
      p += p[2] ? 3 : 2;
    } else {
      out[at++] = '\\';
      p += 1;
    }
  } else if (base &&
             !(p[1] == ':' && ((p[0] | 0x20) >= 'a' && (p[0] | 0x20) <= 'z'))) {
    while (*base && at < PATH_UNITS / 2)
      out[at++] = *base++;
    if (*base)
      return -ENAMETOOLONG;
    if (at && out[at - 1] != '\\')
      out[at++] = '\\';
  }
  i64 m = name_units(p, cstrlen(p), out + at, PATH_UNITS - at - 1);
  if (m < 0)
    return m;
  at += (u64)m;
  out[at] = 0;
  for (u64 i = 0; i < at; i++)
    if (out[i] == '/')
      out[i] = '\\';
  return (i64)at;
}

/* Adapted from vromanov/rattle-windows ac1b43c499, emu.c:276-295. */
typedef u32(API *fn_GetFullPathNameW)(const wchar *, u32, wchar *, wchar **);
/* Whether `s` starts as a device's name does in some version of Windows: CON
   (with CONIN$ and CONOUT$), PRN, AUX, NUL, COM, LPT or CLOCK$, in any case. */
static int starts_as_device(const wchar *s) {
  for (const char *start = "con\0prn\0aux\0nul\0com\0lpt\0clo\0"; *start;
       start += 4)
    if ((s[0] | 0x20) == start[0] && (s[1] | 0x20) == start[1] &&
        (s[2] | 0x20) == start[2])
      return 1;
  return 0;
}
/* Ask Windows about the complete name. A bare device and a file with
 * the same spelling in a directory can resolve differently. Keep explicit
 * Win32 namespaces (including named pipes) out of this DOS name check. */
static int is_device(void **iat, struct state *st, const wchar *name, u64 len) {
  if (len >= 4 && name[0] == '\\' && name[1] == '\\' &&
      (name[2] == '.' || name[2] == '?') && name[3] == '\\')
    return 0;
  u64 last = len;
  while (last && name[last - 1] != '\\' && name[last - 1] != ':')
    --last;
  if (len - last < 3 || !starts_as_device(name + last))
    return 0;
  wchar full[32];
  fn_GetFullPathNameW get =
      (fn_GetFullPathNameW)file_api(iat, st, "GetFullPathNameW");
  u32 n = get ? get(name, 32, full, 0) : 0;
  return n >= 4 && n < 32 && full[0] == '\\' && full[1] == '\\' &&
         full[2] == '.' && full[3] == '\\';
}

/* Adapt vromanov/rattle-windows ac1b43c499 emu.c:240-275,429-483.
 * Resolve components ourselves before adding a verbatim prefix. The normal
 * Win32 conversion would strip trailing dots and spaces first. */
static int literal_tail(const wchar *w) {
  u64 part = 0;
  for (u64 i = 0;; ++i) {
    if (w[i] && w[i] != '\\' && w[i] != ':')
      continue;
    u64 n = i - part;
    if (n && (w[i - 1] == ' ' ||
              (w[i - 1] == '.' && n != 1 && !(n == 2 && w[part] == '.'))))
      return 1;
    if (!w[i])
      return 0;
    part = i + 1;
  }
}

static int explicit_namespace(const wchar *w) {
  return w[0] == '\\' && w[1] == '\\' && (w[2] == '.' || w[2] == '?') &&
         w[3] == '\\';
}

/* A verbatim drive/share root ends before its last separator. */
static u64 extended_root(const wchar *w) {
  if (w[4] && w[5] == ':')
    return 6;
  if (w[4] != 'U' || w[5] != 'N' || w[6] != 'C' || w[7] != '\\')
    return 0;
  u64 at = 8;
  for (int part = 0; part < 2; part++) {
    if (part) {
      if (w[at] != '\\')
        return 0;
      ++at;
    }
    u64 start = at;
    while (w[at] && w[at] != '\\')
      ++at;
    if (at == start ||
        (w[start] == '.' &&
         (at == start + 1 || (at == start + 2 && w[start + 1] == '.'))))
      return 0;
  }
  return at;
}

static i64 resolve_exact(void **iat, struct state *st, wchar *w,
                         const wchar *p) {
  int unc = p[0] == '\\' && p[1] == '\\';
  int drive = p[0] && p[1] == ':';
  int rooted = p[0] == '\\';
  u64 at = 4;
  if (unc) {
    p += 2;
    w[4] = 'U';
    w[5] = 'N';
    w[6] = 'C';
    w[7] = '\\';
    at = 8;
    for (int part = 0; part < 2; part++) {
      if (part) {
        if (*p != '\\' || at >= PATH_UNITS - 2)
          return -EINVAL;
        w[at++] = *p++;
      }
      while (*p && *p != '\\') {
        if (at >= PATH_UNITS - 2)
          return -ENAMETOOLONG;
        w[at++] = *p++;
      }
    }
  } else if (drive && p[2] == '\\') {
    w[at++] = *p++;
    w[at++] = *p++;
  } else {
    /* Leave eight leading units so either prefix fits. */
    wchar *from = w + 8;
    u32 n;
    if (drive) {
      wchar letter[] = {p[0], ':', 0};
      fn_GetFullPathNameW get =
          (fn_GetFullPathNameW)file_api(iat, st, "GetFullPathNameW");
      n = get ? get(letter, PATH_UNITS - 8, from, 0) : 0;
      p += 2;
    } else
      n = CALL(fn_GetCurrentDirectoryW, GetCurrentDirectoryW)(PATH_UNITS - 8,
                                                              from);
    if (!n || n >= PATH_UNITS - 8)
      return -ENAMETOOLONG;
    if (from[0] == '\\' && from[1] == '\\') {
      if (from[2] == '?' && from[3] == '\\')
        from += 4;
      else {
        from += 2;
        w[4] = 'U';
        w[5] = 'N';
        w[6] = 'C';
        w[7] = '\\';
        at = 8;
      }
    }
    while (*from)
      w[at++] = *from++;
    while (at > 4 && w[at - 1] == '\\')
      --at;
  }
  w[0] = w[1] = w[3] = '\\';
  w[2] = '?';
  w[at] = 0;
  u64 root = extended_root(w);
  if (!root)
    return -EINVAL;
  if (rooted)
    at = root;
  while (*p) {
    while (*p == '\\')
      ++p;
    if (!*p)
      break;
    const wchar *part = p;
    while (*p && *p != '\\')
      ++p;
    u64 n = (u64)(p - part);
    if (n == 1 && part[0] == '.')
      continue;
    if (n == 2 && part[0] == '.' && part[1] == '.') {
      while (at > root && w[at - 1] != '\\')
        --at;
      if (at > root)
        --at;
      continue;
    }
    if (n > 255 || at + n + 2 > PATH_UNITS)
      return -ENAMETOOLONG;
    w[at++] = '\\';
    for (u64 i = 0; i < n; i++)
      w[at++] = part[i];
  }
  if (at == root)
    w[at++] = '\\';
  w[at] = 0;
  return (i64)at;
}

static i64 exact_path(void **iat, struct state *st, wchar *w, u64 len) {
  wchar *p = st->path_input;
  for (u64 i = 0; i <= len; ++i)
    p[i] = w[i];
  return resolve_exact(iat, st, w, p);
}

/* SetCurrentDirectoryW and a later openat need an ordinary drive or UNC
 * spelling. Replace the prefix in place only after using the exact path. */
static wchar *plain_path(wchar *w) {
  if (!explicit_namespace(w) || w[2] != '?')
    return w;
  if (w[4] && w[5] == ':')
    return w + 4;
  if (w[4] == 'U' && w[5] == 'N' && w[6] == 'C' && w[7] == '\\') {
    w[6] = '\\';
    return w + 6;
  }
  return w;
}

/* Normalize lookup paths only. The spelling of a symlink target is data. */
static i64 win_path(void **iat, struct state *st, const char *path,
                    const wchar *base, wchar *out) {
  i64 at = convert_path(iat, st, path, base, out);
  while (at > 3 && out[at - 1] == '\\')
    out[--at] = 0;
  if (at >= 3 && is_device(iat, st, out, (u64)at))
    return -EACCES;
  if (at <= 0 || explicit_namespace(out))
    return at;
  /* Leave room for the legacy directory-creation limit. Count the
   * implicit current folder too, including its separator. */
  if (at >= 248 || literal_tail(out) || (out[1] == ':' && out[2] != '\\'))
    return exact_path(iat, st, out, (u64)at);
  if (out[1] != ':' && !(out[0] == '\\' && out[1] == '\\')) {
    fn_GetCurrentDirectoryW cwd =
        CALL(fn_GetCurrentDirectoryW, GetCurrentDirectoryW);
    wchar small[1];
    if (cwd && at + cwd(1, small) >= 248)
      return exact_path(iat, st, out, (u64)at);
  }
  return at;
}

/* The directory of `dirfd`, as a Windows path, or 0 for the current directory.
 */
static const wchar *dir_base(struct state *st, i64 dirfd, i64 *error) {
  *error = 0;
  dirfd = (i32)dirfd;
  if (dirfd == AT_FDCWD)
    return 0;
  struct fd *f = fd_of(st, dirfd);
  if (!f) {
    *error = -EBADF;
    return 0;
  }
  if (f->kind != K_DIR || !f->buffer) {
    *error = -ENOTDIR;
    return 0;
  }
  return (const wchar *)(f->buffer->data + DIR_BUFFER); /* the path is kept
                                                  after the listing buffer */
}

/* Windows path -> "/c/x" form, UTF-8, into buf. Returns length without the null
 * or -ERANGE. */
static i64 linux_path(void **iat, const wchar *w, char *buf, u64 size) {
  u64 at = 0;
  /* Preserve a UNC root through the return trip to win_path. A leading
   * pair of forward slashes would select the current drive instead.
   * Adapted from vromanov/rattle-windows ac1b43c499. */
  int share = w[0] == '\\' && w[1] == '\\';
  if (share) {
    w += 2;
    if (w[0] == '?' && w[1] == '\\') {
      w += 2;
      share = w[0] == 'U' && w[1] == 'N' && w[2] == 'C' && w[3] == '\\';
      if (share)
        w += 4;
      else if (!w[0] || w[1] != ':')
        return -EINVAL;
    }
  }
  if (share) {
    if (size < 7)
      return -ERANGE;
    const char *prefix = "/unc:/";
    while (*prefix)
      buf[at++] = *prefix++;
  } else if (w[0] && w[1] == ':') {
    if (size < 4)
      return -ERANGE;
    buf[at++] = '/';
    buf[at++] = (char)(w[0] | 0x20);
    w += 2;
  }
  u64 from = at;
  if (size <= at)
    return -ERANGE;
  u64 units = 0;
  while (w[units])
    ++units;
  i64 n = filename_bytes(w, units, buf + at, size - at - 1);
  if (n < 0)
    return n;
  at += (u64)n;
  buf[at] = 0;
  for (u64 i = from; i < at; i++) {
    if (buf[i] != '\\')
      continue;
    buf[i] = '/';
  }
  if (at > 2 && buf[at - 1] == '/')
    buf[--at] = 0;
  if (at == 2 && buf[0] == '/') {
    buf[at++] = '/';
    buf[at] = 0;
  }
  return (i64)at;
}

/* ------------------------------------------------------------------ files */
#define GENERIC_READ 0x80000000u
#define GENERIC_WRITE 0x40000000u
#define FILE_READ_ATTRIBUTES 0x80u
#define FILE_SHARE_ALL 7u
#define FILE_FLAG_BACKUP_SEMANTICS 0x02000000u
#define FILE_ATTRIBUTE_DIRECTORY 0x10u
#define FILE_ATTRIBUTE_READONLY 0x1u
#define INVALID_HANDLE ((HANDLE)(i64) - 1)

#define FILE_FLAG_OPEN_REPARSE_POINT 0x00200000u
#define FILE_ATTRIBUTE_REPARSE_POINT 0x400u
#define O_NOFOLLOW 0x20000
#define ELOOP 40

/* Adapted from vromanov/rattle-windows ac1b43c499. Windows reports
 * ERROR_PATH_NOT_FOUND for a missing parent and for a regular file in
 * the middle of a path. Probe only after failure. The descriptor lock
 * protects this scratch path. Never query a drive or a share root. */
static i64 path_errno(void **iat, wchar *w, u32 e) {
  if (e != 3)
    return errno_of(e);
  u32 root = 0;
  if (explicit_namespace(w)) {
    if (w[2] != '?' || !(root = (u32)extended_root(w)))
      return -ENOENT;
  } else if (w[0] == '\\' && w[1] == '\\') {
    root = 2;
    for (u32 i = 0; i < 2; i++) {
      while (w[root] && w[root] != '\\')
        ++root;
      if (!w[root])
        return -ENOENT;
      ++root;
    }
  } else if (w[0] && w[1] == ':')
    root = 2;
  u32 end = root;
  while (w[end])
    ++end;
  while (end > root) {
    --end;
    if (w[end] != '\\' || end == root || w[end - 1] == '\\')
      continue;
    w[end] = 0;
    u32 attrs = CALL(fn_GetFileAttributesW, GetFileAttributesW)(w);
    if (attrs != 0xffffffffu && (attrs & FILE_ATTRIBUTE_REPARSE_POINT)) {
      /* The name's attributes describe the link. Only a resolved file
       * establishes ENOTDIR. Keep the original error on probe failure. */
      HANDLE h = CALL(fn_CreateFileW,
                      CreateFileW)(w, FILE_READ_ATTRIBUTES, FILE_SHARE_ALL, 0,
                                   3, FILE_FLAG_BACKUP_SEMANTICS, 0);
      w[end] = '\\';
      if (h == INVALID_HANDLE)
        return -ENOENT;
      u32 info[2] = {0, 0};
      int ok = CALL(fn_GetFileInformationByHandleEx,
                    GetFileInformationByHandleEx)(h, 9, info, sizeof info);
      CALL(fn_CloseHandle, CloseHandle)(h);
      return ok && !(info[0] & FILE_ATTRIBUTE_DIRECTORY) ? -ENOTDIR : -ENOENT;
    }
    w[end] = '\\';
    if (attrs != 0xffffffffu)
      return attrs & FILE_ATTRIBUTE_DIRECTORY ? -ENOENT : -ENOTDIR;
  }
  return -ENOENT;
}

/* Whether a reparse point leads to another file or folder: a symbolic link or a
   junction. Other kinds, such as a file that OneDrive hasn't fetched yet, are
   files like any. */
static int leads_on(u32 attributes, u32 tag) {
  return (attributes & FILE_ATTRIBUTE_REPARSE_POINT) &&
         (tag == 0xa000000c || tag == 0xa0000003);
}

/* The same of an open file. What was opened without
 * FILE_FLAG_OPEN_REPARSE_POINT is never one. */
static int is_link(void **iat, HANDLE h) {
  u32 info[2] = {0, 0}; /* FILE_ATTRIBUTE_TAG_INFO */
  return CALL(fn_GetFileInformationByHandleEx,
              GetFileInformationByHandleEx)(h, 9, info, 8) &&
         leads_on(info[0], info[1]);
}

/* And of a path. */
static int is_link_at(void **iat, const wchar *path) {
  HANDLE h = CALL(fn_CreateFileW, CreateFileW)(
      path, FILE_READ_ATTRIBUTES, FILE_SHARE_ALL, 0, 3,
      FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT, 0);
  if (h == INVALID_HANDLE)
    return 0;
  int is = is_link(iat, h);
  CALL(fn_CloseHandle, CloseHandle)(h);
  return is;
}

static i64 real_directory(void **iat, const wchar *path, u32 attrs);
static i64 truncate_open(void **iat, struct state *st, HANDLE h, u32 flags);

static i64 do_open(void **iat, struct state *st, i64 dirfd, const char *path,
                   u64 flags) {
  i64 error;
  const wchar *base = dir_base(st, dirfd, &error);
  if (error)
    return error;
  wchar *w = st->path_a;
  i64 len = win_path(iat, st, path, base, w);
  if (len < 0)
    return len;

  u32 attributes = CALL(fn_GetFileAttributesW, GetFileAttributesW)(w);
  int exists = attributes != 0xffffffffu;
  int is_dir = exists && (attributes & FILE_ATTRIBUTE_DIRECTORY);
  if ((flags & O_DIRECTORY) && exists && !is_dir)
    return -ENOTDIR;
  if ((flags & O_DIRECTORY) && !exists)
    return path_errno(iat, w, CALL(fn_GetLastError, GetLastError)());
  if (is_dir && (flags & (O_ACCMODE | O_TRUNC)) && !(flags & O_PATH)) {
    if (flags & O_NOFOLLOW) {
      i64 directory = real_directory(iat, w, attributes);
      if (directory <= 0)
        return directory < 0 ? directory : -ELOOP;
    }
    return -EISDIR;
  }

  u32 access = 0;
  if (flags & O_PATH)
    access = FILE_READ_ATTRIBUTES;
  else if ((flags & O_ACCMODE) == O_WRONLY)
    access = GENERIC_WRITE;
  else if ((flags & O_ACCMODE) == O_RDWR)
    access = GENERIC_READ | GENERIC_WRITE;
  else
    access = GENERIC_READ;
  if (is_dir)
    access = GENERIC_READ;

  /* Adapted from vromanov/rattle-windows ac1b43c499. CREATE_ALWAYS
   * refuses existing hidden and system files. Delay truncation until
   * after validating the handle and reserving a descriptor. */
  int truncate = (flags & O_TRUNC) && !(flags & O_PATH);
  u32 disposition = 3; /* OPEN_EXISTING */
  if ((flags & O_CREAT) && !(flags & O_PATH))
    disposition = flags & O_EXCL ? 1 : 4; /* CREATE_NEW or OPEN_ALWAYS */

  u32 how = flags & O_NOFOLLOW ? FILE_FLAG_OPEN_REPARSE_POINT : 0;
  if (!truncate && how && (attributes & FILE_ATTRIBUTE_REPARSE_POINT) &&
      exists && !is_link_at(iat, w))
    how = 0;
  HANDLE h = CALL(fn_CreateFileW,
                  CreateFileW)(w, access, FILE_SHARE_ALL, 0, disposition,
                               FILE_FLAG_BACKUP_SEMANTICS | 0x80 | how, 0);
  if (h == INVALID_HANDLE)
    return path_errno(iat, w, CALL(fn_GetLastError, GetLastError)());
  int existing =
      disposition == 3 ||
      (disposition == 4 && CALL(fn_GetLastError, GetLastError)() == 183);
  if (how && truncate && existing) {
    u32 info[2];
    if (!CALL(fn_GetFileInformationByHandleEx,
              GetFileInformationByHandleEx)(h, 9, info, 8))
      error = errno_of(CALL(fn_GetLastError, GetLastError)());
    else if (leads_on(info[0], info[1]))
      error = -ELOOP;
    if (error) {
      CALL(fn_CloseHandle, CloseHandle)(h);
      return error;
    }
  } else if (how && is_link(iat, h)) {
    CALL(fn_CloseHandle, CloseHandle)(h);
    return -ELOOP;
  }
  /* In any folder, names such as CON and COM1 are devices, and reading one
   * could wait forever. */
  if (!is_dir && CALL(fn_GetFileType, GetFileType)(h) == 2) {
    CALL(fn_CloseHandle, CloseHandle)(h);
    return -EACCES;
  }
  i64 fd = new_fd(st, h, is_dir ? K_DIR : K_FILE, (u32)flags);
  if (fd < 0) {
    CALL(fn_CloseHandle, CloseHandle)(h);
    return fd;
  }
  if (truncate && existing) {
    error = truncate_open(iat, st, h, (u32)flags);
    if (error) {
      CALL(fn_CloseHandle, CloseHandle)(h);
      st->fds[fd].kind = K_FREE;
      return error;
    }
  }
  if (is_dir) {
    /* The listing buffer, then the directory's path for openat and friends. */
    struct buffered *d = new_buffer(iat, DIR_BUFFER + PATH_UNITS * 2);
    if (!d) {
      CALL(fn_CloseHandle, CloseHandle)(h);
      st->fds[fd].kind = K_FREE;
      return -ENOMEM;
    }
    wchar *keep = (wchar *)(d->data + DIR_BUFFER);
    wchar *plain = plain_path(w);
    for (i64 i = 0; i <= len - (plain - w); i++)
      keep[i] = plain[i];
    st->fds[fd].buffer = d;
  }
  return fd;
}

typedef i32(API *fn_closesocket)(HANDLE);
static void close_socket(struct state *st, HANDLE s);

/* Called with the descriptor lock held. TCP alone may accept a write
 * after the peer closed. Report EPIPE once its last descriptor is gone. */
static void close_endpoint(struct state *st, struct fd *f) {
  for (u32 i = 0; i < MAX_FDS; i++)
    if (&st->fds[i] != f && st->fds[i].endpoint == f->endpoint)
      return;
  for (u32 i = 0; i < MAX_FDS; i++)
    if (st->fds[i].endpoint == (f->endpoint ^ 1))
      st->fds[i].endpoint = 1;
}

/* Transfer responsibility for close to one active user, if any. */
static int defer_close(struct state *st, HANDLE handle) {
  for (struct socket_use *use = st->active; use; use = use->next)
    if (use->handle == handle) {
      use->closing = 1;
      return 1;
    }
  return 0;
}

/* File, pipe and socket duplicates share status flags across Windows handles.
 * Keep a ring under the descriptor lock. Zero denotes a singleton, so a
 * closed slot can be immediately reused without inheriting any aliases. */
static void join_alias(struct state *st, struct fd *f, i64 to) {
  if (f->kind != K_FILE && f->kind != K_SOCKET && f->kind != K_PIPE &&
      f->kind != K_DEVICE)
    return;
  st->fds[to].next_alias =
      f->next_alias ? f->next_alias : (u32)(f - st->fds) + 1;
  f->next_alias = (u32)to + 1;
}

static void leave_alias(struct state *st, struct fd *f) {
  if (!f->next_alias)
    return;
  struct fd *next = &st->fds[f->next_alias - 1], *prev = next;
  while (&st->fds[prev->next_alias - 1] != f)
    prev = &st->fds[prev->next_alias - 1];
  prev->next_alias = prev == next ? 0 : f->next_alias;
}

static i64 do_close(void **iat, struct state *st, i64 fd) {
  fd = (i32)fd;
  struct fd *f = fd_of(st, fd);
  if (!f)
    return -EBADF;
  leave_alias(st, f);
  if (f->endpoint > 1)
    close_endpoint(st, f);
  if (f->kind == K_SOCKET) {
    if (!f->datagrams || !defer_close(st, f->handle))
      close_socket(st, f->handle);
  } else if (!f->borrowed && f->handle)
    CALL(fn_CloseHandle, CloseHandle)(f->handle);
  if (f->buffer && !--f->buffer->refs)
    CALL(fn_VirtualFree, VirtualFree)(f->buffer, 0, 0x8000);
  zero(f, sizeof *f);
  return 0;
}

/* Check access even when an empty request does not reach Windows. */
static int file_denied(struct fd *f, int writing) {
  if (f->kind != K_FILE && f->kind != K_NULL && f->kind != K_PIPE &&
      f->kind != K_DEVICE)
    return 0;
  u32 mode = f->flags & O_ACCMODE;
  return (f->flags & O_PATH) || mode == O_ACCMODE ||
         mode == (writing ? 0 : O_WRONLY);
}

static i64 do_read(void **iat, struct fd *f, u8 *buf, u64 len, i64 offset) {
  if (file_denied(f, 0))
    return -EBADF;
  if (f->kind == K_NULL ||
      ((f->kind == K_PIPE || f->kind == K_DEVICE) && offset < 0 && !len))
    return 0;
  if (f->kind == K_DIR)
    return -EISDIR;
  if (offset >= 0 && f->kind != K_FILE && f->kind != K_MEMORY)
    return -ESPIPE;
  if (f->kind == K_MEMORY) {
    u64 at = offset >= 0 ? (u64)offset : f->buffer->at;
    u64 n = at >= f->buffer->used ? 0 : f->buffer->used - at;
    if (n > len)
      n = len;
    for (u64 i = 0; i < n; i++)
      buf[i] = f->buffer->data[at + i];
    if (offset < 0)
      f->buffer->at += (u32)n;
    return (i64)n;
  }
  if (len > 0x7fffffff)
    len = 0x7fffffff;
  i64 saved = 0;
  if (offset >= 0) {
    if (!CALL(fn_SetFilePointerEx, SetFilePointerEx)(f->handle, 0, &saved, 1))
      return -ESPIPE;
    CALL(fn_SetFilePointerEx, SetFilePointerEx)(f->handle, offset, 0, 0);
  }
  u32 got = 0;
  i32 ok = CALL(fn_ReadFile, ReadFile)(f->handle, buf, (u32)len, &got, 0);
  u32 e = ok ? 0 : CALL(fn_GetLastError, GetLastError)();
  if (offset >= 0)
    CALL(fn_SetFilePointerEx, SetFilePointerEx)(f->handle, saved, 0, 0);
  if (!ok && f->kind == K_PIPE && e == 232)
    return -EAGAIN; /* ERROR_NO_DATA on an empty nonblocking pipe */
  if (!ok)
    return (e == 109 || e == 38) ? 0
                                 : errno_of(e); /* a closed pipe or the end */
  return got;
}

typedef i32(API *fn_ReadConsoleW)(HANDLE, wchar *, u32, u32 *, void *);

/* What is typed, as UTF-8. ReadFile gives a zero for each letter that isn't
   ASCII, whatever the code page. What the caller has no room for waits in
   `typed`. */
static NOINLINE i64 console_read(void **iat, struct state *st, HANDLE h,
                                 u8 *buf, u64 len) {
  if (!len)
    return 0;
  for (;;) {
    CALL(fn_SRWLock, AcquireSRWLockExclusive)(&st->lock);
    u64 n = st->typed_end - st->typed_at;
    if (n > len)
      n = len;
    for (u64 i = 0; i < n; i++)
      buf[i] = st->typed[st->typed_at + i];
    st->typed_at += (u32)n;
    CALL(fn_SRWLock, ReleaseSRWLockExclusive)(&st->lock);
    if (n)
      return (i64)n;
    fn_ReadConsoleW read = (fn_ReadConsoleW)CALL(fn_GetProcAddress,
                                                 GetProcAddress)(
        CALL(fn_LoadLibraryA, LoadLibraryA)("kernel32.dll"), "ReadConsoleW");
    wchar units[1002];
    u32 got = 0, more = 0;
    if (!read(h, units, 1000, &got, 0))
      return errno_of(CALL(fn_GetLastError, GetLastError)());
    if (got && units[got - 1] >= 0xd800 && units[got - 1] < 0xdc00 &&
        read(h, units + got, 1, &more, 0))
      got += more;
    if (!got || units[0] == 26)
      return 0; /* Ctrl+Z at the start of a line ends the input */
    CALL(fn_SRWLock, AcquireSRWLockExclusive)(&st->lock);
    i32 bytes = CALL(fn_WideCharToMultiByte, WideCharToMultiByte)(
        65001, 0, units, (i32)got, (char *)st->typed, 4096, 0, 0);
    st->typed_at = 0;
    st->typed_end = bytes > 0 ? (u32)bytes : 0;
    CALL(fn_SRWLock, ReleaseSRWLockExclusive)(&st->lock);
  }
}

static i64 do_write(void **iat, struct fd *f, const u8 *buf, u64 len,
                    i64 offset) {
  if (file_denied(f, 1))
    return -EBADF;
  if (f->kind == K_NULL)
    return (i64)len;
  if (f->kind == K_DIR)
    return -EISDIR;
  if (f->kind == K_MEMORY)
    return -EBADF;
  if (offset >= 0 && f->kind != K_FILE)
    return -ESPIPE;
  /* On synchronous file handles, both OVERLAPPED offset words set to
   * all ones ask Windows to select EOF as part of the write. Linux
   * pwrite on O_APPEND also appends but preserves the file position. */
  int append = f->kind == K_FILE && (f->flags & O_APPEND);
  i64 saved = 0;
  if (offset >= 0) {
    if (!CALL(fn_SetFilePointerEx, SetFilePointerEx)(f->handle, 0, &saved, 1))
      return -ESPIPE;
    if (!append &&
        !CALL(fn_SetFilePointerEx, SetFilePointerEx)(f->handle, offset, 0, 0))
      return errno_of(CALL(fn_GetLastError, GetLastError)());
  }
  u64 done = 0;
  u32 limit = 0x7fffffff;
  i64 result = 0;
  while (done < len) {
    u32 part = len - done > limit ? limit : (u32)(len - done);
    u32 put = 0;
    u64 at_end[4] = {0, 0, ~(u64)0, 0};
    if (!CALL(fn_WriteFile, WriteFile)(f->handle, buf + done, part, &put,
                                       append ? at_end : 0)) {
      result = errno_of(CALL(fn_GetLastError, GetLastError)());
      break;
    }
    done += put;
    if (put == 0) {
      if (f->kind == K_PIPE) {
        /* Preserve atomic writes through PIPE_BUF. Retry larger requests
         * in smaller pieces if the entire write would block. */
        if (part > 4096) {
          limit = part / 2;
          if (limit < 4096)
            limit = 4096;
          continue;
        }
        result = -EAGAIN;
      }
      break;
    }
  }
  if (offset >= 0)
    CALL(fn_SetFilePointerEx, SetFilePointerEx)(f->handle, saved, 0, 0);
  return done ? (i64)done : result;
}

struct iovec {
  u8 *base;
  u64 len;
};

/* A short writev to a pipe is one write, so that threads' lines don't mix. */
static i64 pipe_vector(void **iat, struct fd *f, struct iovec *v, i64 count);

static i64 do_vector(void **iat, struct fd *f, struct iovec *v, i64 count,
                     i64 offset, int writing) {
  if (file_denied(f, writing))
    return -EBADF;
  i64 total = 0;
  for (i64 i = 0; i < count; i++) {
    i64 r = writing ? do_write(iat, f, v[i].base, v[i].len, offset)
                    : do_read(iat, f, v[i].base, v[i].len, offset);
    if (r < 0)
      return total ? total : r;
    total += r;
    if (offset >= 0 && !(writing && (f->flags & O_APPEND))) {
      if (r > 0x7fffffffffffffffLL - offset)
        return total;
      offset += r;
    }
    if ((u64)r < v[i].len)
      break;
  }
  return total;
}

/* ------------------------------------------------------------------ metadata
 */
struct by_handle {
  u32 attributes;
  u64 created, accessed, written; /* FILETIME, as two u32 each; read below */
  u32 volume, size_high, size_low, links, index_high, index_low;
};

/* BY_HANDLE_FILE_INFORMATION, read by offset to avoid padding questions. */
static u32 rd32(const u8 *p) {
  return p[0] | p[1] << 8 | p[2] << 16 | (u32)p[3] << 24;
}
static u64 rd64(const u8 *p) { return rd32(p) | (u64)rd32(p + 4) << 32; }
static void wr16(u8 *p, u32 v) {
  p[0] = (u8)v;
  p[1] = (u8)(v >> 8);
}
static void wr32(u8 *p, u32 v) {
  wr16(p, v);
  wr16(p + 2, v >> 16);
}
static void wr64(u8 *p, u64 v) {
  wr32(p, (u32)v);
  wr32(p + 4, (u32)(v >> 32));
}

#define UNIX_EPOCH 116444736000000000ull

struct meta {
  u64 dev, ino, nlink, size, atime, mtime, ctime, btime;
  u32 mode, rdev;
};

static i64 meta_of(void **iat, struct fd *f, struct meta *m) {
  zero(m, sizeof *m);
  if (f->kind != K_FILE && f->kind != K_DIR) {
    m->mode = f->kind == K_CONSOLE || f->kind == K_DEVICE || f->kind == K_NULL
                  ? 0020620
              : f->kind == K_SOCKET ? 0140777
              : f->kind == K_MEMORY ? 0100444
                                    : 0010600;
    if (f->kind == K_NULL) {
      m->mode = 0020666;
      m->rdev = 0x103; /* /dev/null, major 1 and minor 3 */
    }
    m->size = f->kind == K_MEMORY ? f->buffer->used : 0;
    m->nlink = 1;
    return 0;
  }
  u8 info[52];
  if (!CALL(fn_GetFileInformationByHandle,
            GetFileInformationByHandle)(f->handle, info))
    return errno_of(CALL(fn_GetLastError, GetLastError)());
  u32 attributes = rd32(info);
  m->btime = rd64(info + 4);
  m->atime = rd64(info + 12);
  m->mtime = rd64(info + 20);
  m->ctime = m->mtime;
  m->dev = rd32(info + 28);
  m->size = (u64)rd32(info + 32) << 32 | rd32(info + 36);
  m->nlink = rd32(info + 40);
  m->ino = (u64)rd32(info + 44) << 32 | rd32(info + 48);
  if (attributes & FILE_ATTRIBUTE_DIRECTORY)
    m->mode = 0040755;
  else
    m->mode = (attributes & FILE_ATTRIBUTE_READONLY) ? 0100444 : 0100644;
  return 0;
}

static void split_time(u64 filetime, i64 *sec, u32 *nsec) {
  /* Divide first so pre-1970 times keep a nonnegative fraction. */
  *sec = filetime ? (i64)(filetime / 10000000) - 11644473600LL : 0;
  *nsec = (u32)(filetime % 10000000) * 100;
}

static void fill_stat(u8 *out, struct meta *m) {
  zero(out, 144);
  wr64(out + 0, m->dev);
  wr64(out + 8, m->ino);
  wr64(out + 16, m->nlink);
  wr32(out + 24, m->mode);
  wr64(out + 40, m->rdev);
  wr64(out + 48, m->size);
  wr64(out + 56, 4096);
  wr64(out + 64, (m->size + 511) / 512);
  i64 s;
  u32 ns;
  split_time(m->atime, &s, &ns);
  wr64(out + 72, (u64)s);
  wr64(out + 80, ns);
  split_time(m->mtime, &s, &ns);
  wr64(out + 88, (u64)s);
  wr64(out + 96, ns);
  split_time(m->ctime, &s, &ns);
  wr64(out + 104, (u64)s);
  wr64(out + 112, ns);
}

static void fill_statx(u8 *out, struct meta *m) {
  zero(out, 256);
  wr32(out + 0, 0xfff); /* STATX_BASIC_STATS | STATX_BTIME */
  wr32(out + 4, 4096);
  wr32(out + 16, (u32)m->nlink);
  wr16(out + 28, m->mode);
  wr64(out + 32, m->ino);
  wr64(out + 40, m->size);
  wr64(out + 48, (m->size + 511) / 512);
  i64 s;
  u32 ns;
  split_time(m->atime, &s, &ns);
  wr64(out + 64, (u64)s);
  wr32(out + 72, ns);
  split_time(m->btime, &s, &ns);
  wr64(out + 80, (u64)s);
  wr32(out + 88, ns);
  split_time(m->ctime, &s, &ns);
  wr64(out + 96, (u64)s);
  wr32(out + 104, ns);
  split_time(m->mtime, &s, &ns);
  wr64(out + 112, (u64)s);
  wr32(out + 120, ns);
  wr32(out + 128, m->rdev >> 8);
  wr32(out + 132, m->rdev & 0xff);
  wr32(out + 136, (u32)(m->dev >> 8));
  wr32(out + 140, (u32)(m->dev & 0xff));
}

typedef u8(API *fn_CreateSymbolicLinkW)(const wchar *, const wchar *, u32);
typedef i32(API *fn_CreateHardLinkW)(const wchar *, const wchar *, void *);
typedef i32(API *fn_DeviceIoControl)(HANDLE, u32, void *, u32, void *, u32,
                                     u32 *, void *);

/* Resolve these optional APIs under the state lock. Keep just one module
 * reference for the lifetime of the runtime, including on lookup failure. */
static void *file_api(void **iat, struct state *st, const char *name) {
  if (!st->file_kernel)
    st->file_kernel = CALL(fn_LoadLibraryA, LoadLibraryA)("kernel32.dll");
  return st->file_kernel
             ? CALL(fn_GetProcAddress, GetProcAddress)(st->file_kernel, name)
             : 0;
}

/* Adapted from vromanov/rattle-windows 4ec6f62f81. A read-only handle
 * lacks the write access FlushFileBuffers requires. Retry by handle so
 * that a rename cannot redirect the flush to a different file. */
typedef HANDLE(API *fn_ReOpenFile)(HANDLE, u32, u32, u32);
static i64 flush_file(void **iat, struct state *st, struct fd *f) {
  if (CALL(fn_FlushFileBuffers, FlushFileBuffers)(f->handle))
    return 0;
  u32 e = CALL(fn_GetLastError, GetLastError)();
  if (e != 5 || (f->flags & O_ACCMODE))
    return errno_of(e);
  fn_ReOpenFile reopen = (fn_ReOpenFile)file_api(iat, st, "ReOpenFile");
  if (!reopen)
    return -EACCES;
  HANDLE writes = reopen(f->handle, GENERIC_WRITE, FILE_SHARE_ALL, 0);
  if (writes == INVALID_HANDLE)
    return errno_of(CALL(fn_GetLastError, GetLastError)());
  i64 result = CALL(fn_FlushFileBuffers, FlushFileBuffers)(writes)
                   ? 0
                   : errno_of(CALL(fn_GetLastError, GetLastError)());
  CALL(fn_CloseHandle, CloseHandle)(writes);
  return result;
}

/* A fresh handle starts at zero. Keep O_RDONLY on the returned handle
 * and request temporary write access by identity, never by path. */
static i64 truncate_open(void **iat, struct state *st, HANDLE h, u32 flags) {
  HANDLE writes = h;
  if (!(flags & O_ACCMODE)) {
    fn_ReOpenFile reopen = (fn_ReOpenFile)file_api(iat, st, "ReOpenFile");
    if (!reopen)
      return -EACCES;
    writes = reopen(h, GENERIC_WRITE, FILE_SHARE_ALL, 0);
    if (writes == INVALID_HANDLE)
      return errno_of(CALL(fn_GetLastError, GetLastError)());
  }
  i64 result = CALL(fn_SetEndOfFile, SetEndOfFile)(writes)
                   ? 0
                   : errno_of(CALL(fn_GetLastError, GetLastError)());
  if (writes != h)
    CALL(fn_CloseHandle, CloseHandle)(writes);
  return result;
}

/* std/src/fs/system.rt PATH_BYTES includes a terminating zero. */
#define LINK_PATH_BYTES 4096

static i64 make_link(void **iat, struct state *st, int symbolic, i64 srcfd,
                     const char *src, i64 dstfd, const char *dst) {
  i64 error;
  const wchar *dir = dir_base(st, dstfd, &error);
  if (error)
    return error;
  i64 n = win_path(iat, st, dst, dir, st->path_a);
  if (n < 0)
    return n;
  dir = dir_base(st, srcfd, &error);
  if (error)
    return error;
  if (symbolic && cstrlen(src) >= LINK_PATH_BYTES)
    return -ENAMETOOLONG;
  i64 m = symbolic ? convert_path(iat, st, src, dir, st->path_b)
                   : win_path(iat, st, src, dir, st->path_b);
  if (m < 0)
    return m;
  if (!symbolic) {
    fn_CreateHardLinkW hard =
        (fn_CreateHardLinkW)file_api(iat, st, "CreateHardLinkW");
    if (!hard)
      return -ENOSYS;
    if (hard(st->path_a, st->path_b, 0))
      return 0;
    u32 e = CALL(fn_GetLastError, GetLastError)();
    if (e == 3 && path_errno(iat, st->path_b, e) == -ENOTDIR)
      return -ENOTDIR;
    return path_errno(iat, st->path_a, e);
  }
  fn_CreateSymbolicLinkW sym =
      (fn_CreateSymbolicLinkW)file_api(iat, st, "CreateSymbolicLinkW");
  if (!sym)
    return -ENOSYS;

  /* Windows needs the target kind at creation. Probe a relative target
   * from the link's parent, but retain its original relative spelling. */
  wchar *probe = st->path_input;
  if (st->path_b[0] != '\\' && st->path_b[1] != ':') {
    while (n && st->path_a[n - 1] != '\\')
      n--;
    for (i64 i = 0; i < n; ++i)
      probe[i] = st->path_a[i];
    probe[n] = 0;
  } else
    n = 0;
  if (n + m >= PATH_UNITS)
    return -ENAMETOOLONG;
  wchar *target = probe + n;
  for (i64 i = 0; i <= m; ++i)
    target[i] = st->path_b[i];
  /* Strip only the parent's generated prefix. The probe can contain both
   * literal names and dot components. Resolve it into the other buffer. */
  if (n)
    probe = plain_path(probe);
  u32 attrs = 0xffffffffu;
  if (explicit_namespace(probe))
    attrs = CALL(fn_GetFileAttributesW, GetFileAttributesW)(probe);
  else if (resolve_exact(iat, st, st->path_b, probe) >= 0)
    attrs = CALL(fn_GetFileAttributesW, GetFileAttributesW)(st->path_b);
  u32 flags =
      attrs != 0xffffffffu && (attrs & FILE_ATTRIBUTE_DIRECTORY) ? 1 : 0;
  /* Permit unprivileged creation on hosts with Developer Mode enabled. */
  if (sym(st->path_a, target, flags | 2))
    return 0;
  u32 e = CALL(fn_GetLastError, GetLastError)();
  if (e == 87) {
    if (sym(st->path_a, target, flags))
      return 0;
    e = CALL(fn_GetLastError, GetLastError)();
  }
  return e == 1314 ? -EPERM : path_errno(iat, st->path_a, e);
}

/* Interpret a counted UTF-16 symbolic-link substitute name. PrintName is
 * display text and need not be the target followed by the OS. */
static i64 link_target(void **iat, struct state *st, u32 bytes, char *buf,
                       u64 cap) {
  const u8 *raw = (const u8 *)st->path_b;
  if (bytes < 8 || bytes > 16384)
    return -EIO;
  if (rd32(raw) != 0xa000000cu)
    return -EINVAL;
  u32 data = rd32(raw + 4) & 65535;
  if (data < 12 || data > bytes - 8)
    return -EIO;
  u32 off = rd32(raw + 8) & 65535, len = rd32(raw + 8) >> 16;
  if (!len || ((off | len) & 1) || off + len > data - 12)
    return -EIO;
  const wchar *name = st->path_b + 10 + off / 2;
  u32 units = len / 2;
  if (!(rd32(raw + 16) & 1)) {
    if (units < 7 || name[0] != '\\' || name[1] != '?' || name[2] != '?' ||
        name[3] != '\\' || (name[4] | 32) < 'a' || (name[4] | 32) > 'z' ||
        name[5] != ':' || name[6] != '\\')
      return -EINVAL;
    name += 4;
    units -= 4;
  }
  for (u32 i = 0; i < units; i++)
    if (!name[i])
      return -EIO;
  /* Even three bytes per UTF-16 unit fit in the other scratch path.
   * Convert before truncation: readlink can end inside a UTF-8 sequence. */
  char *text = (char *)st->path_a;
  i64 count = filename_bytes(name, units, text, sizeof st->path_a);
  if (count <= 0)
    return -EIO;
  if (!(rd32(raw + 16) & 1)) {
    text[1] = (char)(text[0] | 32);
    text[0] = '/';
  }
  if (!buf && !cap)
    return count; /* symlink_metadata can report the full size even if
                     unreadable */
  /* std::fs::read_link treats its second buffer as final. Never let a
   * prefix of an oversized external target masquerade as the full path. */
  if (count >= LINK_PATH_BYTES)
    return -ENAMETOOLONG;
  u64 used = (u64)count < cap ? (u64)count : cap;
  for (u64 i = 0; i < used; i++)
    buf[i] = text[i] == '\\' ? '/' : text[i];
  return (i64)used;
}

static i64 read_link_handle(void **iat, struct state *st, HANDLE h, char *buf,
                            u64 cap) {
  fn_DeviceIoControl ioctl =
      (fn_DeviceIoControl)file_api(iat, st, "DeviceIoControl");
  if (!ioctl)
    return -ENOSYS;
  u32 bytes = 0;
  /* FSCTL_GET_REPARSE_POINT */
  i32 ok = ioctl(h, 0x900a8, 0, 0, st->path_b, 16384, &bytes, 0);
  u32 e = ok ? 0 : CALL(fn_GetLastError, GetLastError)();
  if (!ok)
    return e == 4390 ? -EINVAL : errno_of(e);
  return link_target(iat, st, bytes, buf, cap);
}

static int same_text(const char *a, const char *b) {
  while (*a && *a == *b) {
    a++;
    b++;
  }
  return *a == *b;
}

/* std::env::current_exe reads this virtual link. Convert the complete
 * module name first, then copy exactly the requested prefix. */
typedef u32(API *fn_GetModuleFileNameW)(HANDLE, wchar *, u32);
static i64 program_path(void **iat, struct state *st, char *buf, u64 cap) {
  fn_GetModuleFileNameW get =
      (fn_GetModuleFileNameW)file_api(iat, st, "GetModuleFileNameW");
  u32 n = get ? get(0, st->path_a, PATH_UNITS) : 0;
  if (!n)
    return -ENOENT;
  if (n >= PATH_UNITS)
    return -ENAMETOOLONG;
  char *text = (char *)st->path_b;
  i64 length = linux_path(iat, st->path_a, text, sizeof st->path_b);
  if (length == -ERANGE || length >= LINK_PATH_BYTES)
    return -ENAMETOOLONG;
  if (length < 0)
    return length;
  u64 used = (u64)length < cap ? (u64)length : cap;
  for (u64 i = 0; i < used; ++i)
    buf[i] = text[i];
  return (i64)used;
}

static i64 read_link(void **iat, struct state *st, i64 dirfd, const char *path,
                     char *buf, u64 cap) {
  if (!cap)
    return -EINVAL;
  if (path && same_text(path, "/proc/self/exe"))
    return program_path(iat, st, buf, cap);
  i64 error;
  const wchar *dir = dir_base(st, dirfd, &error);
  if (error)
    return error;
  i64 n = win_path(iat, st, path, dir, st->path_a);
  if (n < 0)
    return n;
  HANDLE h = CALL(fn_CreateFileW, CreateFileW)(
      st->path_a, 0, FILE_SHARE_ALL, 0, 3,
      FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT, 0);
  if (h == INVALID_HANDLE)
    return path_errno(iat, st->path_a, CALL(fn_GetLastError, GetLastError)());
  i64 result = read_link_handle(iat, st, h, buf, cap);
  CALL(fn_CloseHandle, CloseHandle)(h);
  return result;
}

/* A DirEntry retains the parent handle. Its old pathname may now name a
 * different directory. Use NtOpenFile's RootDirectory for single children. */
static int entry_name(const char *path) {
  if (!path || !*path || same_text(path, ".") || same_text(path, ".."))
    return 0;
  for (; *path; ++path)
    if (*path == '/' || *path == '\\' || *path == ':')
      return 0;
  return 1;
}

struct nt_name {
  u16 bytes, capacity;
  wchar *data;
};
struct nt_attributes {
  u32 length;
  HANDLE parent;
  struct nt_name *name;
  u32 flags;
  void *security, *quality;
};
_Static_assert(sizeof(struct nt_name) == 16 &&
                   sizeof(struct nt_attributes) == 48,
               "Windows x64 object attributes");
typedef HANDLE(API *fn_GetModuleHandleA)(const char *);
typedef i32(API *fn_NtOpenFile)(HANDLE *, u32, struct nt_attributes *, u64 *,
                                u32, u32);
typedef u32(API *fn_RtlNtStatusToDosError)(i32);

static i64 open_entry(void **iat, struct state *st, HANDLE parent, i64 units,
                      int nofollow, HANDLE *result) {
  if (units > 0x7fff)
    return -ENAMETOOLONG;
  fn_GetModuleHandleA module =
      (fn_GetModuleHandleA)file_api(iat, st, "GetModuleHandleA");
  HANDLE nt = module ? module("ntdll.dll") : 0;
  if (!nt)
    return -ENOSYS;
  fn_NtOpenFile open =
      (fn_NtOpenFile)CALL(fn_GetProcAddress, GetProcAddress)(nt, "NtOpenFile");
  fn_RtlNtStatusToDosError translate = (fn_RtlNtStatusToDosError)CALL(
      fn_GetProcAddress, GetProcAddress)(nt, "RtlNtStatusToDosError");
  if (!open || !translate)
    return -ENOSYS;
  u16 bytes = (u16)(units * 2);
  struct nt_name name = {bytes, bytes, st->path_a};
  struct nt_attributes attrs = {
      sizeof attrs, parent, &name, 0x40 /* OBJ_CASE_INSENSITIVE */, 0, 0};
  u64 io_status[2];
  i32 status = open(result, FILE_READ_ATTRIBUTES | 0x100000 /* SYNCHRONIZE */,
                    &attrs, io_status, FILE_SHARE_ALL,
                    0x20 /* FILE_SYNCHRONOUS_IO_NONALERT */ |
                        (nofollow ? FILE_FLAG_OPEN_REPARSE_POINT : 0));
  return status < 0 ? errno_of(translate(status)) : 0;
}

/* Metadata of a path, relative to dirfd; or of dirfd itself with an empty path.
 */
static i64 meta_at(void **iat, struct state *st, i64 dirfd, const char *path,
                   u64 flags, struct meta *m) {
  if (path && same_text(path, "/dev/null")) {
    struct fd device = {.kind = K_NULL};
    return meta_of(iat, &device, m);
  }
  if ((flags & AT_EMPTY_PATH) && path && path[0] == 0) {
    struct fd *f = fd_of(st, dirfd);
    if (!f)
      return -EBADF;
    return meta_of(iat, f, m);
  }
  i64 error;
  const wchar *base = dir_base(st, dirfd, &error);
  if (error)
    return error;
  int relative = base && entry_name(path);
  /* A literal NT child is relative to the retained directory handle.
   * Probing a bare DOS name would instead ask about the process cwd. */
  i64 len = relative ? convert_path(iat, st, path, 0, st->path_a)
                     : win_path(iat, st, path, base, st->path_a);
  if (len < 0)
    return len;
  int may_be_link = (flags & 0x100) != 0; /* AT_SYMLINK_NOFOLLOW */
  HANDLE h;
  if (relative) {
    error =
        open_entry(iat, st, st->fds[(i32)dirfd].handle, len, may_be_link, &h);
    if (error)
      return error;
  } else {
    may_be_link = may_be_link && is_link_at(iat, st->path_a);
    h = CALL(fn_CreateFileW, CreateFileW)(
        st->path_a, FILE_READ_ATTRIBUTES, FILE_SHARE_ALL, 0, 3,
        FILE_FLAG_BACKUP_SEMANTICS |
            (may_be_link ? FILE_FLAG_OPEN_REPARSE_POINT : 0),
        0);
    if (h == INVALID_HANDLE)
      return path_errno(iat, st->path_a, CALL(fn_GetLastError, GetLastError)());
  }
  struct fd tmp;
  zero(&tmp, sizeof tmp);
  tmp.handle = h;
  tmp.kind = K_FILE;
  i64 r = meta_of(iat, &tmp, m);
  if (r == 0 && may_be_link && is_link(iat, h)) {
    m->mode = 0120777;
    /* Windows reports zero for the file size of a symbolic link. */
    i64 bytes = read_link_handle(iat, st, h, 0, 0);
    if (bytes >= 0)
      m->size = (u64)bytes;
  }
  CALL(fn_CloseHandle, CloseHandle)(h);
  return r;
}

typedef i32(API *fn_SetFileInformationByHandle)(HANDLE, i32, const void *, u32);
typedef void(API *fn_GetSystemTimePreciseAsFileTime)(u64 *);

/* Adapt vromanov/rattle-windows ac1b43c499. After access denied,
 * check and remove the same object. Never clear a shared read-only
 * attribute or follow a directory link to its target. */
static i64 remove_denied(void **iat, struct state *st, int dir) {
  HANDLE h = CALL(fn_CreateFileW, CreateFileW)(
      st->path_a, 0x10000 /* DELETE */ | FILE_READ_ATTRIBUTES, FILE_SHARE_ALL,
      0, 3, FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT, 0);
  if (h == INVALID_HANDLE)
    return errno_of(CALL(fn_GetLastError, GetLastError)());
  u32 info[2] = {0};
  i64 result = -EACCES;
  if (!CALL(fn_GetFileInformationByHandleEx,
            GetFileInformationByHandleEx)(h, 9, info, sizeof info)) {
    result = errno_of(CALL(fn_GetLastError, GetLastError)());
  } else {
    int folder = (info[0] & FILE_ATTRIBUTE_DIRECTORY) != 0;
    int link = leads_on(info[0], info[1]);
    if (dir && (!folder || link))
      result = -ENOTDIR;
    else if (!dir && folder && !link)
      result = -EISDIR;
    else if ((info[0] & FILE_ATTRIBUTE_READONLY) || (folder && link)) {
      fn_SetFileInformationByHandle set =
          (fn_SetFileInformationByHandle)file_api(iat, st,
                                                  "SetFileInformationByHandle");
      /* FileDispositionInfoEx: DELETE | POSIX_SEMANTICS |
       * IGNORE_READONLY_ATTRIBUTE */
      u32 flags = 1 | 2 | 0x10;
      if (set)
        result = set(h, 21, &flags, sizeof flags)
                     ? 0
                     : errno_of(CALL(fn_GetLastError, GetLastError)());
    }
  }
  CALL(fn_CloseHandle, CloseHandle)(h);
  return result;
}

/* A directory symlink or junction is a link for rename and O_NOFOLLOW.
 * Propagate tag lookup errors to the caller. */
static i64 real_directory(void **iat, const wchar *path, u32 attrs) {
  if (!(attrs & FILE_ATTRIBUTE_DIRECTORY))
    return 0;
  if (!(attrs & FILE_ATTRIBUTE_REPARSE_POINT))
    return 1;
  HANDLE h = CALL(fn_CreateFileW, CreateFileW)(
      path, FILE_READ_ATTRIBUTES, FILE_SHARE_ALL, 0, 3,
      FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT, 0);
  if (h == INVALID_HANDLE)
    return errno_of(CALL(fn_GetLastError, GetLastError)());
  u32 info[2] = {0};
  i64 result;
  if (!CALL(fn_GetFileInformationByHandleEx,
            GetFileInformationByHandleEx)(h, 9, info, sizeof info))
    result = errno_of(CALL(fn_GetLastError, GetLastError)());
  else
    result =
        (info[0] & FILE_ATTRIBUTE_DIRECTORY) && !leads_on(info[0], info[1]);
  CALL(fn_CloseHandle, CloseHandle)(h);
  return result;
}

/* Adapt vromanov/rattle-windows ac1b43c499. MoveFileExW may replace a
 * file with a directory, so reject mismatches before asking it to move.
 * The fallback replaces an existing name in one filesystem operation.
 * Never unlink the destination first. Both paths are under st->lock. */
static i64 rename_name(void **iat, struct state *st, int replace, u32 units) {
  u32 from = CALL(fn_GetFileAttributesW, GetFileAttributesW)(st->path_a);
  u32 to = CALL(fn_GetFileAttributesW, GetFileAttributesW)(st->path_b);
  int both = from != 0xffffffffu && to != 0xffffffffu;
  if (replace && both) {
    i64 source = real_directory(iat, st->path_a, from);
    if (source < 0)
      return source;
    i64 target = real_directory(iat, st->path_b, to);
    if (target < 0)
      return target;
    if (source != target)
      return source ? -ENOTDIR : -EISDIR;
  }
  if (CALL(fn_MoveFileExW, MoveFileExW)(st->path_a, st->path_b, replace | 2))
    return 0;
  u32 e = CALL(fn_GetLastError, GetLastError)();
  if (e == 3 || e == 87) {
    /* ReFS can report ERROR_INVALID_PARAMETER for this case. */
    wchar *path = from == 0xffffffffu ? st->path_a : st->path_b;
    if (path_errno(iat, path, 3) == -ENOTDIR)
      return -ENOTDIR;
  }
  if (e != 5 || !replace || !both)
    return errno_of(e);
  fn_SetFileInformationByHandle set = (fn_SetFileInformationByHandle)file_api(
      iat, st, "SetFileInformationByHandle");
  if (!set)
    return -EACCES;
  HANDLE h = CALL(fn_CreateFileW, CreateFileW)(
      st->path_a, 0x10000 /* DELETE */, FILE_SHARE_ALL, 0, 3,
      FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT, 0);
  if (h == INVALID_HANDLE)
    return -EACCES;
  /* x64 FileRenameInfoEx. Replace with POSIX semantics, allowing an
   * existing read-only destination without clearing its attributes. */
  u8 *info = (u8 *)st->rename_info;
  zero(info, 24 + 2 * units);
  wr32(info, 1 | 2 | ((to & FILE_ATTRIBUTE_READONLY) ? 0x40 : 0));
  wr32(info + 16, 2 * units);
  for (u32 i = 0; i <= units; i++)
    wr16(info + 20 + 2 * i, st->path_b[i]);
  i64 result = 0;
  if (!set(h, 22, info, 24 + 2 * units))
    result =
        CALL(fn_GetLastError, GetLastError)() == 145 ? -ENOTEMPTY : -EACCES;
  CALL(fn_CloseHandle, CloseHandle)(h);
  return result;
}

static HANDLE open_attributes(void **iat, const wchar *path) {
  return CALL(fn_CreateFileW, CreateFileW)(path, FILE_READ_ATTRIBUTES | 0x100,
                                           FILE_SHARE_ALL, 0, 3,
                                           FILE_FLAG_BACKUP_SEMANTICS, 0);
}

/* Sets a file's access and write times from Linux's two timespecs, or without
   them, whether it's read-only from `mode`. */
static i64 change_attributes(void **iat, struct state *st, HANDLE h,
                             const u8 *encoded, u32 mode) {
  /* File::set_times provides a byte slice with no alignment guarantee. */
  i64 times[4];
  if (encoded)
    for (unsigned i = 0; i < 4; ++i)
      times[i] = (i64)rd64(encoded + 8 * i);
  if (encoded && times[1] == 0x3ffffffe && times[3] == 0x3ffffffe)
    return 0;
  fn_SetFileInformationByHandle set = (fn_SetFileInformationByHandle)file_api(
      iat, st, "SetFileInformationByHandle");
  if (!set)
    return -ENOSYS;
  /* FILE_BASIC_INFO: created, accessed, written, changed, attributes; 0 leaves
   * one as it is. */
  u64 info[5] = {0, 0, 0, 0, 0};
  if (encoded) {
    u64 now = 0;
    for (u32 i = 0; i < 2; i++) {
      i64 seconds = times[2 * i], nanos = times[2 * i + 1];
      if (nanos == 0x3ffffffe)
        continue;                /* UTIME_OMIT */
      if (nanos == 0x3fffffff) { /* UTIME_NOW */
        if (!now)
          CALL(fn_GetSystemTimePreciseAsFileTime,
               GetSystemTimePreciseAsFileTime)(&now);
        info[1 + i] = now;
        continue;
      }
      if (nanos < 0 || nanos >= 1000000000)
        return -EINVAL;
      /* FILE_BASIC_INFO uses signed 100 ns ticks. Zero means preserve. */
      u64 fraction = (u64)nanos / 100;
      if (seconds < -11644473600LL ||
          seconds > (i64)((0x7fffffffffffffffULL - fraction) / 10000000) -
                        11644473600LL)
        return -ERANGE;
      info[1 + i] = (u64)(seconds + 11644473600LL) * 10000000 + fraction;
      if (!info[1 + i])
        return -ERANGE;
    }
  } else {
    u8 now[52];
    if (!CALL(fn_GetFileInformationByHandle, GetFileInformationByHandle)(h,
                                                                         now))
      return errno_of(CALL(fn_GetLastError, GetLastError)());
    u32 attributes = rd32(now);
    if (attributes & FILE_ATTRIBUTE_DIRECTORY)
      return 0;
    attributes = mode & 0222 ? attributes & ~FILE_ATTRIBUTE_READONLY
                             : attributes | FILE_ATTRIBUTE_READONLY;
    info[4] = attributes ? attributes : 0x80; /* FILE_ATTRIBUTE_NORMAL */
  }
  return set(h, 0, info, 40) ? 0
                             : errno_of(CALL(fn_GetLastError, GetLastError)());
}

/* ------------------------------------------------------------------
 * directories */
/* getdents64 from FILE_ID_BOTH_DIR_INFO (class 10). Entries that don't fit stay
 * for the next call. */
static i64 do_getdents(void **iat, struct fd *f, u8 *out, u64 size) {
  if (f->kind != K_DIR || !f->buffer)
    return -ENOTDIR;
  u64 put = 0;
  for (;;) {
    if (f->buffer->at >= f->buffer->used) {
      if (f->buffer->done)
        break;
      zero(f->buffer->data, DIR_BUFFER);
      i32 restart = f->buffer->used == 0 && f->buffer->at == 0;
      if (!CALL(fn_GetFileInformationByHandleEx, GetFileInformationByHandleEx)(
              f->handle, restart ? 11 : 10, f->buffer->data, DIR_BUFFER)) {
        u32 e = CALL(fn_GetLastError, GetLastError)();
        if (e == 18) {
          f->buffer->done = 1;
          break;
        } /* ERROR_NO_MORE_FILES */
        return put ? (i64)put : errno_of(e);
      }
      f->buffer->used = DIR_BUFFER;
      f->buffer->at = 0;
    }
    u8 *e = f->buffer->data + f->buffer->at;
    u32 next = rd32(e);
    u32 attributes = rd32(e + 56);
    u32 name_bytes = rd32(e + 60);
    u64 file_id = rd64(e + 96);
    const wchar *name = (const wchar *)(e + 104);
    char utf8[1024];
    i64 n = filename_bytes(name, name_bytes / 2, utf8, sizeof utf8 - 1);
    if (n < 0)
      return put ? (i64)put : -ENAMETOOLONG;
    u64 reclen = (19 + (u64)n + 1 + 7) & ~7ull;
    if (put + reclen > size) {
      if (put == 0)
        return -EINVAL;
      break;
    }
    u8 *d = out + put;
    zero(d, reclen);
    wr64(d, file_id ? file_id : 1);
    wr64(d + 8, put + reclen);
    wr16(d + 16, (u32)reclen);
    /* A reparse point has its tag where others have the size of their extended
       attributes. A link isn't a folder, or what deletes a folder with all in
       it would go on where the link leads. */
    d[18] = leads_on(attributes, rd32(e + 64)) ? 10
            : (attributes & FILE_ATTRIBUTE_DIRECTORY)
                ? 4
                : 8; /* DT_LNK, DT_DIR, DT_REG */
    for (i32 i = 0; i < n; i++)
      d[19 + i] = (u8)utf8[i];
    put += reclen;
    if (next == 0)
      f->buffer->at = f->buffer->used;
    else
      f->buffer->at += next;
  }
  return (i64)put;
}

static i64 pipe_vector(void **iat, struct fd *f, struct iovec *v, i64 count) {
  if (file_denied(f, 1))
    return -EBADF;
  u8 whole[4096];
  u64 total = 0, at = 0;
  for (i64 i = 0; i < count; i++)
    total += v[i].len;
  if (total > sizeof whole)
    return do_vector(iat, f, v, count, -1, 1);
  for (i64 i = 0; i < count; i++)
    for (u64 k = 0; k < v[i].len; k++)
      whole[at++] = v[i].base[k];
  return do_write(iat, f, whole, at, -1);
}

/* ------------------------------------------------------------------ sockets */
/* Winsock, loaded when a program makes its first socket. A socket's calls run
 * without the lock, as they may block. */
enum {
  N_WSASocketW,
  N_bind,
  N_listen,
  N_accept,
  N_connect,
  N_send,
  N_recv,
  N_sendto,
  N_recvfrom,
  N_shutdown,
  N_getsockname,
  N_getpeername,
  N_getsockopt,
  N_setsockopt,
  N_ioctlsocket,
  N_WSAPoll,
  N_closesocket,
  N_WSAGetLastError,
  N_WSADuplicateSocketW,
  N_WSAIoctl,
  N_SetHandleInformation,
  N_COUNT
};

typedef i32(API *fn_WSAStartup)(u32, void *);
typedef HANDLE(API *fn_WSASocketW)(i32, i32, i32, void *, u32, u32);
typedef i32(API *fn_with_address)(HANDLE, const void *, i32);
typedef i32(API *fn_listen)(HANDLE, i32);
typedef HANDLE(API *fn_accept)(HANDLE, void *, i32 *);
typedef i32(API *fn_transfer)(HANDLE, void *, i32, i32);
typedef i32(API *fn_sendto)(HANDLE, const void *, i32, i32, const void *, i32);
typedef i32(API *fn_recvfrom)(HANDLE, void *, i32, i32, void *, i32 *);
typedef i32(API *fn_name)(HANDLE, void *, i32 *);
typedef i32(API *fn_getsockopt)(HANDLE, i32, i32, void *, i32 *);
typedef i32(API *fn_setsockopt)(HANDLE, i32, i32, const void *, i32);
typedef i32(API *fn_ioctlsocket)(HANDLE, i32, u32 *);
typedef i32(API *fn_WSAPoll)(void *, u32, i32);
typedef i32(API *fn_WSADuplicateSocketW)(HANDLE, u32, void *);
typedef i32(API *fn_WSAIoctl)(HANDLE, u32, const void *, u32, void *, u32,
                              u32 *, void *, void *);
typedef i32(API *fn_SetHandleInformation)(HANDLE, u32, u32);
typedef u32(API *fn_GetNetworkParams)(void *, u32 *);
typedef void(API *fn_Sleep)(u32);

#define NET(type, name) ((type)(st->net[N_##name]))
#define WSAEWOULDBLOCK 10035
#define WSAEMSGSIZE 10040
#define O_NONBLOCK 0x800
#define SOCK_NONBLOCK 0x800

static i64 net_error(u32 e) {
  switch (e) {
  case 10004:
    return -4;
  case 10009:
    return -9;
  case 10013:
    return -13;
  case 10014:
    return -14;
  case 10022:
    return -22;
  case 10024:
    return -24;
  case 10035:
    return -11;
  case 10036:
    return -115;
  case 10037:
    return -114;
  case 10038:
    return -88;
  case 10039:
    return -89;
  case 10040:
    return -90;
  case 10041:
    return -91;
  case 10042:
    return -92;
  case 10043:
    return -93;
  case 10044:
    return -94;
  case 10045:
    return -95;
  case 10046:
    return -96;
  case 10047:
    return -97;
  case 10048:
    return -98;
  case 10049:
    return -99;
  case 10050:
    return -100;
  case 10051:
    return -101;
  case 10052:
    return -102;
  case 10053:
    return -103;
  case 10054:
    return -104;
  case 10055:
    return -105;
  case 10056:
    return -106;
  case 10057:
    return -107;
  case 10058:
    return -32;
  case 10060:
    return -110;
  case 10061:
    return -111;
  case 10064:
    return -112;
  case 10065:
    return -113;
  default:
    return -EIO;
  }
}

static i64 net_failed(struct state *st) {
  return net_error(NET(fn_GetLastError, WSAGetLastError)());
}

/* Under the lock. */
static i64 net_start(void **iat, struct state *st) {
  if (st->net[N_COUNT - 1])
    return 0;
  HANDLE ws = CALL(fn_LoadLibraryA, LoadLibraryA)("ws2_32.dll");
  HANDLE kernel = CALL(fn_LoadLibraryA, LoadLibraryA)("kernel32.dll");
  if (!ws || !kernel)
    return -97;
  /* The names, in the order of the enum, each ended by a zero. */
  const char *name =
      "WSASocketW\0bind\0listen\0accept\0connect\0send\0recv\0sendto\0recvfrom"
      "\0shutdown\0"
      "getsockname\0getpeername\0getsockopt\0setsockopt\0ioctlsocket\0WSAPoll\0"
      "closesocket\0"
      "WSAGetLastError\0WSADuplicateSocketW\0WSAIoctl\0SetHandleInformation\0";
  fn_WSAStartup start =
      (fn_WSAStartup)CALL(fn_GetProcAddress, GetProcAddress)(ws, "WSAStartup");
  u8 data[512];
  if (!start || start(0x0202, data))
    return -97;
  void *found[N_COUNT];
  for (u32 i = 0; i < N_COUNT; i++) {
    found[i] = CALL(fn_GetProcAddress,
                    GetProcAddress)(i == N_COUNT - 1 ? kernel : ws, name);
    if (!found[i])
      return -97;
    name += cstrlen(name) + 1;
  }
  for (u32 i = 0; i < N_COUNT; i++)
    st->net[i] = found[i];
  return 0;
}

/* Linux's AF_INET6 is 10, Windows' 23. The rest of an address is the same. */
static i64 address_in(const u8 *from, i64 size, u8 *to) {
  size = (i32)size;
  if (!from)
    return -14;
  if (size < 2 || size > 128)
    return -EINVAL;
  for (i64 i = 0; i < size; i++)
    to[i] = from[i];
  u32 family = to[0] | to[1] << 8;
  if (family == 10)
    wr16(to, 23);
  else if (family != 2 && family != 0)
    return -97;
  return 0;
}

static void address_out(u8 *from, i32 size, u8 *to, i32 *room) {
  if (!to || !room)
    return;
  if ((from[0] | from[1] << 8) == 23)
    wr16(from, 10);
  if (from[0] == 0)
    size = 0; /* a stream's peer: Linux gives no address */
  for (i32 i = 0; i < size && i < *room; i++)
    to[i] = from[i];
  *room = size;
}

/* Hold the descriptor lock until every alias reflects the new mode. */
static void share_status(struct state *st, struct fd *f, u32 mask, u32 bits) {
  struct fd *member = f;
  do {
    member->flags = (member->flags & ~mask) | (bits & mask);
    if (!member->next_alias)
      break;
    member = &st->fds[member->next_alias - 1];
  } while (member != f);
}

/* Adapted from vromanov/rattle-windows dae7813e. Publish status only
 * after Windows has changed the mode of this end of the pipe. */
typedef i32(API *fn_SetNamedPipeHandleState)(HANDLE, u32 *, u32 *, u32 *);
static i64 resolve_pipe_query(void **iat, struct state *st) {
  if (!st->pipe_query) {
    fn_GetModuleHandleA module =
        (fn_GetModuleHandleA)file_api(iat, st, "GetModuleHandleA");
    HANDLE nt = module ? module("ntdll.dll") : 0;
    if (!nt || !(st->pipe_query = CALL(fn_GetProcAddress, GetProcAddress)(
                     nt, "NtQueryInformationFile")))
      return -ENOSYS;
  }
  return 0;
}
static i64 pipe_mode(void **iat, struct state *st, struct fd *f, u32 flags) {
  if (!((flags ^ f->flags) & O_NONBLOCK))
    return 0;
  fn_SetNamedPipeHandleState set =
      (fn_SetNamedPipeHandleState)file_api(iat, st, "SetNamedPipeHandleState");
  if (!set)
    return -ENOSYS;
  u32 mode = (flags & O_NONBLOCK) != 0;
  if (mode && (f->flags & O_WRONLY) && resolve_pipe_query(iat, st) < 0)
    return -ENOSYS;
  /* A synchronous mode change could wait for a pending read or write.
   * Its peer needs the descriptor lock. Reads must also stay nonblocking
   * until the last vector element if that is how they began. */
  CALL(fn_SRWLock, AcquireSRWLockExclusive)(&st->pipe_writer);
  for (struct pipe_transfer *p = st->transfers; p; p = p->next) {
    if (p->id == f->pipe_id) {
      CALL(fn_SRWLock, ReleaseSRWLockExclusive)(&st->pipe_writer);
      return -EBUSY;
    }
  }
  i64 error = set(f->handle, &mode, 0, 0)
                  ? 0
                  : errno_of(CALL(fn_GetLastError, GetLastError)());
  CALL(fn_SRWLock, ReleaseSRWLockExclusive)(&st->pipe_writer);
  if (error)
    return error;
  share_status(st, f, O_NONBLOCK, flags);
  return 0;
}

/* FILE_PIPE_LOCAL_INFORMATION (class 24), ten ULONG fields. Serialize
 * our nonblocking writers across the quota check and the whole transfer.
 * Byte-mode WriteFile alone may commit a prefix of a small request. */
typedef i32(API *fn_PipeQuery)(HANDLE, void *, void *, u32, u32);
static i64 pipe_room(struct state *st, HANDLE h, i64 nr, i64 data, i64 count) {
  u64 length = (u64)count;
  if (nr != 1) {
    struct iovec *v = (struct iovec *)data;
    length = 0;
    for (i64 i = 0; i < count; ++i) {
      if (v[i].len > 4096 - length)
        return 0;
      length += v[i].len;
    }
  }
  if (!length || length > 4096)
    return 0;
  u64 status[2] = {0};
  u32 info[10] = {0};
  if (!st->pipe_query)
    return -ENOSYS;
  i32 rc = ((fn_PipeQuery)st->pipe_query)(h, status, info, sizeof info, 24);
  if (rc || info[8] != 3) /* FILE_PIPE_CONNECTED_STATE */
    return -EPIPE;
  return info[7] < length ? -EAGAIN : 0; /* WriteQuotaAvailable */
}

static i64 set_nonblocking(struct state *st, HANDLE s, u32 on) {
  return NET(fn_ioctlsocket, ioctlsocket)(s, (i32)0x8004667e, &on)
             ? net_failed(st)
             : 0;
}

static i64 socket_mode(struct state *st, struct fd *f, u32 on) {
  i64 result = set_nonblocking(st, f->handle, on);
  if (!result)
    share_status(st, f, O_NONBLOCK, on ? O_NONBLOCK : 0);
  return result;
}

/* SIO_UDP_CONNRESET. As in vromanov/rattle-windows ac1b43c499,
 * request port-unreachable reports only with a default peer. This is
 * best effort since the socket may already have connected. */
static void udp_reports(struct state *st, HANDLE s, u32 on) {
  u32 got;
  NET(fn_WSAIoctl, WSAIoctl)(s, 0x9800000c, &on, 4, 0, 0, &got, 0, 0);
}

static i64 do_socket(void **iat, struct state *st, i64 family, i64 kind,
                     i64 protocol) {
  family = (i32)family;
  kind = (i32)kind;
  if (family != 2 && family != 10)
    return -97;
  i64 r = net_start(iat, st);
  if (r < 0)
    return r;
  /* Overlapped, and not inherited by a program that this one starts. */
  HANDLE s = NET(fn_WSASocketW, WSASocketW)(
      family == 10 ? 23 : 2, (i32)(kind & 0xf), (i32)protocol, 0, 0, 0x81);
  if (s == (HANDLE)(i64)-1)
    return net_failed(st);
  u32 off = 0;
  /* As on Linux, an IPv6 socket takes IPv4 too. */
  if (family == 10)
    NET(fn_setsockopt, setsockopt)(s, 41, 27, &off, 4);
  if ((kind & 0xf) == 2)
    udp_reports(st, s, 0);
  if ((kind & SOCK_NONBLOCK) && (r = set_nonblocking(st, s, 1)) < 0) {
    close_socket(st, s);
    return r;
  }
  r = new_fd(st, s, K_SOCKET, 2 | (u32)(kind & (O_NONBLOCK | O_CLOEXEC)));
  if (r < 0) {
    NET(fn_CloseHandle, closesocket)(s);
    return r;
  }
  st->fds[r].datagrams = (kind & 0xf) == 2;
  return r;
}

/* Linux's (level, option) as Windows' level << 16 | option, or 0. */
static u32 option_of(u32 level, u32 option) {
  switch (level << 8 | option) {
  case 0x102:
    return 0xffff0004;
  case 0x103:
    return 0xffff1008;
  case 0x104:
    return 0xffff1007;
  case 0x106:
    return 0xffff0020;
  case 0x107:
    return 0xffff1001;
  case 0x108:
    return 0xffff1002;
  case 0x109:
    return 0xffff0008;
  case 0x114:
    return 0xffff1006;
  case 0x115:
    return 0xffff1005;
  case 0x601:
    return 0x00060001;
  case 0x604:
    return 0x00060003;
  case 0x605:
    return 0x00060011;
  case 0x606:
    return 0x00060010;
  case 0x002:
    return 4;
  case 0x020:
    return 9;
  case 0x021:
    return 10;
  case 0x022:
    return 11;
  case 0x023:
    return 12;
  case 0x024:
    return 13;
  case 0x2910:
    return 0x00290004;
  case 0x2912:
    return 0x0029000a;
  case 0x2913:
    return 0x0029000b;
  case 0x2914:
    return 0x0029000c;
  case 0x2915:
    return 0x0029000d;
  case 0x291a:
    return 0x0029001b;
  default:
    return 0;
  }
}

static i64 do_setsockopt(struct state *st, struct fd *f, u32 level, u32 option,
                         const u8 *value, i64 size) {
  u32 o = option_of(level, option);
  size = (i32)size;
  if (!o || !value)
    return o ? -14 : -92;
  /* On Windows, SO_REUSEADDR lets two programs listen at one address; what
     Linux means by it for a stream, to bind again soon after a close, Windows
     always allows. */
  if (o == 0xffff0004 && !f->datagrams)
    return 0;
  u32 millis;
  if (o == 0xffff1006 || o == 0xffff1005) {
    if (size < 16)
      return -EINVAL;
    u64 seconds = rd64(value), micros = rd64(value + 8);
    if (micros >= 1000000)
      return -33;
    u64 all =
        seconds > 2000000 ? 2000000000 : seconds * 1000 + (micros + 999) / 1000;
    millis = (u32)all;
    value = (const u8 *)&millis;
    size = 4;
  }
  /* Windows may read more than it is told the value has, and so past the end of
   * the caller's memory. */
  if (size < 4)
    return -EINVAL;
  u8 whole[64];
  zero(whole, sizeof whole);
  if (size > 64)
    size = 64;
  for (i64 i = 0; i < size; i++)
    whole[i] = value[i];
  return NET(fn_setsockopt, setsockopt)(f->handle, (i32)(o >> 16),
                                        (i32)(o & 0xffff), whole, (i32)size)
             ? net_failed(st)
             : 0;
}

static i64 do_getsockopt(struct state *st, struct fd *f, u32 level, u32 option,
                         u8 *value, i32 *room) {
  u32 o = option_of(level, option);
  if (!o || !value || !room)
    return o ? -14 : -92;
  u8 got[16];
  zero(got, 16);
  i32 size = 4;
  if (NET(fn_getsockopt, getsockopt)(f->handle, (i32)(o >> 16),
                                     (i32)(o & 0xffff), got, &size))
    return net_failed(st);
  size = 4;
  u32 v = rd32(got);
  if (o == 0xffff1007)
    wr32(got, v ? (u32)-net_error(v) : 0);
  if (o == 0xffff1006 || o == 0xffff1005) {
    wr64(got, v / 1000);
    wr64(got + 8, (u64)(v % 1000) * 1000);
    size = 16;
  }
  for (i32 i = 0; i < size && i < *room; i++)
    value[i] = got[i];
  if (size < *room)
    *room = size;
  return 0;
}

#define POLL_MOST 1024

struct wsapoll {
  HANDLE socket;
  u16 events, revents;
};

/* Build an unnamed stream over two private loopback sockets. No user bytes
 * are sent before we have matched the accepted peer to our own local port.
 * Never wait for Winsock while holding the process descriptor lock. */
static i64 stream_pair(void **iat, struct state *st, i32 family, i32 kind,
                       i32 protocol, u8 *out) {
  if (family != 1 || (kind & ~(SOCK_NONBLOCK | O_CLOEXEC)) != 1 || protocol)
    return -97;
  if (!out)
    return -14;
  CALL(fn_SRWLock, AcquireSRWLockExclusive)(&st->lock);
  i64 r = net_start(iat, st);
  CALL(fn_SRWLock, ReleaseSRWLockExclusive)(&st->lock);
  if (r < 0)
    return r;

  HANDLE invalid = (HANDLE)(i64)-1;
  HANDLE listener = invalid, client = invalid, server = invalid;
  u8 local[16] = {2, 0, 0, 0, 127, 0, 0, 1};
  u8 remote[16], bound[16];
  u32 on = 1, mode = !!(kind & SOCK_NONBLOCK);
  i32 size = sizeof remote;
  listener = NET(fn_WSASocketW, WSASocketW)(2, 1, 0, 0, 0, 0x81);
  if (listener == invalid)
    return net_failed(st);
  client = NET(fn_WSASocketW, WSASocketW)(2, 1, 0, 0, 0, 0x81);
  if (client == invalid)
    goto failed;
  /* SO_EXCLUSIVEADDRUSE on both ends, ephemeral ports, no wildcard bind. */
  if (NET(fn_setsockopt, setsockopt)(listener, 0xffff, -5, &on, 4) ||
      NET(fn_setsockopt, setsockopt)(client, 0xffff, -5, &on, 4) ||
      NET(fn_with_address, bind)(listener, local, sizeof local) ||
      NET(fn_with_address, bind)(client, local, sizeof local) ||
      NET(fn_name, getsockname)(listener, remote, &size) ||
      NET(fn_listen, listen)(listener, 1) ||
      NET(fn_ioctlsocket, ioctlsocket)(listener, (i32)0x8004667e, &on) ||
      NET(fn_ioctlsocket, ioctlsocket)(client, (i32)0x8004667e, &on))
    goto failed;
  if (NET(fn_with_address, connect)(client, remote, size)) {
    r = net_failed(st);
    if (r != -EAGAIN)
      goto cleanup;
  }
  /* A writable client need not have reached the accept queue. Wait for
   * the listener even when connect completed immediately. */
  struct wsapoll poll = {listener, 0x100, 0};
  i32 n = NET(fn_WSAPoll, WSAPoll)(&poll, 1, 5000);
  if (n < 0)
    goto failed;
  if (!n || !(poll.revents & 0x100)) {
    r = n ? -EIO : -110;
    goto cleanup;
  }
  size = sizeof bound;
  if (NET(fn_name, getpeername)(client, bound, &size))
    goto failed;
  r = -EIO;
  if (size != 16)
    goto cleanup;
  for (u32 i = 0; i < 8; i++)
    if (bound[i] != remote[i])
      goto cleanup;
  size = sizeof bound;
  if (NET(fn_name, getsockname)(client, bound, &size))
    goto failed;
  i32 peer_size = sizeof remote;
  server = NET(fn_accept, accept)(listener, remote, &peer_size);
  if (server == invalid)
    goto failed;
  r = -EIO;
  if (size != 16 || peer_size != 16)
    goto cleanup;
  for (u32 i = 0; i < 8; i++)
    if (bound[i] != remote[i])
      goto cleanup;
  if (!NET(fn_SetHandleInformation, SetHandleInformation)(server, 1, 0))
    goto cleanup;
  if (NET(fn_ioctlsocket, ioctlsocket)(client, (i32)0x8004667e, &mode) ||
      NET(fn_ioctlsocket, ioctlsocket)(server, (i32)0x8004667e, &mode))
    goto failed;

  CALL(fn_SRWLock, AcquireSRWLockExclusive)(&st->lock);
  u32 flags = O_RDWR | (kind & (O_NONBLOCK | O_CLOEXEC));
  i64 first =
      st->next_pair == (u64)-2 ? -EMFILE : new_fd(st, client, K_SOCKET, flags);
  i64 second = first < 0 ? first : new_fd(st, server, K_SOCKET, flags);
  if (second < 0) {
    if (first >= 0)
      zero(&st->fds[first], sizeof(struct fd));
    r = second;
  } else {
    /* Endpoint IDs differ only in bit zero. Duplicates keep the same ID. */
    st->next_pair += 2;
    st->fds[first].endpoint = st->next_pair;
    st->fds[second].endpoint = st->next_pair | 1;
    wr32(out, (u32)first);
    wr32(out + 4, (u32)second);
    client = server = invalid;
    r = 0;
  }
  CALL(fn_SRWLock, ReleaseSRWLockExclusive)(&st->lock);
  goto cleanup;
failed:
  r = net_failed(st);
cleanup:
  if (server != invalid)
    close_socket(st, server);
  if (client != invalid)
    close_socket(st, client);
  close_socket(st, listener);
  return r;
}

static i64 duplicate_handle(void **iat, struct state *st, struct fd *f,
                            HANDLE *out) {
  HANDLE h = 0;
  if (f->kind == K_SOCKET) {
    u8 info[640];
    if (NET(fn_WSADuplicateSocketW, WSADuplicateSocketW)(
            f->handle, CALL(fn_GetCurrentProcessId, GetCurrentProcessId)(),
            info))
      return net_failed(st);
    h = NET(fn_WSASocketW, WSASocketW)(-1, -1, -1, info, 0, 0x81);
    if (h == INVALID_HANDLE)
      return net_failed(st);
  } else if (f->kind != K_NULL && f->handle) {
    HANDLE self = CALL(fn_GetCurrentProcess, GetCurrentProcess)();
    if (!CALL(fn_DuplicateHandle, DuplicateHandle)(self, f->handle, self, &h, 0,
                                                   0, 2))
      return errno_of(CALL(fn_GetLastError, GetLastError)());
  }
  *out = h;
  return 0;
}

/* Adapt vromanov/rattle-windows 5da766f4. Query both ends using the
 * same FILE_PIPE_LOCAL_INFORMATION as the nonblocking write path. */
struct poll_target {
  HANDLE pipe;
  u32 writer, socket_index;
};
typedef i32(API *fn_Counter)(u64 *);

static u32 pipe_ready(struct state *st, struct poll_target *target, u32 want) {
  u64 status[2] = {0};
  u32 info[10] = {0};
  u32 rc = ((fn_PipeQuery)st->pipe_query)(target->pipe, status, info,
                                          sizeof info, 24);
  if (rc && rc != 0xc00000b0u && rc != 0xc00000b1u && rc != 0xc000014bu)
    return 8;
  int gone = rc || info[8] != 3;
  if (target->writer)
    return gone ? 8 : info[7] >= 4096 ? want & 4 : 0;
  return (gone ? 16 : 0) | (info[5] ? want & 1 : 0);
}

static i64 do_poll(void **iat, struct state *st, u8 *entries, u64 count,
                   i64 timeout) {
  timeout = (i32)timeout;
  if (count > POLL_MOST)
    return -EINVAL;
  struct wsapoll few[16], *w = few;
  struct poll_target local[16], *targets = local;
  if (count > 16) {
    w = CALL(fn_VirtualAlloc, VirtualAlloc)(
        0, count * (sizeof(*w) + sizeof(*targets)), 0x3000, 4);
    if (!w)
      return -ENOMEM;
    targets = (struct poll_target *)(w + count);
  }
  zero(targets, count * sizeof(*targets));
  i64 result = 0, files = 0;
  u32 sockets = 0, pipes = 0, kept = 0;
  u64 start = 0, frequency = 0;
  CALL(fn_SRWLock, AcquireSRWLockExclusive)(&st->lock);
  for (u64 i = 0; i < count; i++) {
    u8 *e = entries + 8 * i;
    i32 fd = (i32)rd32(e);
    u32 want = e[4] | e[5] << 8, now = 0;
    struct fd *f = fd < 0 ? 0 : fd_of(st, fd);
    if (f && f->kind == K_SOCKET) {
      struct wsapoll *slot = &w[sockets++];
      slot->socket = f->handle;
      slot->events = (u16)((want & 1 ? 0x100 : 0) | (want & 4 ? 0x10 : 0));
      slot->revents = 0;
      targets[i].socket_index = sockets;
    } else if (f && f->kind == K_PIPE) {
      HANDLE h = 0;
      result = duplicate_handle(iat, st, f, &h);
      if (result < 0)
        break;
      targets[i].pipe = h;
      targets[i].writer = f->flags & O_WRONLY;
      pipes++;
    } else if (fd >= 0) {
      now = f ? want & 5 : 0x20;
      if (now)
        files++;
    }
    wr16(e + 6, now);
  }
  if (!result && pipes) {
    result = resolve_pipe_query(iat, st);
    /* A sliced wait must never poll a recycled socket on its next pass. */
    for (u32 i = 0; !result && i < sockets; i++) {
      struct fd original = {.kind = K_SOCKET, .handle = w[i].socket};
      result = duplicate_handle(iat, st, &original, &w[i].socket);
      if (!result)
        kept++;
    }
  }
  CALL(fn_SRWLock, ReleaseSRWLockExclusive)(&st->lock);
  if (result < 0)
    goto done;
  if (pipes && timeout > 0 && !files &&
      (!CALL(fn_Counter, QueryPerformanceFrequency)(&frequency) || !frequency ||
       !CALL(fn_Counter, QueryPerformanceCounter)(&start))) {
    result = -EIO;
    goto done;
  }
  for (u32 slice = 1;; slice = slice < 16 ? slice * 2 : slice) {
    i64 ready = files;
    for (u64 i = 0; pipes && i < count; i++) {
      if (!targets[i].pipe)
        continue;
      u8 *e = entries + 8 * i;
      u32 now = pipe_ready(st, &targets[i], e[4] | e[5] << 8);
      wr16(e + 6, now);
      if (now)
        ready++;
    }
    i64 wait = ready ? 0 : timeout;
    if (pipes && wait) {
      u64 passed = 0;
      if (frequency) {
        u64 now;
        if (!CALL(fn_Counter, QueryPerformanceCounter)(&now)) {
          result = -EIO;
          break;
        }
        u64 ticks = now - start;
        passed =
            ticks / frequency * 1000 + (ticks % frequency) * 1000 / frequency;
      }
      wait = timeout < 0              ? slice
             : passed >= (u64)timeout ? 0
                                      : (u64)timeout - passed;
      if (wait > slice)
        wait = slice;
    }
    if (sockets) {
      i32 n = NET(fn_WSAPoll, WSAPoll)(w, sockets, (i32)wait);
      if (n < 0) {
        result = net_failed(st);
        break;
      }
      for (u64 i = 0; n > 0 && i < count; i++) {
        if (!targets[i].socket_index)
          continue;
        struct wsapoll *slot = &w[targets[i].socket_index - 1];
        u32 got = slot->revents, now = 0;
        if (got & 0x300)
          now |= 1;
        if (got & 0x10)
          now |= 4;
        if (got & 1)
          now |= 8;
        if (got & 2)
          now |= 0x10 | (slot->events & 0x100 ? 1 : 0);
        if (got & 4)
          now |= 0x20;
        wr16(entries + 8 * i + 6, now);
        if (now)
          ready++;
      }
    } else if (wait)
      CALL(fn_Sleep, Sleep)(wait < 0 ? 0xffffffffu : (u32)wait);
    if (ready || !pipes || !wait) {
      result = ready;
      break;
    }
  }
done:
  for (u32 i = 0; i < kept; i++)
    close_socket(st, w[i].socket);
  for (u64 i = 0; pipes && i < count; i++)
    if (targets[i].pipe)
      CALL(fn_CloseHandle, CloseHandle)(targets[i].pipe);
  if (w != few)
    CALL(fn_VirtualFree, VirtualFree)(w, 0, 0x8000);
  return result;
}

/* On a cold Windows host an IPv4 loopback multicast send can fail with
 * WSAENETUNREACH until the first group membership on that interface.
 * Join and leave on a private socket before a single retry. Do not change
 * the sender's TTL, membership, binding or explicitly selected interface. */
static int loopback_route(struct state *st, HANDLE s, const u8 *address) {
  if (address[0] != 2 || address[1] || (address[4] & 0xf0) != 0xe0)
    return 0;
  u8 local[16] = {0};
  i32 size = sizeof local;
  u32 selected = 0;
  i32 bytes = sizeof selected;
  if (NET(fn_name, getsockname)(s, local, &size) || size != sizeof local ||
      rd32(local + 4) != 0x0100007f ||
      NET(fn_getsockopt, getsockopt)(s, 0, 9, &selected, &bytes) ||
      bytes != sizeof selected || selected != 0x0100007f)
    return 0;
  HANDLE temp = NET(fn_WSASocketW, WSASocketW)(2, 2, 17, 0, 0, 0x81);
  if (temp == INVALID_HANDLE)
    return 0;
  u8 any[16] = {2};
  u32 membership[2] = {rd32(address + 4), selected};
  int ok = !NET(fn_with_address, bind)(temp, any, sizeof any) &&
           !NET(fn_setsockopt, setsockopt)(temp, 0, 12, membership, 8) &&
           !NET(fn_setsockopt, setsockopt)(temp, 0, 13, membership, 8);
  close_socket(st, temp);
  return ok;
}

/* The calls on a socket. `f` is a copy of its entry. */
static i64 socket_call(void **iat, struct state *st, i64 nr, i64 *a,
                       struct fd *f) {
  u8 address[128];
  i32 size = 128;
  i64 r;
  zero(address, sizeof address);
  HANDLE s = f->handle;
  switch (nr) {
  case 42: /* connect */
    if ((r = address_in((const u8 *)a[1], a[2], address)) < 0)
      return r;
    if (!NET(fn_with_address, connect)(s, address, (i32)a[2])) {
      if (f->datagrams)
        udp_reports(st, s, address[0] != 0); /* AF_UNSPEC disconnects */
      return 0;
    }
    r = net_failed(st);
    return r == -EAGAIN ? -115 : r;
  case 43:
  case 288: { /* accept, accept4 */
    HANDLE t = NET(fn_accept, accept)(s, address, &size);
    if (t == (HANDLE)(i64)-1)
      return net_failed(st);
    u32 nonblocking = nr == 288 && (a[3] & SOCK_NONBLOCK);
    /* Windows inherits the listener's mode. Set the requested mode
     * before publishing the accepted socket. */
    if ((r = set_nonblocking(st, t, nonblocking)) < 0) {
      close_socket(st, t);
      return r;
    }
    NET(fn_SetHandleInformation, SetHandleInformation)(t, 1, 0);
    CALL(fn_SRWLock, AcquireSRWLockExclusive)(&st->lock);
    r = new_fd(st, t, K_SOCKET,
               O_RDWR | (nr == 288 ? (u32)a[3] & (O_NONBLOCK | O_CLOEXEC) : 0));
    CALL(fn_SRWLock, ReleaseSRWLockExclusive)(&st->lock);
    if (r < 0) {
      NET(fn_CloseHandle, closesocket)(t);
      return r;
    }
    address_out(address, size, (u8 *)a[1], (i32 *)a[2]);
    return r;
  }
  case 1:
  case 44: { /* write, sendto */
    i32 length = (u64)a[2] > 0x7fffffff ? 0x7fffffff : (i32)a[2];
    i32 flags = nr == 44
                    ? (i32)(a[3] & 5)
                    : 0; /* MSG_OOB and MSG_DONTROUTE; there is no SIGPIPE */
    i32 n;
    if (nr == 44 && a[4]) {
      if ((r = address_in((const u8 *)a[4], a[5], address)) < 0)
        return r;
      n = NET(fn_sendto, sendto)(s, (const void *)a[1], length, flags, address,
                                 (i32)a[5]);
    } else {
      n = NET(fn_transfer, send)(s, (void *)a[1], length, flags);
    }
    if (n >= 0)
      return n;
    r = net_failed(st);
    if (r == -101 && nr == 44 && a[4] && f->datagrams && !flags && a[5] == 16 &&
        loopback_route(st, s, address)) {
      n = NET(fn_sendto, sendto)(s, (const void *)a[1], length, flags, address,
                                 (i32)a[5]);
      if (n >= 0)
        return n;
      r = net_failed(st);
    }
    /* Adapt vromanov/rattle-windows ac1b43c499. Only change send
     * errors here. Receive and SO_ERROR have their own contracts. */
    if (f->datagrams) {
      if (r == -107)
        return -89; /* EDESTADDRREQ */
      if (r == -104)
        return -111; /* an earlier datagram reached a closed port */
    } else if (r == -103) {
      return -EPIPE;
    }
    return r == -110 ? -EAGAIN : r;
  }
  case 0:
  case 45: { /* read, recvfrom */
    i32 length = (u64)a[2] > 0x7fffffff ? 0x7fffffff : (i32)a[2];
    i32 flags = nr == 45 ? (i32)((a[3] & 3) | (a[3] & 0x100 ? 8 : 0)) : 0;
    if (nr == 45 && (a[3] & 0x40)) { /* MSG_DONTWAIT */
      struct wsapoll w = {s, 0x100, 0};
      if (NET(fn_WSAPoll, WSAPoll)(&w, 1, 0) == 0)
        return -EAGAIN;
    }
    i32 n = NET(fn_recvfrom, recvfrom)(s, (void *)a[1], length, flags, address,
                                       &size);
    if (n < 0) {
      u32 e = NET(fn_GetLastError, WSAGetLastError)();
      if (e == WSAEMSGSIZE)
        n = length; /* the rest of a long datagram is lost, as on Linux */
      else if (e == 10054 && f->datagrams)
        return -111; /* WSAECONNRESET for UDP means ECONNREFUSED */
      else if (e == 10058)
        return 0; /* reading was shut down */
      else if (e == 10060)
        return -EAGAIN; /* SO_RCVTIMEO */
      else if (e == 10022 &&
               f->datagrams) { /* Windows wants a local address first; Linux
                                  would wait for one */
        return -EAGAIN;
      } else
        return net_error(e);
    }
    if (nr == 45)
      address_out(address, size, (u8 *)a[4], (i32 *)a[5]);
    return n;
  }
  case 48: /* shutdown */
    return NET(fn_listen, shutdown)(s, (i32)a[1]) ? net_failed(st) : 0;
  case 49: /* bind */
    if ((r = address_in((const u8 *)a[1], a[2], address)) < 0)
      return r;
    if (!NET(fn_with_address, bind)(s, address, (i32)a[2])) {
      /* Winsock can route multicast via a non-loopback adapter even when
       * bound to 127.0.0.1. Respect a previously selected IP_MULTICAST_IF.
       * A successful bind stays successful if multicast is unavailable. */
      if (f->datagrams && (i32)a[2] >= 16 && address[0] == 2 && !address[1] &&
          rd32(address + 4) == 0x0100007f) {
        CALL(fn_SRWLock, AcquireSRWLockExclusive)(&st->multicast_lock);
        u32 selected = 0;
        i32 bytes = sizeof selected;
        if (!NET(fn_getsockopt, getsockopt)(s, 0, 9, &selected, &bytes) &&
            bytes == sizeof selected && !selected)
          NET(fn_setsockopt, setsockopt)(s, 0, 9, address + 4, 4);
        CALL(fn_SRWLock, ReleaseSRWLockExclusive)(&st->multicast_lock);
      }
      return 0;
    }
    r = net_failed(st);
    return r == -EACCES ? -98
                        : r; /* taken by a program that shares it with no one */
  case 50:                   /* listen */
    return NET(fn_listen, listen)(s, (i32)a[1]) ? net_failed(st) : 0;
  case 51:
  case 52: /* getsockname, getpeername */
    if (f->endpoint) {
      if (!a[1] || !a[2])
        return -14;
      address[0] = 1;
      address_out(address, 2, (u8 *)a[1], (i32 *)a[2]);
      return 0;
    }
    if (nr == 51 ? NET(fn_name, getsockname)(s, address, &size)
                 : NET(fn_name, getpeername)(s, address, &size))
      return net_failed(st);
    address_out(address, size, (u8 *)a[1], (i32 *)a[2]);
    return 0;
  case 54: {
    int multicast = option_of((u32)a[1], (u32)a[2]) == 9;
    if (multicast)
      CALL(fn_SRWLock, AcquireSRWLockExclusive)(&st->multicast_lock);
    r = do_setsockopt(st, f, (u32)a[1], (u32)a[2], (const u8 *)a[3], a[4]);
    if (multicast)
      CALL(fn_SRWLock, ReleaseSRWLockExclusive)(&st->multicast_lock);
    return r;
  }
  case 55:
    return do_getsockopt(st, f, (u32)a[1], (u32)a[2], (u8 *)a[3], (i32 *)a[4]);
  }
  return -ENOSYS;
}

/* readv and writev on a socket: a datagram is one message, so the parts are
 * sent together if they are short. */
static i64 socket_vector(void **iat, struct state *st, struct fd *f,
                         struct iovec *v, i64 count, int writing) {
  u8 whole[4096];
  u64 total = 0;
  for (i64 i = 0; i < count; i++)
    total += v[i].len;
  if (writing && total <= sizeof whole) {
    u64 at = 0;
    for (i64 i = 0; i < count; i++)
      for (u64 k = 0; k < v[i].len; k++)
        whole[at++] = v[i].base[k];
    i64 a[6] = {0, (i64)whole, (i64)at, 0, 0, 0};
    return socket_call(iat, st, 1, a, f);
  }
  i64 done = 0;
  for (i64 i = 0; i < count; i++) {
    if (!v[i].len)
      continue;
    i64 a[6] = {0, (i64)v[i].base, (i64)v[i].len, 0, 0, 0};
    i64 r = socket_call(iat, st, writing ? 1 : 0, a, f);
    if (r < 0)
      return done ? done : r;
    done += r;
    if ((u64)r < v[i].len || !writing)
      break;
  }
  return done;
}

/* Adapted from vromanov/rattle-windows c1737e83ec. Reserve a slot
 * and prepare the replacement before closing anything. Unlike independent
 * copies of a listing, aliases here consume a single buffered stream. */
static i64 copy_fd(void **iat, struct state *st, struct fd *f, i64 to,
                   i64 least, u32 cloexec) {
  if (to < 0) {
    if (least < 0 || least >= MAX_FDS)
      return -EINVAL;
    for (to = least; to < MAX_FDS && st->fds[to].kind != K_FREE; ++to) {
    }
    if (to == MAX_FDS)
      return -EMFILE;
  }
  HANDLE h;
  i64 error = duplicate_handle(iat, st, f, &h);
  if (error < 0)
    return error;
  if (st->fds[to].kind != K_FREE)
    do_close(iat, st, to);
  /* Closing an alias may have updated the source ring or peer state. */
  st->fds[to] = *f;
  st->fds[to].handle = h;
  st->fds[to].borrowed = 0;
  st->fds[to].cloexec = cloexec;
  if (f->buffer)
    ++f->buffer->refs;
  join_alias(st, f, to);
  return to;
}

/* ------------------------------------------------------------------ the two
 * files that std's names need */
static u64 put_text(u8 *out, u64 at, const char *text) {
  while (*text)
    out[at++] = (u8)*text++;
  return at;
}

/* Windows' own hosts file, after the names that every PC has. */
static i64 open_hosts(void **iat, struct state *st, u32 flags) {
  struct buffered *b = new_buffer(iat, 1 << 20);
  if (!b)
    return -ENOMEM;
  u8 *d = b->data;
  u64 at = 0;
  i64 real = do_open(iat, st, AT_FDCWD,
                     "C:\\Windows\\System32\\drivers\\etc\\hosts", 0);
  if (real >= 0) {
    i64 n;
    while (at < (1 << 20) - 256 && (n = do_read(iat, &st->fds[real], d + at,
                                                (1 << 20) - 256 - at, -1)) > 0)
      at += (u64)n;
    do_close(iat, st, real);
  }
  at = put_text(d, at, "\n127.0.0.1 localhost\n::1 localhost\n");
  i64 fd = new_fd(st, 0, K_MEMORY, flags & O_CLOEXEC);
  if (fd < 0) {
    CALL(fn_VirtualFree, VirtualFree)(b, 0, 0x8000);
    return fd;
  }
  st->fds[fd].buffer = b;
  b->used = (u32)at;
  return fd;
}

typedef HANDLE(API *fn_LoadLibraryExW)(const wchar *, HANDLE, u32);

/* Windows looks for a DLL beside the program first, and so in a folder of
   downloads. One of Windows' own is taken from its system folder here, whatever
   lies beside the program. */
static HANDLE load_library(void **iat, const char *name) {
  fn_LoadLibraryExW load = (fn_LoadLibraryExW)CALL(fn_GetProcAddress,
                                                   GetProcAddress)(
      CALL(fn_LoadLibraryA, LoadLibraryA)("kernel32.dll"), "LoadLibraryExW");
  wchar wide[1024];
  if (!load || CALL(fn_MultiByteToWideChar,
                    MultiByteToWideChar)(65001, 8, name, -1, wide, 1024) <= 0)
    return 0;
  int is_name = 1;
  for (u32 i = 0; wide[i]; i++)
    if (wide[i] == '\\' || wide[i] == '/' || wide[i] == ':')
      is_name = 0;
  HANDLE h =
      is_name ? load(wide, 0, 0x800) : 0; /* LOAD_LIBRARY_SEARCH_SYSTEM32 */
  return h ? h : load(wide, 0, 0);
}

/* The name servers that Windows uses, as /etc/resolv.conf lists them. */
static i64 open_resolv(void **iat, struct state *st, u32 flags) {
  HANDLE help = load_library(iat, "iphlpapi.dll");
  fn_GetNetworkParams get =
      help ? (fn_GetNetworkParams)CALL(fn_GetProcAddress,
                                       GetProcAddress)(help, "GetNetworkParams")
           : 0;
  if (!get)
    return -ENOENT;
  u32 room = 65536;
  struct buffered *b = new_buffer(iat, 65536 + 8192);
  if (!b)
    return -ENOMEM;
  u8 *info = b->data;
  if (get(info, &room)) {
    CALL(fn_VirtualFree, VirtualFree)(b, 0, 0x8000);
    return -ENOENT;
  }
  /* FIXED_INFO: host name [132], domain name [132], current server, then the
     first IP_ADDR_STRING. The text goes after it. */
  u8 *d = info + 65536;
  u64 at = 0;
  if (info[132]) {
    at = put_text(d, at, "search ");
    at = put_text(d, at, (const char *)info + 132);
    d[at++] = '\n';
  }
  const u8 *server = info + 272;
  for (u32 i = 0; server && i < 32; i++) {
    if (server[8]) {
      at = put_text(d, at, "nameserver ");
      at = put_text(d, at, (const char *)server + 8);
      d[at++] = '\n';
    }
    server = *(const u8 *const *)server;
  }
  for (u64 i = 0; i < at; i++)
    info[i] = d[i];
  i64 fd = new_fd(st, 0, K_MEMORY, flags & O_CLOEXEC);
  if (fd < 0) {
    CALL(fn_VirtualFree, VirtualFree)(b, 0, 0x8000);
    return fd;
  }
  st->fds[fd].buffer = b;
  b->used = (u32)at;
  return fd;
}

static void close_socket(struct state *st, HANDLE s) {
  NET(fn_closesocket, closesocket)(s);
}

struct args {
  i64 a[6];
};

#define A0 (a->a[0])
#define A1 (a->a[1])
#define A2 (a->a[2])
#define A3 (a->a[3])
#define A4 (a->a[4])
#define A5 (a->a[5])

/* ------------------------------------------------------------------ Win32 for
 * programs */
/* System calls above 0x7000 are Windows' own: a program loads a DLL, finds a
   function and calls it with up to 16 integer arguments (Microsoft's order).
   Windows calls back a window procedure, which Rattle code can't be; emu.c
   gives one that queues each message for the program to read, answers WM_PAINT
   by leaving the window to the program, and ends the message loop when a window
   is destroyed. */

#define WM_DESTROY 0x0002
#define WM_PAINT 0x000F
#define WM_CLOSE 0x0010
#define WM_ERASEBKGND 0x0014

/* Adapted from vromanov/rattle-windows ac1b43c499. Under events_lock,
 * retain the inline queue until it fills. On allocation failure leave
 * all pending events in place so a later message can retry. */
static void more_events(void **iat, struct state *st) {
  if (!st->events_room) {
    st->events = st->first_events;
    st->events_room = EVENTS;
    return;
  }
  if (st->events_room >= EVENTS_MOST)
    return;
  u32 room = 2 * st->events_room;
  struct event *ring = CALL(fn_VirtualAlloc, VirtualAlloc)(
      0, room * sizeof(struct event), 0x3000, 4);
  if (!ring)
    return;
  for (u32 i = 0; i < st->events_count; ++i)
    ring[i] = st->events[(st->events_head + i) % st->events_room];
  if (st->events != st->first_events)
    CALL(fn_VirtualFree, VirtualFree)(st->events, 0, 0x8000);
  st->events = ring;
  st->events_room = room;
  st->events_head = 0;
}

/* dispatch.S's window_procedure_entry puts r11 in the fifth argument. */

__attribute__((used, ms_abi)) i64 window_procedure(HANDLE window, u32 message,
                                                   u64 wparam, i64 lparam,
                                                   struct state *st) {
  void **iat = st->iat;
  CALL(fn_SRWLock, AcquireSRWLockExclusive)(&st->events_lock);
  if (st->events_count == st->events_room)
    more_events(iat, st);
  if (st->events_count < st->events_room) {
    struct event *e =
        &st->events[(st->events_head + st->events_count) % st->events_room];
    e->window = (u64)window;
    e->message = message;
    e->wparam = wparam;
    e->lparam = (u64)lparam;
    st->events_count++;
  }
  CALL(fn_SRWLock, ReleaseSRWLockExclusive)(&st->events_lock);
  if (message == WM_PAINT)
    return 0; /* the program paints when it reads it */
  if (message == WM_ERASEBKGND)
    return 1;
  if (message == WM_CLOSE && st->keeps_open)
    return 0;
  if (message == WM_DESTROY) {
    ((fn_PostQuitMessage)st->procedure_quit)(0);
    return 0;
  }
  return ((fn_DefWindowProcW)st->procedure_default)(window, message, wparam,
                                                    lparam);
}

static i64 win32(void **iat, struct state *st, i64 nr, struct args *a) {
  switch (nr) {
  case 0x7000: { /* win32_library(name) */
    HANDLE h = load_library(iat, (const char *)A0);
    return h ? (i64)h : errno_of(CALL(fn_GetLastError, GetLastError)());
  }
  case 0x7001: { /* win32_symbol(library, name) */
    void *f =
        CALL(fn_GetProcAddress, GetProcAddress)((HANDLE)A0, (const char *)A1);
    return f ? (i64)f : -ENOENT;
  }
  case 0x7002: { /* win32_call(function, arguments, count) */
    u64 v[16];
    u64 n = (u64)A2 > 16 ? 16 : (u64)A2;
    for (u64 i = 0; i < 16; i++)
      v[i] = i < n ? ((u64 *)A1)[i] : 0;
    /* Microsoft's convention passes a floating-point argument among the first
       four in xmm0-xmm3: they get the same bits, so a function finds each
       argument where it looks. */
    __asm__ volatile(
        "movq xmm0, %0\n\tmovq xmm1, %1\n\tmovq xmm2, %2\n\tmovq xmm3, %3"
        :
        : "r"(v[0]), "r"(v[1]), "r"(v[2]), "r"(v[3]));
    return (i64)((fn_any)A0)(v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7],
                             v[8], v[9], v[10], v[11], v[12], v[13], v[14],
                             v[15]);
  }
  case 0x7003: { /* win32_window_procedure() */
    if (!st->procedure) {
      if (!st->user32)
        st->user32 = CALL(fn_LoadLibraryA, LoadLibraryA)("user32.dll");
      if (!st->user32)
        return -ENOENT;
      st->procedure_default =
          CALL(fn_GetProcAddress, GetProcAddress)(st->user32, "DefWindowProcW");
      st->procedure_quit = CALL(fn_GetProcAddress,
                                GetProcAddress)(st->user32, "PostQuitMessage");
      u8 *t = CALL(fn_VirtualAlloc, VirtualAlloc)(0, 4096, 0x3000, 4);
      if (!t)
        return -ENOMEM;
      u64 state = (u64)st, entry;
      __asm__("lea %0, [rip + window_procedure_entry]" : "=r"(entry));
      t[0] = 0x49;
      t[1] = 0xbb;
      wr64(t + 2, state); /* mov r11, state */
      t[10] = 0x48;
      t[11] = 0xb8;
      wr64(t + 12, entry); /* mov rax, entry */
      t[20] = 0xff;
      t[21] = 0xe0; /* jmp rax */
      u32 old;
      CALL(fn_VirtualProtect, VirtualProtect)(t, 4096, 0x20, &old);
      st->procedure = t;
    }
    return (i64)st->procedure;
  }
  case 0x7004: { /* win32_next_event(event) */
    i64 got = 0;
    CALL(fn_SRWLock, AcquireSRWLockExclusive)(&st->events_lock);
    if (st->events_count) {
      struct event *e = &st->events[st->events_head];
      u8 *out = (u8 *)A0;
      wr64(out, e->window);
      wr64(out + 8, e->message);
      wr64(out + 16, e->wparam);
      wr64(out + 24, e->lparam);
      st->events_head = (st->events_head + 1) % st->events_room;
      st->events_count--;
      got = 1;
    }
    CALL(fn_SRWLock, ReleaseSRWLockExclusive)(&st->events_lock);
    return got;
  }
  case 0x7005: /* win32_keep_open(yes) */
    st->keeps_open = A0 != 0;
    return 0;
  default:
    return -ENOSYS;
  }
}

/* ------------------------------------------------------------------ the entry
 */

static i64 call_locked(void **iat, struct state *st, i64 nr, struct args *a);

/* Called by dispatch.S on the thread's Windows stack: `cell` is the runtime's
   cell (state, TLS index), and the import table follows it. */
__attribute__((used, ms_abi)) i64 emulate(i64 nr, struct args *a, void **iat,
                                          u64 *cell) {
  struct state *st =
      (struct state *)__atomic_load_n(&cell[0], __ATOMIC_ACQUIRE);
  if (!st) {
    st = init(iat, cell);
    if (!st)
      return -ENOMEM;
  }
  /* Windows' own calls; they may block (a message loop) or call back, so take
   * no lock. */
  if (nr >= 0x7000 && nr < 0x7100)
    return win32(iat, st, nr, a);
  if (nr == 53)
    return stream_pair(iat, st, (i32)A0, (i32)A1, (i32)A2, (u8 *)A3);
  if (nr == 7)
    return do_poll(iat, st, (u8 *)A0, (u64)A1, A2);
  if (nr == 271) { /* ppoll: its time is a timespec */
    i64 *t = (i64 *)A2;
    i64 millis = !t               ? -1
                 : t[0] > 2000000 ? 2000000000
                                  : t[0] * 1000 + (t[1] + 999999) / 1000000;
    return do_poll(iat, st, (u8 *)A0, (u64)A1, millis);
  }
  /* What may wait for someone else (a pipe, a socket, the keyboard) doesn't
     hold the lock: the one that it waits for may be another thread of this
     program. A file's reads and writes hold it, as one at an offset moves the
     file's position and puts it back. */
  /* Only the v2 calls accept -1 for cursor I/O outside the table lock. */
  int reads = nr == 0 || nr == 19 || (nr == 327 && A3 == -1);
  int writes = nr == 1 || nr == 20 || (nr == 328 && A3 == -1);
  int sockets =
      (nr >= 42 && nr <= 55 && nr != 46 && nr != 47 && nr != 53) || nr == 288;
  if (nr == 42 || nr == 44 || nr == 49 || nr == 54) {
    struct fd copy;
    struct socket_use use;
    CALL(fn_SRWLock, AcquireSRWLockExclusive)(&st->lock);
    struct fd *f = fd_of(st, A0);
    if (!f || f->kind != K_SOCKET) {
      CALL(fn_SRWLock, ReleaseSRWLockExclusive)(&st->lock);
      return f ? -88 : -EBADF;
    }
    copy = *f;
    if (copy.datagrams) {
      use.next = st->active;
      use.link = &st->active;
      use.handle = copy.handle;
      use.closing = 0;
      if (use.next)
        use.next->link = &use.next;
      st->active = &use;
    }
    CALL(fn_SRWLock, ReleaseSRWLockExclusive)(&st->lock);
    if (!copy.datagrams)
      return copy.endpoint == 1 && nr == 44
                 ? -EPIPE
                 : socket_call(iat, st, nr, a->a, &copy);
    i64 result = socket_call(iat, st, nr, a->a, &copy);
    CALL(fn_SRWLock, AcquireSRWLockExclusive)(&st->lock);
    *use.link = use.next;
    if (use.next)
      use.next->link = use.link;
    int last = use.closing && !defer_close(st, use.handle);
    CALL(fn_SRWLock, ReleaseSRWLockExclusive)(&st->lock);
    if (last)
      close_socket(st, use.handle);
    return result;
  }
  if (reads || writes || sockets) {
    struct fd copy;
    CALL(fn_SRWLock, AcquireSRWLockShared)(&st->lock);
    struct fd *f = fd_of(st, A0);
    if (f)
      copy = *f;
    if (f && (copy.kind == K_PIPE || copy.kind == K_DEVICE) && !sockets) {
      /* The descriptor can close between partial transfers. Keep a
       * private handle across all retries without locking over I/O. */
      i64 result = -EBADF;
      HANDLE kept = 0;
      if (!file_denied(&copy, writes)) {
        HANDLE self = CALL(fn_GetCurrentProcess, GetCurrentProcess)();
        if (!CALL(fn_DuplicateHandle, DuplicateHandle)(self, copy.handle, self,
                                                       &kept, 0, 0, 2)) {
          result = errno_of(CALL(fn_GetLastError, GetLastError)());
          kept = 0;
        }
      }
      int pipe_write = writes && copy.kind == K_PIPE;
      int gate = kept && pipe_write && (copy.flags & O_NONBLOCK);
      struct pipe_transfer pending;
      if (kept && copy.kind == K_PIPE) {
        CALL(fn_SRWLock, AcquireSRWLockExclusive)(&st->pipe_writer);
        if (!gate) {
          pending.id = copy.pipe_id;
          pending.next = st->transfers;
          st->transfers = &pending;
          CALL(fn_SRWLock, ReleaseSRWLockExclusive)(&st->pipe_writer);
        }
      }
      CALL(fn_SRWLock, ReleaseSRWLockShared)(&st->lock);
      if (!kept)
        return result;
      copy.handle = kept;
      result = gate ? pipe_room(st, kept, nr, A1, A2) : 0;
      if (!result) {
        if (nr == 0)
          result = do_read(iat, &copy, (u8 *)A1, (u64)A2, -1);
        else if (nr == 1)
          result = do_write(iat, &copy, (const u8 *)A1, (u64)A2, -1);
        else
          result = pipe_write ? pipe_vector(iat, &copy, (struct iovec *)A1, A2)
                              : do_vector(iat, &copy, (struct iovec *)A1, A2,
                                          -1, writes);
      }
      if (copy.kind == K_PIPE) {
        if (!gate) {
          CALL(fn_SRWLock, AcquireSRWLockExclusive)(&st->pipe_writer);
          struct pipe_transfer **link = &st->transfers;
          while (*link != &pending)
            link = &(*link)->next;
          *link = pending.next;
        }
        CALL(fn_SRWLock, ReleaseSRWLockExclusive)(&st->pipe_writer);
      }
      CALL(fn_CloseHandle, CloseHandle)(kept);
      return result;
    }
    CALL(fn_SRWLock, ReleaseSRWLockShared)(&st->lock);
    if (!f)
      return -EBADF;
    if (copy.kind == K_SOCKET) {
      if (copy.endpoint == 1 && (writes || nr == 44))
        return -EPIPE;
      if (nr != 0 && nr != 1 && !sockets)
        return socket_vector(iat, st, &copy, (struct iovec *)A1, A2, writes);
      return socket_call(iat, st, nr, a->a, &copy);
    }
    if (sockets)
      return -88; /* ENOTSOCK */
    if (copy.kind == K_CONSOLE && reads) {
      if (nr == 0)
        return console_read(iat, st, copy.handle, (u8 *)A1, (u64)A2);
      struct iovec *v = (struct iovec *)A1;
      for (i64 i = 0; i < A2; i++)
        if (v[i].len)
          return console_read(iat, st, copy.handle, v[i].base, v[i].len);
      return 0;
    }
  }
  CALL(fn_SRWLock, AcquireSRWLockExclusive)(&st->lock);
  i64 r = call_locked(iat, st, nr, a);
  CALL(fn_SRWLock, ReleaseSRWLockExclusive)(&st->lock);
  return r;
}

static i64 call_locked(void **iat, struct state *st, i64 nr, struct args *a) {
  struct fd *f;
  struct meta m;
  i64 r, error;
  /* Reject invalid offsets before descriptor lookup. Passing them to
   * do_write would perform cursor I/O while holding the descriptor lock. */
  if (((nr == 17 || nr == 18 || nr == 295 || nr == 296) && A3 < 0) ||
      ((nr == 327 || nr == 328) && A3 < -1))
    return -EINVAL;
  switch (nr) {
  case 0: /* read */
    if (!(f = fd_of(st, A0)))
      return -EBADF;
    return do_read(iat, f, (u8 *)A1, (u64)A2, -1);
  case 17: /* pread64 */
    if (!(f = fd_of(st, A0)))
      return -EBADF;
    return do_read(iat, f, (u8 *)A1, (u64)A2, A3);
  case 19: /* readv */
    if (!(f = fd_of(st, A0)))
      return -EBADF;
    return do_vector(iat, f, (struct iovec *)A1, A2, -1, 0);
  case 295:
  case 327: /* preadv, preadv2 */
    if (!(f = fd_of(st, A0)))
      return -EBADF;
    return do_vector(iat, f, (struct iovec *)A1, A2, A3, 0);
  case 41: /* socket */
    return do_socket(iat, st, A0, A1, A2);
  case 1: /* write */
    if (!(f = fd_of(st, A0)))
      return -EBADF;
    return do_write(iat, f, (const u8 *)A1, (u64)A2, -1);
  case 18: /* pwrite64 */
    if (!(f = fd_of(st, A0)))
      return -EBADF;
    return do_write(iat, f, (const u8 *)A1, (u64)A2, A3);
  case 20: /* writev */
    if (!(f = fd_of(st, A0)))
      return -EBADF;
    return do_vector(iat, f, (struct iovec *)A1, A2, -1, 1);
  case 296:
  case 328: /* pwritev, pwritev2 */
    if (!(f = fd_of(st, A0)))
      return -EBADF;
    return do_vector(iat, f, (struct iovec *)A1, A2, A3, 1);
  case 2: /* open */
    A3 = A2;
    A2 = A1;
    A1 = A0;
    A0 = AT_FDCWD;
    __attribute__((fallthrough));
  case 257: /* openat */
    if (A1 && same_text((const char *)A1, "/dev/null"))
      return new_fd(st, 0, K_NULL, (u32)A2);
    if (A1 && same_text((const char *)A1, "/etc/hosts"))
      return open_hosts(iat, st, (u32)A2);
    if (A1 && same_text((const char *)A1, "/etc/resolv.conf"))
      return open_resolv(iat, st, (u32)A2);
    return do_open(iat, st, A0, (const char *)A1, (u64)A2);
  case 3: /* close */
    return do_close(iat, st, A0);
  case 8: { /* lseek */
    if (!(f = fd_of(st, A0)))
      return -EBADF;
    if (f->kind == K_NULL || f->kind == K_DEVICE)
      return 0;
    if (f->kind != K_FILE)
      return -ESPIPE;
    i64 to = 0;
    if (!CALL(fn_SetFilePointerEx, SetFilePointerEx)(f->handle, A1, &to,
                                                     (u32)A2))
      return errno_of(CALL(fn_GetLastError, GetLastError)());
    return to;
  }
  case 5: /* fstat */
    if (!(f = fd_of(st, A0)))
      return -EBADF;
    if ((r = meta_of(iat, f, &m)) < 0)
      return r;
    fill_stat((u8 *)A1, &m);
    return 0;
  case 4:
  case 6: /* stat, lstat */
    if ((r = meta_at(iat, st, AT_FDCWD, (const char *)A0, nr == 6 ? 0x100 : 0,
                     &m)) < 0)
      return r;
    fill_stat((u8 *)A1, &m);
    return 0;
  case 262: /* newfstatat */
    if ((r = meta_at(iat, st, A0, (const char *)A1, (u64)A3, &m)) < 0)
      return r;
    fill_stat((u8 *)A2, &m);
    return 0;
  case 332: /* statx */
    if ((r = meta_at(iat, st, A0, (const char *)A1, (u64)A2, &m)) < 0)
      return r;
    fill_statx((u8 *)A4, &m);
    return 0;
  case 217: /* getdents64 */
    if (!(f = fd_of(st, A0)))
      return -EBADF;
    return do_getdents(iat, f, (u8 *)A1, (u64)A2);
  case 79: { /* getcwd */
    u32 n = CALL(fn_GetCurrentDirectoryW, GetCurrentDirectoryW)(PATH_UNITS,
                                                                st->path_a);
    if (n == 0 || n >= PATH_UNITS)
      return -ERANGE;
    r = linux_path(iat, st->path_a, (char *)A0, (u64)A1);
    return r < 0 ? r : r + 1;
  }
  case 80: { /* chdir */
    if ((r = win_path(iat, st, (const char *)A0, 0, st->path_a)) < 0)
      return r;
    /* Adapt ac1b43c499 change_folder. Avoid selecting a trimmed sibling. */
    if (literal_tail(st->path_a))
      return -EINVAL;
    wchar *cwd = plain_path(st->path_a);
    if (!CALL(fn_SetCurrentDirectoryW, SetCurrentDirectoryW)(cwd))
      return path_errno(iat, cwd, CALL(fn_GetLastError, GetLastError)());
    return 0;
  }
  case 83:
  case 258: { /* mkdir, mkdirat */
    const wchar *base = nr == 83 ? 0 : dir_base(st, A0, &error);
    if (nr == 258 && error)
      return error;
    if ((r = win_path(iat, st, (const char *)(nr == 83 ? A0 : A1), base,
                      st->path_a)) < 0)
      return r;
    if (!CALL(fn_CreateDirectoryW, CreateDirectoryW)(st->path_a, 0))
      return path_errno(iat, st->path_a, CALL(fn_GetLastError, GetLastError)());
    return 0;
  }
  case 84:
  case 87:
  case 263: { /* rmdir, unlink, unlinkat */
    const wchar *base = nr == 263 ? dir_base(st, A0, &error) : 0;
    if (nr == 263 && error)
      return error;
    if ((r = win_path(iat, st, (const char *)(nr == 263 ? A1 : A0), base,
                      st->path_a)) < 0)
      return r;
    int dir = nr == 84 || (nr == 263 && (A2 & AT_REMOVEDIR));
    i32 ok = dir ? CALL(fn_RemoveDirectoryW, RemoveDirectoryW)(st->path_a)
                 : CALL(fn_DeleteFileW, DeleteFileW)(st->path_a);
    if (!ok) {
      u32 e = CALL(fn_GetLastError, GetLastError)();
      return e == 5 ? remove_denied(iat, st, dir)
                    : path_errno(iat, st->path_a, e);
    }
    return 0;
  }
  case 82:
  case 264:
  case 316: { /* rename, renameat, renameat2 */
    if (nr == 316 && ((u32)A4 & ~1u))
      return -EINVAL;
    const char *from = (const char *)(nr == 82 ? A0 : A1);
    const char *to = (const char *)(nr == 82 ? A1 : A3);
    const wchar *base_from = nr == 82 ? 0 : dir_base(st, A0, &error);
    if (nr != 82 && error)
      return error;
    const wchar *base_to = nr == 82 ? 0 : dir_base(st, A2, &error);
    if (nr != 82 && error)
      return error;
    if ((r = win_path(iat, st, from, base_from, st->path_a)) < 0)
      return r;
    if ((r = win_path(iat, st, to, base_to, st->path_b)) < 0)
      return r;
    int replace = nr != 316 || !(A4 & 1); /* RENAME_NOREPLACE */
    return rename_name(iat, st, replace, (u32)r);
  }
  case 76:
  case 77: { /* truncate, ftruncate */
    HANDLE h;
    i64 opened = -1;
    if (nr == 76) {
      if ((opened = do_open(iat, st, AT_FDCWD, (const char *)A0, O_WRONLY)) < 0)
        return opened;
      h = st->fds[opened].handle;
    } else {
      if (!(f = fd_of(st, A0)) || (f->flags & O_PATH))
        return -EBADF;
      if (f->kind != K_FILE || file_denied(f, 1))
        return -EINVAL;
      h = f->handle;
    }
    i64 saved = 0;
    CALL(fn_SetFilePointerEx, SetFilePointerEx)(h, 0, &saved, 1);
    i32 ok = CALL(fn_SetFilePointerEx, SetFilePointerEx)(h, A1, 0, 0) &&
             CALL(fn_SetEndOfFile, SetEndOfFile)(h);
    u32 e = ok ? 0 : CALL(fn_GetLastError, GetLastError)();
    CALL(fn_SetFilePointerEx, SetFilePointerEx)(h, saved, 0, 0);
    if (opened >= 0)
      do_close(iat, st, opened);
    return ok ? 0 : errno_of(e);
  }
  case 74:
  case 75: /* fsync, fdatasync */
    if (!(f = fd_of(st, A0)) || (f->flags & O_PATH))
      return -EBADF;
    return f->kind == K_FILE ? flush_file(iat, st, f) : 0;
  case 21:
  case 269:
  case 439: { /* access, faccessat, faccessat2 */
    const char *name = (const char *)(nr == 21 ? A0 : A1);
    u32 mode = (u32)(nr == 21 ? A1 : A2);
    if (mode & ~7u)
      return -EINVAL;
    if (name && same_text(name, "/dev/null"))
      return mode & 1 ? -EACCES : 0;
    const wchar *base = nr == 21 ? 0 : dir_base(st, A0, &error);
    if (nr != 21 && error)
      return error;
    if ((r = win_path(iat, st, name, base, st->path_a)) < 0)
      return r;
    u32 attributes =
        CALL(fn_GetFileAttributesW, GetFileAttributesW)(st->path_a);
    if (attributes == 0xffffffffu)
      return path_errno(iat, st->path_a, CALL(fn_GetLastError, GetLastError)());
    if ((mode & 2) && (attributes & FILE_ATTRIBUTE_READONLY) &&
        !(attributes & FILE_ATTRIBUTE_DIRECTORY))
      return -EACCES;
    return 0;
  }
  case 86:
    return make_link(iat, st, 0, AT_FDCWD, (const char *)A0, AT_FDCWD,
                     (const char *)A1);
  case 265:
    if (A4)
      return -EINVAL;
    return make_link(iat, st, 0, A0, (const char *)A1, A2, (const char *)A3);
  case 88:
    return make_link(iat, st, 1, AT_FDCWD, (const char *)A0, AT_FDCWD,
                     (const char *)A1);
  case 266:
    return make_link(iat, st, 1, AT_FDCWD, (const char *)A0, A1,
                     (const char *)A2);
  case 89:
    return read_link(iat, st, AT_FDCWD, (const char *)A0, (char *)A1, (u64)A2);
  case 267:
    return read_link(iat, st, A0, (const char *)A1, (char *)A2, (u64)A3);
  case 32:
  case 33:
  case 292: { /* dup, dup2, dup3 */
    if (!(f = fd_of(st, A0)))
      return -EBADF;
    if (nr == 32)
      return copy_fd(iat, st, f, -1, 0, 0);
    A1 = (i32)A1;
    if (nr == 292 && ((u32)A2 & ~(u32)O_CLOEXEC))
      return -EINVAL;
    if (A1 < 0 || A1 >= MAX_FDS)
      return -EBADF;
    if (A1 == (i32)A0)
      return nr == 292 ? -EINVAL : A1;
    return copy_fd(iat, st, f, A1, 0, nr == 292 && (A2 & O_CLOEXEC));
  }
  case 22:
  case 293: { /* pipe, pipe2 */
    HANDLE ends[2];
    if (!CALL(fn_CreatePipe, CreatePipe)(&ends[0], &ends[1], 0, 65536))
      return errno_of(CALL(fn_GetLastError, GetLastError)());
    u32 flags = nr == 293 ? (u32)A1 & O_CLOEXEC : 0;
    i64 rd = new_fd(st, ends[0], K_PIPE, flags);
    i64 wr = rd < 0 ? rd : new_fd(st, ends[1], K_PIPE, O_WRONLY | flags);
    if (wr < 0) {
      if (rd >= 0)
        do_close(iat, st, rd);
      else
        CALL(fn_CloseHandle, CloseHandle)(ends[0]);
      CALL(fn_CloseHandle, CloseHandle)(ends[1]);
      return wr;
    }
    if (nr == 293 && (A1 & O_NONBLOCK)) {
      r = pipe_mode(iat, st, &st->fds[rd], O_NONBLOCK);
      if (!r)
        r = pipe_mode(iat, st, &st->fds[wr], O_NONBLOCK);
      if (r) {
        do_close(iat, st, rd);
        do_close(iat, st, wr);
        return r;
      }
    }
    ((i32 *)A0)[0] = (i32)rd;
    ((i32 *)A0)[1] = (i32)wr;
    return 0;
  }
  case 72: { /* fcntl */
    if (!(f = fd_of(st, A0)))
      return -EBADF;
    switch (A1) {
    case 1: /* F_GETFD */
      return f->cloexec;
    case 2: /* F_SETFD */
      f->cloexec = (u32)A2 & 1;
      return 0;
    case 4: /* F_SETFL */
      if (f->kind == K_FILE) {
        if (f->flags & O_PATH)
          return -EBADF;
        share_status(st, f, O_APPEND, (u32)A2);
      }
      if (f->kind == K_DEVICE)
        share_status(st, f, O_NONBLOCK, (u32)A2);
      if (f->kind == K_PIPE)
        return pipe_mode(iat, st, f, (u32)A2);
      if (f->kind == K_SOCKET)
        return socket_mode(st, f, (A2 & O_NONBLOCK) != 0);
      return 0;
    case 3:
      return f->flags; /* F_GETFL */
    case 0:
    case 1030: /* F_DUPFD, F_DUPFD_CLOEXEC */
      return copy_fd(iat, st, f, -1, (i32)A2, A1 == 1030);
    default:
      return -EINVAL;
    }
  }
  case 16: /* ioctl: a socket's FIONBIO and FIONREAD; TCGETS (is it a terminal?)
            */
    if (!(f = fd_of(st, A0)))
      return -EBADF;
    if (f->kind == K_SOCKET && (u32)A1 == 0x5421)
      return socket_mode(st, f, *(const u32 *)A2 != 0);
    if (f->kind == K_SOCKET && (u32)A1 == 0x541b)
      return NET(fn_ioctlsocket, ioctlsocket)(f->handle, 0x4004667f, (u32 *)A2)
                 ? net_failed(st)
                 : 0;
    if ((u64)A1 == 0x5401) {
      u32 mode;
      return f->kind == K_CONSOLE &&
                     CALL(fn_GetConsoleMode, GetConsoleMode)(f->handle, &mode)
                 ? 0
                 : -ENOTTY;
    }
    return -ENOTTY;
  case 39:
    return CALL(fn_GetCurrentProcessId, GetCurrentProcessId)();
  case 186:
    return CALL(fn_GetCurrentProcessId, GetCurrentThreadId)();
  case 110:
    return 1; /* getppid */
  case 102:
  case 104:
  case 107:
  case 108:
    return 1000; /* uid and gid */
  case 63: {     /* uname */
    u8 *u = (u8 *)A0;
    zero(u, 6 * 65);
    const char *fields = "Windows\0\0"
                         "10.0\0"
                         "rattle-windows\0"
                         "x86_64";
    u32 name = 64;
    CALL(fn_GetComputerNameA, GetComputerNameA)((char *)u + 65, &name);
    const char *p = fields;
    for (int i = 0; p[i]; i++)
      u[i] = (u8)p[i];
    p = fields + 9;
    for (int i = 0; p[i]; i++)
      u[130 + i] = (u8)p[i];
    p = fields + 14;
    for (int i = 0; p[i]; i++)
      u[195 + i] = (u8)p[i];
    p = fields + 29;
    for (int i = 0; p[i]; i++)
      u[260 + i] = (u8)p[i];
    return 0;
  }
  case 204: { /* sched_getaffinity: one bit per processor */
    u32 n = CALL(fn_GetActiveProcessorCount, GetActiveProcessorCount)(0xffff);
    u64 size = (u64)A1;
    u8 *mask = (u8 *)A2;
    if (size < 8)
      return -EINVAL;
    zero(mask, size);
    for (u32 i = 0; i < n && i / 8 < size; i++)
      mask[i / 8] |= (u8)(1 << (i % 8));
    return 8;
  }
  case 229: { /* clock_getres: 100 ns */
    if (A1) {
      wr64((u8 *)A1, 0);
      wr64((u8 *)A1 + 8, 100);
    }
    return 0;
  }
  case 90:
  case 91:
  case 268:
  case 452: { /* chmod, fchmod, fchmodat, fchmodat2: read-only or not */
    if (nr == 91) {
      if (!(f = fd_of(st, A0)))
        return -EBADF;
      return f->kind == K_FILE
                 ? change_attributes(iat, st, f->handle, 0, (u32)A1)
                 : 0;
    }
    const wchar *base = nr == 90 ? 0 : dir_base(st, A0, &error);
    if (nr != 90 && error)
      return error;
    if ((r = win_path(iat, st, (const char *)(nr == 90 ? A0 : A1), base,
                      st->path_a)) < 0)
      return r;
    HANDLE h = open_attributes(iat, st->path_a);
    if (h == INVALID_HANDLE)
      return path_errno(iat, st->path_a, CALL(fn_GetLastError, GetLastError)());
    r = change_attributes(iat, st, h, 0, (u32)(nr == 90 ? A1 : A2));
    CALL(fn_CloseHandle, CloseHandle)(h);
    return r;
  }
  case 280: { /* utimensat, and futimens with no path */
    const i64 now[4] = {0, 0x3fffffff, 0, 0x3fffffff};
    const u8 *times = A2 ? (const u8 *)A2 : (const u8 *)now;
    if (A3 & ~AT_EMPTY_PATH)
      return -EINVAL;
    if (A1 && !*(const char *)A1 && !(A3 & AT_EMPTY_PATH))
      return -ENOENT;
    if (!A1 || !*(const char *)A1) {
      if (!(f = fd_of(st, A0)))
        return -EBADF;
      return f->kind == K_FILE ? change_attributes(iat, st, f->handle, times, 0)
                               : -EINVAL;
    }
    const wchar *base = dir_base(st, A0, &error);
    if (error)
      return error;
    if ((r = win_path(iat, st, (const char *)A1, base, st->path_a)) < 0)
      return r;
    HANDLE h = open_attributes(iat, st->path_a);
    if (h == INVALID_HANDLE)
      return path_errno(iat, st->path_a, CALL(fn_GetLastError, GetLastError)());
    r = change_attributes(iat, st, h, times, 0);
    CALL(fn_CloseHandle, CloseHandle)(h);
    return r;
  }
  case 92:
  case 93:
  case 94:
  case 260:
    return -EPERM; /* chown: Windows' owners aren't numbers */
  default:
    return -ENOSYS;
  }
}
