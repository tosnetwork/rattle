# Windows x64 preview installation

Copyright 2026 TOS Network

Use a trusted copy of `install-preview.ps1` and an experimental
`rattle-x64-windows.zip` from a trusted build. Get its SHA-256 digest
independently of the archive. The installer cannot authenticate a digest
supplied by an untrusted party. The preview compiler builds unproved programs.

In a native x64 Windows PowerShell 5.1 session, set `$expected` to the
64 hexadecimal digits from the trusted build record. Use an existing
parent and a new installation directory. Avoid commas and keep paths short.

```powershell
$ErrorActionPreference = 'Stop'
$kit = Join-Path $env:LOCALAPPDATA 'Rattle preview'
.\install-preview.ps1 -Archive .\rattle-x64-windows.zip -Sha256 $expected -Destination $kit
```

The installer checks the archive before extraction, checks the file list
and digests in a temporary directory and moves the installation into place
only after successful checks. It never runs the compiler. For a check
without installing, replace `-Destination $kit` with `-VerifyOnly`.
No PATH or registry changes are made. Keep personal sources outside the
installation directory.

## Fresh host acceptance

Copy only the trusted installer, `accept-preview.ps1` and the trusted
`rattle-x64-windows.zip` to a separate disposable x64 Windows machine.
Keep the three files together. Supply the trusted archive digest from
the build record. The acceptance script **executes code from the archive**.
Use a nonprivileged account without credentials.

```powershell
.\accept-preview.ps1 -Sha256 $expected
```

The script installs into a new temporary directory, copies the bank
source outside the kit and builds it in Dev, explicit baseline and O3
modes with only System32 on PATH. Each run must exit zero and produce
the exact output pinned from `rattle/tests/first_programs/bank/expected.txt`.
The script logs the OS version, compiler identity and results, restores
PATH and removes its temporary tree.

The bootstrap job additionally runs this script offline in a pinned
Windows Server Core 2025 container. Only the three input files are
mounted read-only. The staging digest checks the handoff from the build
job. It does not authenticate the publisher. The container has a fresh
filesystem and shares the host kernel. Record a separate machine run
before claiming independent host acceptance.

On hosted runners the workflow starts the Docker service if stopped
and waits up to two minutes for a Windows engine before the pinned
image pull. Both container checks fail if the engine stays unavailable.
The installed compiler itself does not require Docker.

With the manual `reseed` option or on the dedicated
`windows/clean-install` branch, a successful bootstrap also transfers
the unproved preview ZIP and both PowerShell scripts to
a second hosted Windows Server 2025 VM. The test artifact is available
to repository readers for one day. It is an experimental CI input,
without release signing or a Windows correctness theorem.

The receiving job has no checkout. It compares VM UUIDs and checks
all three file digests against the build job's outputs before running
the same offline Server Core test as ContainerUser. The VM comparison
distinguishes guest systems, without requiring separate physical hosts.
The digests detect transfer differences. Trust still rests on the build
job and the CI service.
