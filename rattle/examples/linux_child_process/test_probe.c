// Copyright 2026 Anthropic PBC
// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Adapted from the Linux example by @Marxist-Leninist, modified by TOS Network
// in 2026.

#include <errno.h>
#include <fcntl.h>
#include <stddef.h>
#include <sys/wait.h>

int sg_test_fd_is_open(void) { return fcntl(9, F_GETFD) != -1; }

// This isolated demo is the sole parent and has no other children.
int sg_test_no_children(void) {
  return waitpid(-1, NULL, WNOHANG) == -1 && errno == ECHILD;
}
