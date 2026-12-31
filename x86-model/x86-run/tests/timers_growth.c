// Copyright 2026 Anthropic PBC
// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Modified by TOS Network in 2026.
// timers.c tracks only live timers, so repeated create/delete cycles do not
// grow the table and BECOME deletes only timers that are still active. Built
// with timers.c directly. cc -std=gnu11 -pthread tests/timers_growth.c
// confine.c -o timers_growth
#define _GNU_SOURCE
#include <stdio.h>

#include "../timers.c"

static void check(int ok, const char *what) {
  if (!ok) {
    fprintf(stderr, "FAIL: %s\n", what);
    exit(1);
  }
}

static int make_timer(int sig) {
  int id = -1;
  struct sigevent ev = {.sigev_notify = SIGEV_SIGNAL, .sigev_signo = sig};
  long result = 0, args[6] = {CLOCK_MONOTONIC, (long)&ev, (long)&id};
  check(keep_time(SYS_timer_create, args, &result) && result == 0,
        "timer_create");
  return id;
}

static void drop_timer(int id) {
  long result = 0, args[6] = {id};
  check(keep_time(SYS_timer_delete, args, &result) && result == 0,
        "timer_delete");
}

// Exercise sparse and reused ids independently of the kernel's allocation
// order.
static void sparse_ids(void) {
  for (unsigned i = 0; i < 257; i++) {
    unsigned id = (i * 103 % 257) * 17;
    remember_timer((struct timer){.id = id, .overrun = (int)id});
  }
  check(live == 257, "all sparse timers inserted");
  for (unsigned i = 0; i < 257; i++) {
    unsigned id = i * 17;
    check(timers[i].id == id, "ordered after insertion");
    check(find_timer(id) == &timers[i] && !find_timer(id + 1), "sparse lookup");
  }
  remember_timer((struct timer){.id = 17, .signal = SIGUSR2});
  check(live == 257 && find_timer(17)->signal == SIGUSR2 &&
            !find_timer(17)->overrun,
        "reused id replaces the whole entry");
  for (unsigned i = 0; i < 256; i++) {
    unsigned id = (i * 71 % 257) * 17;
    remove_timer(id);
    check(!find_timer(id) && live == 256 - i, "removed exactly once");
  }
  check(cap == 16 && find_timer(timers[0].id) == timers, "shrink to one entry");
  forget_timers();
}

int main(void) {
  sparse_ids();
  // 1. Deleted timers are removed from active tracking.
  int a = make_timer(SIGUSR1);
  int b = make_timer(SIGUSR2);
  int c = make_timer(SIGALRM);
  note_overrun((unsigned)c, 12);
  drop_timer(b);
  check(live == 2, "only two timers after deleting the middle one");
  long result, args[6] = {b};
  check(keep_time(SYS_timer_delete, args, &result) && result == -EINVAL &&
            live == 2,
        "failed deletion leaves the table alone");
  args[0] = c;
  check(keep_time(SYS_timer_getoverrun, args, &result) && result == 12,
        "moved timer retains overrun");
  siginfo_t info;
  info.si_timerid = a;
  check(describe_timer(&info) && info.si_signo == SIGUSR1,
        "timer a still active");
  info.si_timerid = b;
  check(!describe_timer(&info), "deleted timer b removed");
  info.si_timerid = c;
  check(describe_timer(&info) && info.si_signo == SIGALRM,
        "timer c still active");
  note_overrun((unsigned)b, 42);
  note_overrun((unsigned)a, 7);
  long over = 0, over_args[6] = {a};
  check(keep_time(SYS_timer_getoverrun, over_args, &over) && over == 7,
        "timer a overrun kept");
  drop_timer(a);
  drop_timer(c);

  // 2. Repeated create/delete cycles with 0-1 live timers at a time.
  const int cycles = 50000;
  for (int i = 0; i < cycles; i++) {
    int id = make_timer(SIGUSR1);
    check(live == 1 && cap <= 16, "bounded table with one active timer");
    drop_timer(id);
    check(live == 0, "no live timer after deletion");
  }
  long become_res = 0, none[6] = {0};
  keep_time(BECOME, none, &become_res);
  check(!withdrawn_timer(&info), "BECOME clears withdrawn timer");

  // 3. Active timers during BECOME are deleted and forgotten.
  enum { BATCH = 64 };
  int batch[BATCH];
  for (int i = 0; i < BATCH; i++)
    batch[i] = make_timer(SIGUSR2);
  for (int i = 0; i < BATCH; i += 2)
    drop_timer(batch[i]);
  check(live == BATCH / 2 && cap == BATCH, "half the batch is still active");
  for (int i = 1; i < BATCH; i += 2) {
    info.si_timerid = batch[i];
    check(describe_timer(&info) && info.si_signo == SIGUSR2,
          "odd timer active before BECOME");
  }
  keep_time(BECOME, none, &become_res);
  for (int i = 0; i < BATCH; i++) {
    info.si_timerid = batch[i];
    check(!describe_timer(&info), "timer removed after BECOME");
    check(syscall(SYS_timer_getoverrun, batch[i]) == -1 && errno == EINVAL,
          "kernel timer absent after BECOME");
  }
  check(!withdrawn_timer(&info), "BECOME clears withdrawn timer after batch");

  check(live == 0 && cap == 0 && !timers, "storage released after BECOME");
  int fresh = make_timer(SIGUSR1);
  info.si_timerid = fresh;
  check(describe_timer(&info) && info.si_signo == SIGUSR1,
        "can create a new timer after BECOME");
  drop_timer(fresh);
  puts("ok: timers.c tracks only live timers");
  return 0;
}
