# Copyright 2026 TOS Network
"""Measure target selection before kernel checking without modifying a draft."""

import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

BUNDLE = Path(__file__).resolve().parent
TOOLS = BUNDLE.parent / "tools"


def main(job, roots_file, draft):
    # check.py selects its library from the --over argument at import time.
    sys.path.insert(0, str(TOOLS))
    import check

    if not check.OVER or check.ALONE:
        raise ValueError("expected the library mode of check.py")
    report = json.loads((BUNDLE / "inputs.json").read_text(encoding="utf-8"))
    expected = report["selection"][job]
    digest = hashlib.sha256(roots_file.read_bytes()).hexdigest()
    if digest != report["roots"]["three_rebuilt"]["sha256"]:
        raise ValueError("unexpected common root list")
    names = expected["names"]
    whole = names == ["--all"]
    files = sorted(draft.glob("*.jsonl"))
    if not files:
        raise ValueError("missing drafts")
    with ProcessPoolExecutor(
        2, initializer=check.init_worker, initargs=(check.LIB, check.BASE)
    ) as pool:
        run = check.Run(draft.parent.parent, TOOLS.parents[1], pool)
        run.load(files)
        roots = (
            list(range(len(run.name)))
            if whole
            else [i for i, name in enumerate(run.lean) if name in names]
        )
        if not whole and sorted(run.lean[i] for i in roots) != sorted(names):
            raise ValueError("missing or repeated client root")
        if not roots:
            raise ValueError("empty root set")
        run.narrow(roots)
        result = {
            "job": job,
            "common_sha256": digest,
            "names": names,
            "modules": len(run.order),
            "drafts": len(run.name),
            "selected": len(run.wanted),
            "untranslated": len(run.wanted.intersection(run.out)),
        }
        for kind, ids in (("roots", roots), ("selected", run.wanted)):
            rows = sorted(f"{run.home[i]}\t{run.name[i]}\t{run.lean[i]}\n" for i in ids)
            data = "".join(rows).encode("utf-8")
            result[kind + "_count"] = len(rows)
            result[kind + "_sha256"] = hashlib.sha256(data).hexdigest()
        if result != expected:
            raise ValueError(f"selection mismatch for {job}: {result!r}")
        print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    if (
        len(sys.argv) != 5
        or sys.argv[1] != "--over"
        or sys.argv[2] not in ("held", "client")
    ):
        raise SystemExit("selection.py --over held|client ROOTS_TXT DRAFT_DIRECTORY")
    main(sys.argv[2], Path(sys.argv[3]).resolve(), Path(sys.argv[4]).resolve())
