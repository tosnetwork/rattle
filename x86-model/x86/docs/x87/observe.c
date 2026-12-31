// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0

// Standalone x86-64 Linux probe. Keep all ten bytes of each extended value.
#include <stdint.h>
#include <stdio.h>

typedef struct {
  unsigned char bytes[10];
} Extended;

static void print_bits(Extended value) {
  for (int i = 9; i >= 0; --i)
    printf("%02x", (unsigned)value.bytes[i]);
}

static void observe(uint16_t control, Extended input) {
  Extended cosine, sine;
  uint16_t status, saved;
  // With these finite inputs FSINCOS leaves cosine above sine. Capture
  // the status before either store can change the condition codes.
  __asm__ volatile("fnstcw %[saved]\n\t"
                   "fninit\n\t"
                   "fldcw %[control]\n\t"
                   "fldt %[input]\n\t"
                   "fsincos\n\t"
                   "fnstsw %[status]\n\t"
                   "fstpt %[cosine]\n\t"
                   "fstpt %[sine]\n\t"
                   "fninit\n\t"
                   "fldcw %[saved]"
                   : [saved] "=&m"(saved), [status] "=m"(status),
                     [cosine] "=m"(cosine), [sine] "=m"(sine)
                   : [control] "m"(control), [input] "m"(input)
                   : "st", "st(1)", "st(2)", "st(3)", "st(4)", "st(5)", "st(6)",
                     "st(7)");
  printf("%04x ", (unsigned)control);
  print_bits(input);
  putchar(' ');
  print_bits(cosine);
  putchar(' ');
  print_bits(sine);
  printf(" %04x\n", (unsigned)status);
}

int main(void) {
  puts("control input cosine sine status");
  for (unsigned mode = 0; mode < 4; ++mode) {
    for (unsigned sign = 0; sign < 2; ++sign) {
      for (unsigned power = 0; power < 3; ++power) {
        // Explicit integer bit, zero fraction, exponents for 1/2, 1 and 2.
        unsigned exponent = 0x3ffe + power;
        Extended input = {{0}};
        input.bytes[7] = 0x80;
        input.bytes[8] = (unsigned char)exponent;
        input.bytes[9] = (unsigned char)((exponent >> 8) | (sign << 7));
        observe((uint16_t)(0x037f | (mode << 10)), input);
      }
    }
  }
  return fflush(stdout) || ferror(stdout);
}
