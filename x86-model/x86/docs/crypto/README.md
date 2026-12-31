# Optional instructions on Linux x86-64

Copyright 2026 TOS Network

The [Linux host assumptions](../../../../rattle/compiler/backend/refinement/linux/specs/Executable.antt)
do not require AES, carry-less multiplication or SHA extensions. A program
cannot infer them from x86-64-v3. The [baseline backend](../../../../rattle/compiler/backend/codegen/baseline/src/vector/sha256.rt)
emits ordinary instructions for the two SHA-256 operations in MIR. There is
no verified source-level dispatch to these seven instructions here.

## What to run

From this directory, on Linux x86-64 with GCC or Clang and OpenSSL development
headers, build for the baseline CPU. Only the three functions with target
attributes may use the optional extensions.

```sh
out=$(mktemp -d)
cc -std=c11 -O2 -Wall -Wextra -Werror check.c -lcrypto -o "$out/check"
"$out/check"
"$out/check" --library-only
```

[check.c](check.c) checks each feature independently using the same leaves
as [Feature.antt](../../antt/X86/Config/Feature.antt). It prints each register
most significant byte first. An absent feature skips that group. A mismatch
exits with failure and names the check.

| CPUID bit | Direct samples | Arithmetic |
| --- | --- | --- |
| Leaf 1 ECX 25 | AESENC, AESENCLAST, AESKEYGENASSIST | [AES rounds and key words](../../antt/X86/Arith/Crypto/Aes.antt) |
| Leaf 1 ECX 1 | PCLMULQDQ | [Polynomial multiplication](../../antt/X86/Arith/Crypto/Polynomial.antt) |
| Leaf 7 subleaf 0 EBX 29 | SHA256RNDS2, SHA256MSG1, SHA256MSG2 | [SHA rounds and schedule](../../antt/X86/Arith/Crypto/Sha.antt) |

Both invocations also compare OpenSSL's SHA-256 digest and AES-128-GCM
ciphertext and tag with published results. With `--library-only` the probe
skips all direct instructions. OpenSSL still chooses its own implementation.
To exercise the fallback on a virtual CPU lacking all three features, run
`qemu-x86_64 -cpu Nehalem "$out/check"`. Expect three skips and
the library success line. A skip provides no hardware evidence.

For the model, set `ANTT_HOME` to an absolute path containing the built AnTT
and its libraries as described in the [model setup](../../../README.md).

```sh
../../../env.sh antt check --no-cache src
```

[The seven equalities](src/Lib.antt) check the arithmetic used by the
[instruction semantics](../../antt/X86/Insn/Simd/Crypto.antt). The check
enables AnTT's native natural numbers. The equalities cover the selected
inputs only. They do not establish decoding, end-to-end compiler refinement,
constant-time behavior or the correctness of an entire cryptographic library.

## Reading the samples

- [NIST AES-128](https://csrc.nist.gov/CSRC/media/Projects/Cryptographic-Standards-and-Guidelines/documents/examples/AES_Core128.pdf)
  gives the first block's state after the initial key addition and after
  round nine. A zero round key exposes round one's MixColumn result and
  the final ShiftRow result. Read the first printed NIST byte as the low
  byte of the register. The key-assist sample uses the same key and immediate
  1. Its expected value comes from the hardware and is checked in AnTT.
- [NIST SHA-256](https://csrc.nist.gov/CSRC/media/Projects/Cryptographic-Standards-and-Guidelines/documents/examples/SHA256.pdf)
  gives the state at t = 1 for `abc`. Compare A, B, E and F from high to low
  after two rounds. The two independent schedule checks use the first eight
  words of the two-block message. Their results come from hardware and the
  model. The full digest check uses `abc`.
- Carry-less multiplication selects both low halves and returns the full
  product of 0x57 and 0x83. This tests one operation used in GHASH.
  [NIST GCM-AES128 example 5](https://csrc.nist.gov/CSRC/media/Projects/Cryptographic-Standards-and-Guidelines/documents/examples/AES_GCM.pdf)
  exercises the library with 20 bytes of associated data, 60 bytes of
  plaintext and a 16-byte tag. All inputs are public test fixtures.

On a Xeon Platinum 8455C, GCC and Clang 21 produced the same seven results.
AnTT accepted all seven equalities without a cache. QEMU 6.2 with Nehalem,
Nehalem plus AES alone and Nehalem plus PCLMULQDQ alone ran zero, three and
one direct samples respectively. OpenSSL 3.0.2 matched both vectors in all
three runs.
