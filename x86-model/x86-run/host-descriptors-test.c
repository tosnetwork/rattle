// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Exercise the host bridge without starting a Lean runtime or a guest.
#define _GNU_SOURCE
#include <assert.h>
#include <dirent.h>
#include <limits.h>
#include <sys/wait.h>

#include "host.c"

static int descriptor_count(void) {
  DIR* dir = opendir("/proc/self/fd");
  assert(dir);
  int count = 0;
  struct dirent* entry;
  while ((entry = readdir(dir))) {
    if (entry->d_name[0] != '.') count++;
  }
  assert(closedir(dir) == 0);
  return count - 1;  // Exclude the directory itself.
}

// Only the fixture process has this limit. Existing descriptors still work.
static void exhaust(void) {
  struct rlimit limit;
  assert(getrlimit(RLIMIT_NOFILE, &limit) == 0);
  limit.rlim_cur = 0;
  assert(setrlimit(RLIMIT_NOFILE, &limit) == 0);
}

static int response;

static void* reply_to_fork(void* arg) {
  struct line* line = arg;
  await(&line->asked);
  line->result = response;
  assert(sem_post(&line->answered) == 0);
  return NULL;
}

static void child_case(int number, int fail) {
  struct child slots[2] = {0};
  children = slots;
  struct line* line = mmap(NULL, sizeof *line, PROT_READ | PROT_WRITE,
                           MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
  assert(line != MAP_FAILED);
  assert(sem_init(&line->asked, 0, 0) == 0);
  assert(sem_init(&line->answered, 0, 0) == 0);
  line->args[0] = SIGCHLD;
  response = number;
  pthread_t thread;
  assert(pthread_create(&thread, NULL, reply_to_fork, line) == 0);
  if (fail) exhaust();
  fork_child(line);
  assert(!fail);
  assert(pthread_join(thread, NULL) == 0);
  struct child* child = &slots[NEW_CHILD];
  assert(child->memory && child->number == number);
  int fd = child->end;
  assert((fd < 0) == (number == INT_MAX));
  assert(ended(fd));
  errno = 0;
  forget(child);
  assert(!child->memory && errno != EBADF);
  if (fd >= 0) assert(fcntl(fd, F_GETFD) == -1 && errno == EBADF);
  struct shmid_ds info;
  assert(shmctl(line->args[2], IPC_STAT, &info) == -1);
  assert(errno == EINVAL || errno == EIDRM);
  assert(sem_destroy(&line->asked) == 0);
  assert(sem_destroy(&line->answered) == 0);
  assert(munmap(line, sizeof *line) == 0);
}

int main(int argc, char** argv) {
  assert(argc == 3 && !strcmp(argv[1], "--boot"));
  alarm(5);
  int before = descriptor_count();
  if (!strcmp(argv[2], "yield")) {
    for (int i = 0; i < 256; i++) host_yield();
  } else if (!strcmp(argv[2], "inherited")) {
    int fd = open("/dev/null", O_RDWR);
    assert(fd >= 0 && (size_t)fd < sizeof inherited);
    inherited[fd] = 1;
    assert(close(fd) == 0);
    host_yield();
    assert(fcntl(fd, F_GETFD) >= 0);
    assert(close(fd) == 0);
  } else if (!strcmp(argv[2], "open-error")) {
    exhaust();
    host_yield();
    return 1;
  } else if (!strcmp(argv[2], "pidfd-error")) {
    child_case(getpid(), 1);
  } else if (!strcmp(argv[2], "gone")) {
    child_case(INT_MAX, 0);
  } else {
    assert(!strcmp(argv[2], "exited"));
    pid_t pid = fork();
    assert(pid >= 0);
    if (!pid) _exit(0);
    siginfo_t info = {0};
    assert(waitid(P_PID, pid, &info, WEXITED | WNOWAIT) == 0);
    child_case(pid, 0);
    int status;
    assert(waitpid(pid, &status, 0) == pid && status == 0);
  }
  int after = descriptor_count();
  fprintf(stderr, "%s descriptors %d -> %d\n", argv[2], before, after);
  return before != after;
}
