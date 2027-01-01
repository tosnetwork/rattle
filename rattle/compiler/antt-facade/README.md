# Native proof interface tests

Copyright 2026 TOS Network

The compiler uses this Rust library to pass declarations, terms, interfaces and proofs to AnTT. To test that boundary directly on Windows x64, install Git, rustup, the MSVC C++ build tools and the Windows SDK. From the repository root in PowerShell run

```powershell
Push-Location antt
try {
    cargo test --locked -j 4 --manifest-path ../rattle/compiler/antt-facade/Cargo.toml --tests -- --test-threads=2
    if ($LASTEXITCODE) { throw "AnTT interface tests failed" }
} finally { Pop-Location }
```

Starting inside `antt` selects its pinned nightly. The standalone manifest uses the same six library dependencies as the Bazel target. Keep the registry package versions and checksums in its lock file aligned with [AnTT's lock](../../../antt/Cargo.lock). The bootstrap image and Bazel build still use their own definitions.

The suite checks a proof of `n ≤ n + 1`, rejects the same proof of `n + 1 ≤ n` and exercises stale interfaces, assumptions, holes and circular proofs. The concurrent file replacement test uses a Unix named pipe and is marked ignored on Windows. These tests call the compiler's proof interface directly. They do not run the Rattle source front end or prove an executable.
