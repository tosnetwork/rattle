# Reviewing a suggestion for one AnTT goal

Copyright 2026 TOS Network

With Python 3.10+, antt and Lean 4 on PATH, run these commands here.
The example was checked with Lean 4.35.0 on Linux.

```sh
python3 preview.py
python3 preview.py --check x
python3 preview.py --check 'f x'
```

The first command creates a temporary project containing one hole. It asks
[antt info](../../docs/tooling.md) about line 3, column 20. The diagnostic
covers columns 20 through 26. The program uses the token's UTF-8 byte span
to replace exactly `?result` in the preview. Counting characters instead
of bytes across the arrows on the previous line would put the edit elsewhere.

Read the two diffs before choosing a term. The second command should fail
because x has type A. The third supplies f x, which has the requested type B.
Each run starts fresh. No command writes back to an editor buffer.

For a selected edit, the script checks the whole AnTT project without a
cache or permission to leave holes. Lean then independently checks the same
term against a hand-written counterpart of the statement. Here AnTT Type 0
corresponds to Lean Type, and application has identical syntax. The only
choices are x and f x. This correspondence is specific to this example.
It relies on the two tool installations and the reader's review of the two
statements. It does not provide a translator for general AnTT proofs.

Only success from both commands prints the solved message for this temporary
project. To check the second gate, try the third command with lean absent
from PATH, or change only the term in the Lean example to x in a scratch
copy. AnTT should still succeed and the script should exit nonzero without
reporting a solution. A timeout (30 seconds per command) also leaves the
suggestion unverified.
