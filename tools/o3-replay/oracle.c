// Copyright 2026 TOS Network
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>

extern uint64_t dispatch(uint64_t);

static int check(uint64_t key, uint64_t expected) {
  uint64_t found = dispatch(key);
  if (found == expected)
    return 0;
  fprintf(stderr, "key=%016" PRIx64 " expected=%" PRIu64 " found=%" PRIu64 "\n",
          key, expected, found);
  return 1;
}

int main(int argc, char **argv) {
  if (argc != 3)
    return 2;
  unsigned dims = atoi(argv[1]);
  int stuck = atoi(argv[2]);
  const unsigned axis[] = {0,  2,  5,  8,  10, 13, 17, 21, 25,
                           29, 33, 37, 41, 45, 49, 53, 63};
  if (dims < 2 || dims > sizeof(axis) / sizeof(axis[0]))
    return 2;
  unsigned count = 1u << dims, seven = 0;
  for (unsigned i = 0; i < count; ++i) {
    uint64_t key = UINT64_C(0x1000000000000008);
    unsigned differences = 0;
    for (unsigned j = 0; j < dims; ++j) {
      unsigned bit = (i >> j) & 1;
      key |= (uint64_t)bit << axis[j];
      differences += bit != ((0x15addau >> j) & 1);
    }
    uint64_t expected = differences < dims / 2 ? 11 : 7;
    if (check(key, expected))
      return 1;
    seven += expected == 7;
    if (!stuck &&
        (check(key ^ 16, 19) || check(key ^ (UINT64_C(1) << 60), 19) ||
         check(key ^ 8, 19) || check(key | (UINT64_C(1) << 62), 19)))
      return 1;
  }
  printf("%u %u %u %u\n", count, seven, count - seven, stuck ? 0 : 4 * count);
  return 0;
}
