// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Supply snapshots to Windows. The sampled code is read-only data.
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <windows.h>

struct sample {
  unsigned row, pc, depth, saved[16];
};
#include "fixture.h"

int main(void) {
  DWORD64 stack[1024];
  DWORD64 *ret = &stack[1023];
  for (unsigned i = 0; i < 1024; ++i)
    ret[-(int)i] = 0x1200000000ull + i;
  DWORD64 base = (uintptr_t)image;
  for (unsigned i = 0; i < sizeof(samples) / sizeof(samples[0]); ++i) {
    const struct sample *s = &samples[i];
    if (s->depth >= 1024)
      return 1;
    CONTEXT ctx = {0};
    ctx.Rip = base + s->pc;
    ctx.Rsp = (uintptr_t)(ret - s->depth);
    RUNTIME_FUNCTION row;
    memcpy(&row, image + s->row, sizeof(row));
    PVOID handler = NULL;
    DWORD64 frame = 0;
    RtlVirtualUnwind(UNW_FLAG_NHANDLER, base, ctx.Rip, &row, &ctx, &handler,
                     &frame, NULL);
    if (ctx.Rip != *ret || ctx.Rsp != (uintptr_t)(ret + 1)) {
      printf("wrong return at sample %u, RVA %x\n", i, s->pc);
      return 2;
    }
    const DWORD64 regs[16] = {0,       0,       0,       ctx.Rbx, 0, ctx.Rbp,
                              ctx.Rsi, ctx.Rdi, 0,       0,       0, 0,
                              ctx.R12, ctx.R13, ctx.R14, ctx.R15};
    for (unsigned r = 0; r < 16; ++r) {
      DWORD64 expected = s->saved[r] ? ret[-(int)s->saved[r]] : 0;
      if (regs[r] != expected) {
        printf("wrong register %u at sample %u, RVA %x\n", r, i, s->pc);
        return 3;
      }
    }
  }
  printf("RtlVirtualUnwind passed %zu snapshots\n",
         sizeof(samples) / sizeof(samples[0]));
  return 0;
}
