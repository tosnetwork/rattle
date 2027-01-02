// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Adapt vromanov ac1b43c499 test/faults.h:285-311. Use the real entry
// instructions with a deterministic UTF-16 environment and command line.
#include "iat.h"
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#else
#include <sys/syscall.h>
#include <unistd.h>
#endif
#define API __attribute__((ms_abi))
extern void API prestart(void *);
static void *table[258];
static uint16_t environment[40 * 30010 + 1],
    word[] = {'x', 0xd800, 'y', 0xd834, 0xdd1e, 0xdc00, 0}, exe[] = {'a', 0};
static uint16_t *argv16[] = {exe, word};
static int scenario, allocations, released, said;
static void *API allocate(void *p, size_t n, unsigned how, unsigned access) {
  ++allocations;
  if ((scenario == 1 || scenario == 9) && allocations == 2)
    return NULL;
#ifdef _WIN32
  return VirtualAlloc(p, n, how, access);
#else
  return calloc(1, n);
#endif
}
static int API release(void *p, size_t n, unsigned how) {
  if (scenario == 5 || scenario == 10 || n || how != 0x8000)
    return 0;
  ++released;
#ifdef _WIN32
  return VirtualFree(p, n, how);
#else
  free(p);
  return 1;
#endif
}
static unsigned API ignore(unsigned n) { return 0; }
static void API finish(unsigned code) {
  if (scenario == 9 || scenario == 10)
    exit((int)code);
  exit(said && code == 1 &&
               ((scenario >= 1 && scenario <= 3) || scenario == 5 ||
                scenario == 6)
           ? 0
           : 15);
}
static uint16_t *API command(void) { return scenario == 6 ? NULL : exe; }
static uint16_t **API parse(uint16_t *cmd, int *n) {
  *n = 2;
  return scenario == 2 ? NULL : argv16;
}
static uint16_t *API env(void) { return scenario == 3 ? NULL : environment; }
static void *API standard(int which) { return which == -12 ? &said : NULL; }
static int API write_error(void *h, const char *text, unsigned count,
                           unsigned *wrote, void *over) {
  if (h == &said && count > 28 &&
      !memcmp(text, "This program could not start", 28))
    said = 1;
#ifndef _WIN32
  if (scenario == 9 || scenario == 10) {
    if (h != &said || over || write(2, text, count) != count)
      exit(26);
  }
#endif
  *wrote = count;
  return 1;
}
#ifndef _WIN32
static unsigned API slot(void) { return 0; }
static unsigned char thread_block[8192];
#endif
void API inspect_stack(uintptr_t *stack) {
  if ((uintptr_t)stack % 16)
    exit(20);
  if (scenario == 4) {
    if (allocations != 1 || released || stack[4] ||
        strcmp((char *)stack[1], "a"))
      exit(21);
    exit(0);
  }
  if (scenario == 7) {
    if (allocations != 2 || released != 1 || stack[4 + 140000] ||
        strcmp((char *)stack[4 + 139999], "A="))
      exit(22);
    exit(0);
  }
  if (scenario == 8) {
    if (allocations != 2 || released != 1 || stack[0] != 3 ||
        strcmp((char *)stack[2], "8") ||
        strcmp((char *)stack[3], "\xe7\x8c\xab\xf0\x9d\x84\x9e"))
      exit(23);
    int found = 0;
    for (int i = 5; stack[i]; i++) {
      char *s = (char *)stack[i];
      if (strncmp(s, "RATTLE_BIG_", 11))
        continue;
      if (strlen(s) != 90014 || memcmp(s + 90011, "\xe4\xb8\x80", 3))
        exit(24);
      ++found;
    }
    exit(found == 40 ? 0 : 25);
  }
  if (scenario || allocations != 2 || released != 1)
    exit(10);
  if (stack[0] != 2 || stack[3] || stack[44] || stack[45] || stack[46])
    exit(11);
  for (int i = 0; i < 40; i++) {
    char *s = (char *)stack[i + 4];
    if (strlen(s) != (size_t)(6 + (i % 2 ? 90000 : 30000)))
      exit(12);
    if (memcmp(s, "BIG", 3) || s[3] != '0' + i / 10 || s[4] != '0' + i % 10 ||
        s[5] != '=')
      exit(13);
    for (int k = 0; k < 30000; k++) {
      if (i % 2 ? memcmp(s + 6 + k * 3, "\xe4\xb8\x80", 3) : s[6 + k] != 'v')
        exit(14);
    }
  }
  if (strcmp((char *)stack[1], "a") ||
      strcmp((char *)stack[2], "x\xed\xa0\x80y\xf0\x9d\x84\x9e\xed\xb0\x80"))
    exit(16);
  char *last = (char *)stack[43];
  if (strcmp(last + strlen(last) + 1, "a"))
    exit(17);
  exit(0);
}
int main(int argc, char **argv) {
  scenario = argc > 1 ? atoi(argv[1]) : 0;
  uint16_t *at = environment;
  for (int i = 0; i < 40; i++) {
    *at++ = 'B';
    *at++ = 'I';
    *at++ = 'G';
    *at++ = '0' + i / 10;
    *at++ = '0' + i % 10;
    *at++ = '=';
    for (int k = 0; k < 30000; k++)
      *at++ = i % 2 ? 0x4e00 : 'v';
    *at++ = 0;
  }
  if (scenario == 4)
    environment[0] = 0;
  if (scenario == 7) {
    at = environment;
    for (int i = 0; i < 140000; ++i) {
      *at++ = 'A';
      *at++ = '=';
      *at++ = 0;
    }
    *at = 0;
  }
#define SLOT(name, value) table[2 + SLOT_##name] = (void *)(value)
#ifdef _WIN32
  SLOT(TlsAlloc, TlsAlloc);
#else
  if (syscall(SYS_arch_prctl, 0x1001, thread_block) != 0)
    return 18;
  SLOT(TlsAlloc, slot);
#endif
  SLOT(VirtualAlloc, allocate);
  SLOT(VirtualFree, release);
  SLOT(SetErrorMode, ignore);
  SLOT(GetCommandLineW, command);
  SLOT(CommandLineToArgvW, parse);
  SLOT(GetEnvironmentStringsW, env);
  SLOT(GetStdHandle, standard);
  SLOT(WriteFile, write_error);
#ifdef _WIN32
  if (scenario == 8) {
    SLOT(GetCommandLineW, GetCommandLineW);
    SLOT(CommandLineToArgvW, CommandLineToArgvW);
    SLOT(GetEnvironmentStringsW, GetEnvironmentStringsW);
  }
#endif
  SLOT(ExitProcess, finish);
#ifdef _WIN32
  // Keep the injected growth failure. Let Windows deliver the diagnostic
  // to the parent and report the actual process exit status.
  if (scenario == 9 || scenario == 10) {
    SLOT(GetStdHandle, GetStdHandle);
    SLOT(WriteFile, WriteFile);
    SLOT(ExitProcess, ExitProcess);
  }
#endif
  prestart(table);
  return 19;
}
