// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Compare Linux and x86-run with the same binary. See docs/DETAILS.md.
#define _GNU_SOURCE
#include <errno.h>
#include <stdio.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

static int failures;

static void check(const char *name, long arg, long result, int expected) {
  int actual = result == -1 ? errno : 0;
  if (actual != expected || (expected == 0 && result != 0)) {
    fprintf(stderr, "%s(%ld) returned %ld, errno %d, expected errno %d\n", name,
            arg, result, actual, expected);
    failures++;
  }
}

int main(void) {
  // Use ordinary pipe descriptors so descriptor errors cannot mask argument
  // errors.
  int fds[2];
  if (pipe(fds) != 0)
    return 2;
  const long counts[] = {0, 1, 1024, 1025};
  const int errors[] = {0, EFAULT, EFAULT, EINVAL};
  for (int i = 0; i < 4; ++i) {
    long n = counts[i];
    check("readv", n, syscall(SYS_readv, fds[0], NULL, n), errors[i]);
    check("writev", n, syscall(SYS_writev, fds[1], NULL, n), errors[i]);
  }
  close(fds[0]);
  close(fds[1]);

  // Address 1 is an inaccessible output, distinct from an omitted optional
  // output.
  check("getrandom", 0, syscall(SYS_getrandom, 1L, 1L, 0L), EFAULT);
  check("getrandom", 8, syscall(SYS_getrandom, 1L, 1L, 8L), EINVAL);
  struct timespec invalid = {0, 1000000000};
  check("nanosleep", invalid.tv_nsec, syscall(SYS_nanosleep, &invalid, 1L),
        EINVAL);
  check("nanosleep", 1, syscall(SYS_nanosleep, 1L, 1L), EFAULT);
  return failures != 0;
}
