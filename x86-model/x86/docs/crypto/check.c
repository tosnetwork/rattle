// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0

// Test vectors only. Build for baseline x86-64 and enable each extension
// locally.
#include <cpuid.h>
#include <immintrin.h>
#include <openssl/evp.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void require(int ok, const char *what) {
  if (!ok) {
    fprintf(stderr, "failed %s\n", what);
    exit(EXIT_FAILURE);
  }
}

// Print and compare in the model's notation, most significant byte first.
static void check_vector(const char *name, __m128i value,
                         const char *expected) {
  uint8_t bytes[16];
  char text[33];
  memcpy(bytes, &value, sizeof bytes);
  for (int i = 0; i < 16; ++i)
    snprintf(text + 2 * i, 3, "%02x", (unsigned)bytes[15 - i]);
  printf("%s %s\n", name, text);
  require(strcmp(text, expected) == 0, name);
}

__attribute__((target("sha"), noinline)) static void sha_examples(void) {
  // NIST SHA-256, "abc". Lanes 0 and 1 hold W[t] + K[t].
  __m128i cdgh = _mm_set_epi32(0x3c6ef372, 0xa54ff53a, 0x1f83d9ab, 0x5be0cd19);
  __m128i abef = _mm_set_epi32(0x6a09e667, 0xbb67ae85, 0x510e527f, 0x9b05688c);
  __m128i sums = _mm_set_epi32(0, 0, 0x71374491, 0xa3ec9318);
  check_vector("SHA256RNDS2", _mm_sha256rnds2_epu32(cdgh, abef, sums),
               "5a6ad9ad5d6aebcd78ce7989fa2a4622");
  // Independent instruction samples with W[0..8] of NIST's two-block input.
  __m128i first = _mm_set_epi32(0x64656667, 0x63646566, 0x62636465, 0x61626364);
  __m128i next = _mm_set_epi32(0x68696a6b, 0x6768696a, 0x66676869, 0x65666768);
  check_vector("SHA256MSG1", _mm_sha256msg1_epu32(first, next),
               "aa217fe1ff42247f3c57412480f45640");
  check_vector("SHA256MSG2", _mm_sha256msg2_epu32(first, next),
               "3b893a19e8c5ec92fac627c89ae408a7");
}

__attribute__((target("aes"), noinline)) static void aes_examples(void) {
  // A zero round key exposes the state before KeyAddition in AES_Core128.
  __m128i first = _mm_set_epi64x(0x16585c7a996bca42ULL, 0x304dee06f4abbf40ULL);
  __m128i last = _mm_set_epi64x(0xc482f1742e11e7a4ULL, 0x494d3388ebc736bbULL);
  __m128i key = _mm_set_epi64x(0x3c4fcf098815f7abULL, 0xa6d2ae2816157e2bULL);
  check_vector("AESENC", _mm_aesenc_si128(first, _mm_setzero_si128()),
               "59261aba54ae1ae0ca158697c2169f52");
  check_vector("AESENCLAST", _mm_aesenclast_si128(last, _mm_setzero_si128()),
               "31e305923bc6a149e91394c41c82c3ea");
  check_vector("AESKEYGENASSIST", _mm_aeskeygenassist_si128(key, 1),
               "01eb848beb848a013424b5e524b5e434");
}

__attribute__((target("pclmul"), noinline)) static void polynomial(void) {
  __m128i a = _mm_cvtsi32_si128(0x57);
  __m128i b = _mm_cvtsi32_si128(0x83);
  check_vector("PCLMULQDQ", _mm_clmulepi64_si128(a, b, 0),
               "00000000000000000000000000002b79");
}

static void library_examples(void) {
  // NIST SHA-256 and GCM-AES128 example 5. All strings below are fixed octets.
  static const unsigned char sha[] =
      "\xba\x78\x16\xbf\x8f\x01\xcf\xea\x41\x41\x40\xde\x5d\xae\x22\x23"
      "\xb0\x03\x61\xa3\x96\x17\x7a\x9c\xb4\x10\xff\x61\xf2\x00\x15\xad";
  static const unsigned char key[] =
      "\xfe\xff\xe9\x92\x86\x65\x73\x1c\x6d\x6a\x8f\x94\x67\x30\x83\x08";
  static const unsigned char iv[] =
      "\xca\xfe\xba\xbe\xfa\xce\xdb\xad\xde\xca\xf8\x88";
  static const unsigned char aad[] =
      "\x3a\xd7\x7b\xb4\x0d\x7a\x36\x60\xa8\x9e\xca\xf3\x24\x66\xef\x97"
      "\xf5\xd3\xd5\x85";
  static const unsigned char message[] =
      "\xd9\x31\x32\x25\xf8\x84\x06\xe5\xa5\x59\x09\xc5\xaf\xf5\x26\x9a"
      "\x86\xa7\xa9\x53\x15\x34\xf7\xda\x2e\x4c\x30\x3d\x8a\x31\x8a\x72"
      "\x1c\x3c\x0c\x95\x95\x68\x09\x53\x2f\xcf\x0e\x24\x49\xa6\xb5\x25"
      "\xb1\x6a\xed\xf5\xaa\x0d\xe6\x57\xba\x63\x7b\x39";
  static const unsigned char ciphertext[] =
      "\x42\x83\x1e\xc2\x21\x77\x74\x24\x4b\x72\x21\xb7\x84\xd0\xd4\x9c"
      "\xe3\xaa\x21\x2f\x2c\x02\xa4\xe0\x35\xc1\x7e\x23\x29\xac\xa1\x2e"
      "\x21\xd5\x14\xb2\x54\x66\x93\x1c\x7d\x8f\x6a\x5a\xac\x84\xaa\x05"
      "\x1b\xa3\x0b\x39\x6a\x0a\xac\x97\x3d\x58\xe0\x91";
  static const unsigned char tag[] =
      "\xf0\x7c\x25\x28\xee\xa2\xfc\xa1\x21\x1f\x90\x5e\x1b\x6a\x88\x1b";
  _Static_assert(sizeof key == 17 && sizeof iv == 13 && sizeof tag == 17,
                 "GCM vector lengths");
  _Static_assert(sizeof ciphertext == sizeof message, "GCM ciphertext length");
  unsigned char digest[EVP_MAX_MD_SIZE];
  unsigned int size = 0;
  require(EVP_Digest("abc", 3, digest, &size, EVP_sha256(), NULL) == 1 &&
              size == sizeof sha - 1 && memcmp(digest, sha, size) == 0,
          "SHA-256");
  EVP_CIPHER_CTX *ctx = EVP_CIPHER_CTX_new();
  require(ctx != NULL, "EVP_CIPHER_CTX_new");
  unsigned char output[sizeof message + EVP_MAX_BLOCK_LENGTH];
  unsigned char actual_tag[16];
  int n = 0, tail = 0;
  int ok =
      EVP_EncryptInit_ex(ctx, EVP_aes_128_gcm(), NULL, key, iv) == 1 &&
      EVP_EncryptUpdate(ctx, NULL, &n, aad, sizeof aad - 1) == 1 &&
      EVP_EncryptUpdate(ctx, output, &n, message, sizeof message - 1) == 1 &&
      EVP_EncryptFinal_ex(ctx, output + n, &tail) == 1 &&
      EVP_CIPHER_CTX_ctrl(ctx, EVP_CTRL_GCM_GET_TAG, sizeof actual_tag,
                          actual_tag) == 1;
  EVP_CIPHER_CTX_free(ctx);
  require(ok && n + tail == (int)sizeof ciphertext - 1 &&
              memcmp(output, ciphertext, sizeof ciphertext - 1) == 0 &&
              memcmp(actual_tag, tag, sizeof actual_tag) == 0,
          "AES-128-GCM");
  puts("OpenSSL SHA-256 and AES-128-GCM passed");
}

int main(int argc, char **argv) {
  require(argc == 1 || (argc == 2 && !strcmp(argv[1], "--library-only")),
          "usage: check [--library-only]");
  unsigned a, b, c, d;
  int leaf1 = argc == 1 && __get_cpuid(1, &a, &b, &c, &d);
  if (leaf1 && (c & bit_AES))
    aes_examples();
  else
    puts("skip AES");
  if (leaf1 && (c & bit_PCLMUL))
    polynomial();
  else
    puts("skip PCLMULQDQ");
  if (argc == 1 && __get_cpuid_count(7, 0, &a, &b, &c, &d) && (b & bit_SHA))
    sha_examples();
  else
    puts("skip SHA");
  library_examples();
  return 0;
}
