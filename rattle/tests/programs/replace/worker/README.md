<!-- Copyright 2026 TOS Network -->

# Let one worker replace a file

From the Rattle workspace, build `//tests/programs/replace/worker:worker`.
Run the binary only in a disposable directory. It opens and closes `new` and
then renames it to `out`, replacing an existing file. It returns 0 on success
and 1 on a file error.

The parent states the allowed operations in `main`. The [transfer proof](proofs/Transfer.antt)
packs its empty I/O log into a `Start` value. The closure moves that value
into `execute`. Only that worker can unpack the right to start file operations.
It returns a `Done` value owning the updated log even if a call failed.
After the join, the parent unpacks it to discharge its own contract.
[Guarantee.antt](proofs/Guarantee.antt) checks the resulting program claim.

An ordinary mutex spans the potentially blocking file calls. The worker
explicitly releases it and publishes the status under a leveled mutex.
It releases that guard before returning. The parent takes the same leveled
lock to read the status. No blocking file call needs a termination proof
while a wake-up is owed.

This example transfers one log to one worker. The parent cannot use it
concurrently. The contract constrains the allowed file operations and their
order. It does not promise that an open succeeds or that the worker terminates.
The [variant tests](../../variants.sh) change the destination, add a removal,
forbid the worker's calls in the parent, and leave the wake-up debt unpaid.
