# Target and proof coverage

Copyright 2026 TOS Network

The [compiler's machine assumptions](THREAT_MODEL.md#the-machine) apply to
Linux x86-64. This inventory separates the shipping path at `3237c1496` from
experimental branches. Each linked revision below identifies a separate source
tree. The experimental rows describe code and tests in those trees. Only the
scalar experiment below was run for this inventory. The Linux x86-64 theorem
applies to none of the experimental targets.

| Target and source | Build host | Emitter and artifact | Runtime and ABI | Test coverage in that tree | Proof boundary |
|---|---|---|---|---|---|
| Linux x86-64 [base](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/compiler/backend) | Linux x86-64 | Native x86 generators and ELF linker | Linux process model, Rattle runtime and SysV interfaces | MIR, baseline and optimized program tests, x86 model tests | Verified builds depend on the x86-64-v3 and Linux models. Foreign calls add assumptions. |
| Linux AArch64 [228](https://github.com/anthropics/rattle/tree/4e494c99286b75e7792331a0afa48db136ee8d91/rattle/tools/linux-aarch64) | Linux x86-64 | Reference front end, scalar MIR to A64 words, GNU as to ELF relocatable | No Rattle runtime. C caller, AAPCS64 integer subset, up to eight u64 arguments, result in x0 | C oracle under QEMU, assembler comparisons and rejected inputs | Two packing lemmas. No proof of instruction execution or of the object file. |
| Apple arm64 [3](https://github.com/anthropics/rattle/tree/cac21d71072961be3ae06b9f1768c1eaf074f7f1/rattle/compiler/backend/refinement/darwin) | macOS stage 0 workflow | A64 and Mach-O for macOS, iOS and simulator | Apple core, dyld and libSystem calling conventions | Encoding and memory litmus tests, zero program and invalid instruction controls | The process refinement requires linker evidence. Hardware, loading, signing decisions and libSystem remain trusted. The example uses `--unproved` for the front end. AnTT checks the signed Mach-O against MIR. |
| Linux AArch64 [1704](https://github.com/anthropics/rattle/tree/5cb489f86809b923fb2d2fa3ad480b9d547190c9/rattle/compiler/backend/arm64) | Linux x86-64 | Translates generated x86 functions to A64, links ELF | Translated runtime, x28 models the guest stack pointer. Hosted calls use ARM64 adapters | Linux output comparisons, ARM devices, instruction and barrier tests | `linked.py` compares linked programs under a single-thread model. `threads.py` checks barrier ordering separately. These checks give no general refinement theorem for the translator. |
| Windows x86-64 [1704](https://github.com/anthropics/rattle/tree/5cb489f86809b923fb2d2fa3ad480b9d547190c9/rattle/compiler/backend/runtime_windows) | Linux x86-64, Windows for execution | x86-64 PE with DLL imports | Windows x64 entry and callbacks, TLS and separate Rattle stack | Linux reference output, Windows PowerShell comparison of output, errors and exit codes | Conformance builds use --unproved. The Linux theorem does not describe PE loading, DLLs or Windows services. |
| Windows ARM64 [1659](https://github.com/anthropics/rattle/tree/d7dcc8886c376254790280b9c2bbfc4e86947c4d/rattle/windows-arm64) | Native Windows ARM64 | Subset compiler with LLVM MinGW, separate native self-build to PE | Windows ARM64 ABI and output adapter, native library uses Windows calls | Expression and control-flow cases, library tests including networking, repeated compiler builds | Restricted models check submitted programs subject to parser and adapter assumptions. Self-build byte equality checks no contracts. |

## Scalar reproduction

Use the source tree at `4e494c99286b75e7792331a0afa48db136ee8d91` for this
experiment. Follow the [tool prerequisites](https://github.com/anthropics/rattle/blob/4e494c99286b75e7792331a0afa48db136ee8d91/rattle/tools/linux-aarch64/README.md#try-it).
With its release AnTT on PATH, run from that checkout's root.

```sh
set -eu
cd rattle/tools/linux-aarch64
antt check --no-cache src
./tests/run.sh
```

The two functions exercise masked arithmetic and bit operations. For each, the
C oracle checks 49 boundary pairs and 4096 deterministic pairs. Separate cases
compare three instruction sequences and require four unsupported functions to
fail without producing an object. The first failure stops the script.

Before extending the compiler theorem, account for the reference front end's
x86 layout assumptions, A64 instruction semantics, register preservation,
stack alignment, ELF relocation and loading. Strict MIR arithmetic faults on
overflow while these instructions wrap. Every intermediate unsigned result
must fit, even when the final result would fit after a later subtraction.
A scalar return gives no evidence about pointers, system calls, exceptions,
threads or the memory ordering of atomic operations.

### Local observation

On 2026-12-30, an x86-64 Ubuntu 22.04.5 host checked both AArch64 modules
at the revision above with a prebuilt AnTT. All 22 declarations were admitted
with no holes. The native nat, char and string extensions were enabled.
The prebuilt checker's SHA-256 digest was
`ac477622e0bfdcc9ec1851b647978545afd563891396c81104e40e8c85eb9df2`.
GNU binutils 2.38, GCC 11.4 and QEMU user mode 6.2 completed both sets of
4145 comparisons, all three encoding checks and all four rejection checks.
These are emulated runs. No Apple or Windows build was run for this inventory.

## A proposed device operation

The [word inversion example](../examples/device_reference/README.md) uses a
sequential Linux implementation to specify one invocation. It lists what
a device backend would need to prove about indexing, memory and completion.
There is no device artifact in this inventory.

## x87 hardware observations

The [x87 inventory](../../x86-model/x86/docs/x87/README.md) maps the modeled
server families to available hardware samples and explains how to repeat the
FSINCOS comparison. It makes no additional compiler correctness claim.

## Optional x86 cryptographic instructions

The [instruction checks](../../x86-model/x86/docs/crypto/README.md) compare
seven CPU results with AnTT arithmetic and exercise library test vectors when
extensions are absent. The Linux target makes no AES, PCLMULQDQ or SHA
requirement. Rattle's baseline SHA-256 steps use ordinary instructions.

## Linux system call filters

The [single-write example](../examples/filter_launch/README.md) tests a
launch policy against the Linux x86-64 runtime requirements. It also shows
what happens when installation fails or a required call is denied.
