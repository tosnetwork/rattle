// Copyright 2026 Anthropic PBC
// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Adapted from the Linux example by @Marxist-Leninist, modified by TOS Network
// in 2026.

#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>

int main(int argc, char **argv) {
  if (argc == 32 && strlen(argv[31]) == 4095)
    return 31;
  if (argc == 2 && strcmp(argv[1], "explicit-exit") == 0)
    return 127;
  if (argc == 2 && strcmp(argv[1], "signal") == 0) {
    raise(SIGTERM);
    return 92;
  }
  if (argc != 6 || strcmp(argv[1], "inspect") || strcmp(argv[2], "") ||
      strcmp(argv[3], "*; \" two words") || strcmp(argv[4], "é") ||
      strcmp(argv[5], "$HOME"))
    return 93;
  if (getenv("SG_PROCESS_TEST_PROBE") || getenv("HOME"))
    return 94;
  if (fcntl(9, F_GETFD) != -1 || errno != EBADF)
    return 95;
  return 23;
}
