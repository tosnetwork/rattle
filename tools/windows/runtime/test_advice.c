// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Adapt vromanov/rattle-windows ac1b43c499 test/faults.h:520-528.
#include "iat.h"
#include <stdint.h>
#include <stdio.h>
#include <windows.h>

extern int64_t advise(void **cell, void *base, size_t length, unsigned advice);
void emulate(void) { abort(); }
void window_procedure(void) { abort(); }

static int calls;
static void *WINAPI fail_first(void *base, SIZE_T length, DWORD type,
                               DWORD prot) {
  if (++calls == 1)
    return NULL;
  return VirtualAlloc(base, length, type, prot);
}

int main(void) {
  DWORD slot = TlsAlloc();
  if (slot >= 64)
    return 1;
  void *cell[2 + SLOT_VirtualQuery + 1] = {NULL, (void *)(uintptr_t)slot};
  cell[2 + SLOT_VirtualAlloc] = VirtualAlloc;
  cell[2 + SLOT_VirtualFree] = VirtualFree;
  cell[2 + SLOT_VirtualQuery] = VirtualQuery;
  unsigned char *base =
      VirtualAlloc(NULL, 8192, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
  if (!base)
    return 2;
  base[0] = 42;
  if (advise(cell, base, 8192, 4) || base[0] != 0)
    return 3;
  DWORD old;
  base[4096] = 73;
  if (!VirtualProtect(base + 4096, 4096, PAGE_READONLY, &old))
    return 4;
  cell[2 + SLOT_VirtualAlloc] = fail_first;
  if (advise(cell, base, 8192, 0) || calls || base[4096] != 73)
    return 5;
  // A successful second region must not erase the first failure.
  int64_t result = advise(cell, base, 8192, 4);
  MEMORY_BASIC_INFORMATION info;
  if (result != -12 || calls != 2 ||
      VirtualQuery(base, &info, sizeof info) != sizeof info ||
      info.State != MEM_RESERVE || base[4096] != 0)
    return 6;
  if (!VirtualFree(base, 0, MEM_RELEASE) || !TlsFree(slot))
    return 7;
  puts("Windows madvise preserved the first recommit failure");
  return 0;
}
