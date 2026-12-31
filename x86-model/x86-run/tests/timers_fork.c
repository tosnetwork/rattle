// Copyright 2026 Anthropic PBC
// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Modified by TOS Network in 2026.
// cc -std=gnu11 -pthread tests/timers_fork.c timers.c confine.c -o timers_fork
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#include "../timers.h"

static int make_timer(void) {
  int id;
  long result, made[6] = {CLOCK_MONOTONIC, 0, (long)&id};
  assert(keep_time(SYS_timer_create, made, &result) && result == 0);
  return id;
}

static void remove_one(int id) {
  long result, gone[6] = {id};
  assert(keep_time(SYS_timer_delete, gone, &result) && result == 0);
}

int main(void) {
  int kept = make_timer();
  int removed = make_timer();
  note_overrun(kept, 9);
  remove_one(removed);
  siginfo_t info = {0};
  long over, args[6] = {kept};
  pid_t child = fork();
  assert(child >= 0);
  if (!child) {
    forget_timers();
    assert(!withdrawn_timer(&info));
    info.si_timerid = kept;
    assert(!describe_timer(&info));
    assert(keep_time(SYS_timer_getoverrun, args, &over) && over == -EINVAL);
    int own = make_timer();
    info.si_timerid = own;
    assert(describe_timer(&info) && info.si_signo == SIGALRM);
    remove_one(own);
    _exit(0);
  }
  int status;
  assert(waitpid(child, &status, 0) == child && status == 0);
  assert(withdrawn_timer(&info) && info.si_timerid == removed);
  assert(!withdrawn_timer(&info));
  info.si_timerid = kept;
  assert(describe_timer(&info) && info.si_signo == SIGALRM);
  assert(keep_time(SYS_timer_getoverrun, args, &over) && over == 9);
  remove_one(kept);
  puts("ok: a forked runner starts with no timers and leaves its parent alone");
  return 0;
}
