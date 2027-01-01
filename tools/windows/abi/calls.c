// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0

// Compile as either C or C++ with a C interface.
#ifdef __cplusplus
extern "C" {
#endif

typedef unsigned long long Word;
typedef struct {
  Word left;
  double middle;
  Word right;
} Triple;

typedef double (*Mixed)(Word, double, int, float, Word, double);
typedef Triple (*Transform)(Triple, Word, double, int, Word);

__declspec(dllexport) double mixed(Word a, double b, int c, float d, Word e,
                                   double f) {
  if (a != 0xfedcba9876543210ULL || b != 3.25 || c != -12345 || d != -2.5f ||
      e != 0x123456789abcdef0ULL || f != 17.75)
    return -1.0;
  return 123.5;
}

__declspec(dllexport) Triple transform(Triple in, Word a, double b, int c,
                                       Word d) {
  Triple out = {0, 0, 0};
  if (in.left == 11 && in.middle == -0.5 && in.right == 33 && a == 42 &&
      b == 5.25 && c == -7 && d == 0xf000000000000003ULL) {
    out.left = in.right;
    out.middle = b + in.middle;
    out.right = d;
  }
  return out;
}

__declspec(dllexport) int invoke(Mixed scalar, Transform aggregate) {
  Triple input = {72, -6.25, 99};
  if (scalar(0x8000000000000001ULL, -7.25, -44, 2.5f, 1234, -18.5) != 92.25)
    return 1;
  Triple result = aggregate(input, 48, 12.25, -42, 0xfeed000000000003ULL);
  if (result.left != 99 || result.middle != 6.0 ||
      result.right != 0xfeed000000000003ULL)
    return 2;
  return 0;
}

#ifdef __cplusplus
}
#endif
