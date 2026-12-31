# Running a single write under a Linux filter

Copyright 2026 TOS Network

This experiment evaluates [@kixelated's proposal](https://github.com/anthropics/rattle/issues/1772)
for a typed interface. Keep installation in a single-threaded launcher for
now. The Rattle program starts with a fixed policy. A library that changes
the policy during execution would also need to model that change and prove
that all later operations still have the permissions they need.

## Run the example

From the rattle directory with the compiler built, use Linux x86-64 LP64,
a C compiler, Linux headers, Bash, GNU timeout and an executable temporary
directory. The host must permit unprivileged seccomp filters and the calls
listed below. Use a disposable test environment with ordinary user privileges.

```sh
bazel build --define checked=off //examples/filter_launch:one
bash examples/filter_launch/test.sh
```

Each launcher runs in a separate child. It checks that getpid works before
installation and fails with EPERM afterwards. It then replaces itself with
the sample in a private directory. Only the launcher and its descendants
acquire the restrictions. The script checks the following outcomes.

| Case | Expected result |
| --- | --- |
| Before and after the experiment | Exit 0 and write `filter-ok` plus a newline |
| Allow the required calls | Same ten bytes and exit 0 |
| Remove write | The raw write returns -EPERM. No output and exit 41 |
| Submit a zero-length program | The launcher observes Filter(EINVAL), prints stage=2 errno=22 on stderr and exits 0 without launching the sample |

Exit 42 indicates another write result. The two negative controls deliberately
violate the proposed interface. Failure to install the valid policy fails the
test. No child retries execution without its requested filter.

## Which calls must pass?

[NeedsCall and IsHost](../../compiler/backend/refinement/linux/specs/Executable.antt)
require the filter to pass usual arguments for every reachable operation.
Even returning EPERM violates that requirement for a needed call. A trace
of the successful path alone cannot determine the set.

* Startup and exit need sysinfo, getrlimit, rt_sigaction, rt_sigprocmask
  and exit_group. The stack probe uses rt_sigprocmask operation 3 to read
  an address. The kernel can return EINVAL for that operation.
* The sample uses write. The [machine assumptions](../../compiler/backend/refinement/DETAILS.md)
  also require restart_syscall even if this run never restarts a call.
* The launcher adds execve to those seven calls. It remains allowed after
  exec. The rules check architecture and syscall number only. They allow
  write on any descriptor and provide no isolation from inherited sockets.

[Filters.antt](../../compiler/backend/refinement/linux/tests/lemmas/Filters.antt)
checks a separate seven-call model and the missing-write case. Its example
kills on other calls. Here we return EPERM. The Rattle build checks the
sample under the compiler's assumptions. Neither that check nor the model
proves the C launcher or this filter. Reassess every reachable error path,
allocator, thread, wait and foreign call before changing the program.
For example, a diagnostic on a failed write can itself need mmap.

## Candidate contract

`install_current(PreparedPolicy, SingleThread) -> Result<Installed, InstallError>`
would take an immutable policy and evidence that the caller is single-threaded.
Reject an unknown ABI, unaccounted threads or missing call and argument
coverage before changing state. Keep the rules alive until the kernel
returns. Record both the previous restrictions and the new state in the
I/O contract. Existing filters still apply.

1. If setting no_new_privs fails, return Privilege(errno) without submitting
   a filter. Once set, this bit remains set even if installation fails.
2. Use SECCOMP_SET_MODE_FILTER with flags zero. Only zero means Installed
   for the current thread. On failure return Filter(errno), preserving
   EACCES, EINVAL, EFAULT, ENOMEM, ENOSYS or any other value. EINVAL alone
   cannot distinguish malformed input from an unsupported configuration.
3. Treat successful installation as irreversible. Exclude thread synchronization
   from this interface. With TSYNC a positive result can identify a thread
   that failed to synchronize and would need a distinct error.

See [seccomp(2)](https://man7.org/linux/man-pages/man2/seccomp.2.html)
and the [kernel filter guide](https://docs.kernel.org/userspace-api/seccomp_filter.html).
