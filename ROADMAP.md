# Rattle — TOS Network Edition roadmap

Copyright 2026 TOS Network

## Full native Windows support

Our goal is to let developers **build, run and verify Rattle programs entirely on Windows**, while preserving the existing Linux guarantees and extending formal verification to Windows executables. We plan to support x86-64 first and ARM64 next. Neither target should require WSL or a Linux build machine for the native workflow.

### Where we are

The Windows experiments below run on native hosts without WSL. The verified executable target remains x86-64 Linux.

| Milestone | Evidence on Windows | Remaining work |
|---|---|---|
| 1. AnTT on x64 | [Native proofs and cache checks](https://github.com/tosnetwork/rattle/actions/runs/53103263967) and [Rattle contracts](https://github.com/tosnetwork/rattle/actions/runs/53112205379) passed. | Retain these regression tests. The contracts describe Linux behavior. |
| 2. Compiler and runtime | The [x64 preview](tools/windows/BOOTSTRAP.md) runs `bank` and [calls MSVC code in both directions](https://github.com/tosnetwork/rattle/actions/runs/53120947246). | Resolve or document [corpus differences](tools/windows/CORPUS.md), including networking and process termination. |
| 3. Self-hosting and distribution | [Three-stage x64 bootstrap](https://github.com/tosnetwork/rattle/actions/runs/53107080350) and [offline installation on a second host](https://github.com/tosnetwork/rattle/actions/runs/53122196790) passed. | The preview depends on an external compiler seed. Reproducible release packaging remains open. |
| 4. Executable verification | The [conditional x64 model](tools/windows/mapping/README.md) checks PE layout and selected startup and ABI properties. | Connect the linked bytes to the MIR contracts and prove execution under a Windows model. |
| 5. ARM64 | A [native sample](https://github.com/tosnetwork/rattle/pull/320) returned 42 as predicted by its model. | Complete the compiler bootstrap, runtime, distribution and ARM64 executable proofs. |

For current build instructions, see [Getting Started](README.md#getting-started).

### Milestones and acceptance criteria

The first four milestones target Windows x86-64. Work on the Windows model should start alongside the runtime design so that each interface has an explicit contract.

| Milestone | Evidence required to mark it complete |
| --- | --- |
| 1. Native AnTT and proof checking | Build and run AnTT from a clean Windows checkout. Check the same positive and negative proof fixtures on Windows and Linux. Exercise cold and warm caches, checker changes and missing build identity. Check valid Rattle contracts and reject deliberately invalid ones on the Windows host. Record which target each proof describes. |
| 2. Native compiler and runtime | Run the compiler on Windows, emit PE32+ executables and run them there. Start with the [bank example](rattle/tests/first_programs/bank), then cover the standard library, files, threads, memory, networking, DLL imports and callbacks. Test the Windows x64 calling convention against independently compiled C callers and callees. |
| 3. Self-hosting, optimization and distribution | Document the initial seed and its trust assumptions. Bootstrap on Windows and compare the last two optimized compiler stages byte for byte. Test baseline and O3 builds against the Linux corpus, including expected failures. Account for every platform difference. Publish reproducible build instructions, checksums and a native package tested on a clean machine. |
| 4. End-to-end verification of Windows executables | Connect MIR contracts to the behavior of the actual linked PE bytes under a documented Windows model. Check the proof independently, demonstrate it on executable examples and reject mismatched binaries, target models and invalid proofs. Publish the theorem, assumptions and unsupported features. |
| 5. Native Windows ARM64 | Repeat milestones 1–4 on native ARM64 hardware. Validate the ARM64 ABI, instruction semantics, atomics and memory ordering. Require architecture-specific evidence for self-hosting and the executable theorem. |

### What a verified Windows build must establish

Running a proof checker on Windows establishes a **host** capability. A proof about a Linux process still describes a Linux process. A Windows **target** verdict must bind the checked program to the emitted image and its execution environment.

- Preserve the existing [Linux threat model](rattle/docs/THREAT_MODEL.md) and regression suites. Keep the trusted source-to-MIR step explicit. Document every new trusted component and assumption for Windows.
- Cover code generation, calling conventions, stack and thread-local storage, PE linking, relocation, loader behavior, imported functions and runtime interactions with Windows. State what the model assumes about the OS, processor, concurrency and external libraries.
- Keep experimental code generation available separately from verified builds. If a required proof or target model is missing, the verified path must refuse the build. Include negative tests that change code bytes or a relocation after checking.
- Report results by host, target, architecture, optimization level and OS version. Distinguish cross-compilation, emulation and native runs. Record skipped cases and expected differences. Retain Linux proof and executable checks alongside Windows CI.

### Community work to evaluate

These are reports from other projects. Reproduce the relevant results in this fork before claiming support. Compare against the latest upstream source first, retain attribution and license notices, and review each port independently.

| Reference | What we can learn | Limits of the evidence |
| --- | --- | --- |
| [Windows x86-64 proposal #1704](https://github.com/anthropics/rattle/pull/1704) · `5cb489f86` | PE32+ emission, Windows runtime, DLLs and callbacks. The author reports 462 of 466 programs matched Linux on Windows Server 2022 and 2025. Investigate the other four cases. | The report compares generated functions and describes system-layer differences. It provides no whole-program Windows theorem. Desktop Windows was outside that test. |
| [Windows ARM64 proposal #1659](https://github.com/anthropics/rattle/pull/1659) · `8d3ca7598` | Native AnTT, a self-hosting compiler driver, Windows library support and a separate proof checker. | The reported bootstrap omits proof checking. The separate checker verifies claims about x86-64 Linux programs. |
| [Rattle Foundation preview 4](https://github.com/rattle-foundation/rattle/releases/tag/v0.1.0-preview.4) · [project report](https://github.com/anthropics/rattle/issues/1808) | Windows x86-64 packages for AnTT and Rattle provide a reference for installation and native build and run workflows. | The project reports program proofs on Linux for this preview. A Windows download alone establishes no Windows verification guarantee. |
