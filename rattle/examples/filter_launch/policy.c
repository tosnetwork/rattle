// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
#define _GNU_SOURCE
#include <errno.h>
#include <linux/audit.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <stddef.h>
#include <stdio.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <unistd.h>

#if !defined(__x86_64__) || defined(__ILP32__)
#error Requires Linux x86-64 LP64
#endif

enum policy { HELLO, WITHOUT_WRITE, INVALID_PROGRAM };
enum stage { INSTALLED, PRIVILEGE, FILTER };
struct result {
  enum stage stage;
  int error;
};

#define PASS(call)                                                             \
  BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, SYS_##call, 0, 1),                       \
      BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW)
#define DENY BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ERRNO | EPERM)

static struct result install(enum policy mode) {
  struct sock_filter rules[] = {
      BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, arch)),
      BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, AUDIT_ARCH_X86_64, 1, 0),
      DENY,
      BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
      PASS(execve),
      PASS(sysinfo),
      PASS(getrlimit),
      PASS(rt_sigprocmask),
      PASS(rt_sigaction),
      PASS(restart_syscall),
      PASS(exit_group),
      BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, SYS_write, 0, 1),
      BPF_STMT(BPF_RET | BPF_K,
               mode == HELLO ? SECCOMP_RET_ALLOW : (SECCOMP_RET_ERRNO | EPERM)),
      DENY};
  struct sock_fprog program = {
      .len = mode == INVALID_PROGRAM ? 0 : sizeof rules / sizeof rules[0],
      .filter = rules};
  if (prctl(PR_SET_NO_NEW_PRIVS, 1L, 0L, 0L, 0L))
    return (struct result){PRIVILEGE, errno};
  if (syscall(SYS_seccomp, SECCOMP_SET_MODE_FILTER, 0, &program))
    return (struct result){FILTER, errno};
  return (struct result){INSTALLED, 0};
}

int main(int argc, char **argv) {
  if (argc != 2 || !argv[1][0] || argv[1][1])
    return 64;
  enum policy mode;
  switch (argv[1][0]) {
  case 'y':
    mode = HELLO;
    break;
  case 'n':
    mode = WITHOUT_WRITE;
    break;
  case 'i':
    mode = INVALID_PROGRAM;
    break;
  default:
    return 64;
  }
  if (syscall(SYS_getpid) <= 0)
    return 65;
  struct result r = install(mode);
  if (r.stage != INSTALLED) {
    fprintf(stderr, "stage=%d errno=%d\n", r.stage, r.error);
    return mode == INVALID_PROGRAM && r.stage == FILTER && r.error == EINVAL
               ? 0
               : 66;
  }
  if (mode == INVALID_PROGRAM || syscall(SYS_getpid) != -1 || errno != EPERM)
    _exit(67);
  char *args[] = {"./one", NULL}, *env[] = {NULL};
  execve(args[0], args, env);
  _exit(68);
}
