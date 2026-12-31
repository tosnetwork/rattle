# Which x87 results have hardware observations?

Copyright 2026 TOS Network

The [model claim](../CLAIM.md) reports sampled checks on server processors.
The original chip tests are absent from the repository. The table separates
the families named in [Chip.lean](../../lean/X86/Chip/Chip.lean) from raw
observations available here. A dash means we have no per-chip fixture.
The claim explicitly lists Haswell, Broadwell, small cores and client parts
as untested. Matching the model on a server does not establish a result
for a client with the same CPUID model.

| Server family | Representative signature (hex) | Local FSINCOS observations |
| --- | --- | --- |
| Skylake-SP | 50654 | — |
| Cascade Lake-SP | 50657 | — |
| Ice Lake-SP | 606A6 | — |
| Sapphire Rapids | 806F8 | [Xeon Platinum 8455C](xeon-8455c.txt) |
| Emerald Rapids | C06F2 | — |
| Granite Rapids-SP or -AP | A06D1 | — |
| Zen 1 EPYC 7001 | 800F12 | — |
| Zen 2 EPYC 7002 | 830F10 | — |
| Zen 3 EPYC 7003 | A00F11 | — |
| Zen 4 EPYC 9004 | A10F11 | — |
| Zen 5 EPYC 9005 | B00F21 | — |

The EPYC list excludes dense cores. `Chip.includes` ignores stepping except
for Skylake (0–4) and Cascade Lake (5–7). For measured evidence,
[`CpuModel.fits`](../../lean/X86/Chip/Claim.lean) also requires the vendor
and its listed features. It skips the signature check under a hypervisor.
A reported signature alone does not establish a valid configuration.

## What the model assumes

Manual evidence leaves `knownResult` empty while retaining the manual profile.
Measured evidence fixes results where [Estimates.lean](../../lean/X86/Chip/Estimates.lean)
supplies them. All six Xeon families share [IntelFunctions](../../lean/X86/Chip/IntelFunctions.lean)
and all five EPYC families share [AmdFunctions](../../lean/X86/Chip/AmdFunctions.lean).
Applying a vendor fit to every family or an unsampled operand is an extrapolation.

For an instruction-level comparison, start from the initialized x87 state,
load the row's control word and input, then follow
[FSINCOS](../../lean/X86/Insn/X87/Arithmetic.lean) with measured evidence for
the selected family. Compare ST(0) to cosine and ST(1) to sine before popping.
[`X87Functions.answer`](../../lean/X86/Chip/X87Functions.lean) encodes a step
and a C1 contribution in bit 5. The Intel fit uses the paired cosine for C1.
Compare the final rounded registers and status after both paired operations.
The intermediate step cannot be compared directly to an 80-bit result.

## Repeat the hardware comparison

Run [observe.c](observe.c) as a standalone process on x86-64 Linux. It resets
the x87 stack and status for each row. Choose an allowed logical CPU, record
the processor name, vendor, family, model, stepping, microcode, virtualization
environment and compiler, and keep a separate file for each run.

```sh
cpu=7
awk -v cpu="$cpu" 'BEGIN { RS="" } $3 == cpu { print }' /proc/cpuinfo
gcc --version
gcc -std=c11 -O2 -Wall -Wextra -Werror observe.c -o observe
taskset -c "$cpu" ./observe > observed.txt
diff -u xeon-8455c.txt observed.txt
```

The fixture came from logical CPU 7, GenuineIntel family 6, model 143,
stepping 8, microcode 0x2b000661. No virtualization was detected by
`systemd-detect-virt`. GCC 15.2 and Clang 21.1.8 each produced identical
files at -O0 and -O2.

Each row has hexadecimal control, input, cosine, sine and status fields.
The three extended values retain all ten bytes, most significant first.
Inputs are ±0.5, ±1 and ±2 radians. Control words 037f, 077f, 0b7f and 0f7f
select nearest, down, up and toward zero with masked exceptions and extended
precision. Status is captured immediately after FSINCOS, before either store.

For a difference, repeat on the same CPU and retain both rows keyed by
control and input. Separate the two result fields, exception flags (003f),
C1 (0200), C2 (0400) and stack top (3800). Treat undefined C0 and C3 as
diagnostic only. A raw difference between chips alone cannot identify a
model error. These 24 rows exercise one instruction on one reported CPU.
We did not run the Lean model or test special operands or other functions.
