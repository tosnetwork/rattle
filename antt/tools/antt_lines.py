# Copyright 2026 Anthropic PBC
# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
# Modified by TOS Network in 2026.

"""For the programs that write antt text by rules on lines (tools/carry-nat, tools/carry-text).

`antt fmt` chooses where lines break, by their width. So such a program reads its source with those breaks taken out
(`unbroken`), and its check holds a file to the words that it would write, however they are laid out (`same_words`).
The layout is another test's to hold: crates/antt/tests/fmt_clean.rs. `unbroken/unbroken.py --cases` runs this file's own cases.
"""

import re
import sys

try:
    from .antt_words import (
        ALONE,
        BYTE,
        CLOSERS,
        LINE_COMMENT,
        MARKS_OF_A_USE_LINE,
        OPENERS,
        SECTION,
        TEXT,
        one_of,
    )
except ImportError:  # run by its path
    from antt_words import (
        ALONE,
        BYTE,
        CLOSERS,
        LINE_COMMENT,
        MARKS_OF_A_USE_LINE,
        OPENERS,
        SECTION,
        TEXT,
        one_of,
    )

# what brackets do not count in: a byte, a quoted text, an escaped name, a block comment, a `--` comment
QUOTED = f"{BYTE.pattern}|{TEXT.pattern}|«[^»]*»"
OPAQUE = re.compile(rf"{QUOTED}|\{{-.*?-\}}|{LINE_COMMENT.pattern}")

# In a text that is `unbroken`: a line `from a.b use c, d` or `use a.b as c` that has no mark, argument or comment
IMPORT = re.compile(
    r"(?m)^(?:from (\S+) use((?: (?!--)\S+)*)|use ([^\s{(]+)( as \S+)?) *$"
)

LICENSE = re.compile(
    r"\A(-- Copyright .*\n-- SPDX-.*\n|(--.*\n)*?-- Modified by Anthropic.*\n)\n"
)


def unbroken(text: str) -> str:
    """The text with each line that goes on with a declaration, field or statement joined to the line above, unless a
    comment stands between them, or the line above holds a `do` with its statements, which the break ends. It means what
    the text meant. It does not know block comments that span lines."""
    out, joins = [], False
    # the open blocks, each as its column and the number of brackets around it; the open brackets; a block begins
    blocks, depth, begins = [(0, 0)], 0, False
    for line in text.split("\n"):
        ends_in_a_comment = any(it.startswith("--") for it in OPAQUE.findall(line))
        code = OPAQUE.sub(lambda it: "" if it[0][0] in "{-" else '""', line)
        if not code.strip():
            out.append(line)
            joins = False
            continue
        column = len(line) - len(line.lstrip())
        if begins and column > blocks[-1][0]:
            blocks.append((column, depth))
        while len(blocks) > 1 and (column < blocks[-1][0] or depth < blocks[-1][1]):
            blocks.pop()
        if joins and (column, depth) != blocks[-1]:
            out[-1] += " " + line.lstrip()
        else:
            out.append(line)
        words = re.sub(f"[{ALONE}.]", r" \g<0> ", code).split()
        depth += sum((w in OPENERS) - (w in CLOSERS) for w in words)
        begins, joins = (
            words[-1] in ("where", "mutual", "do"),
            not (ends_in_a_comment or "do" in words[:-1]),
        )
    return "\n".join(out)


# TODO: delete this and its calls when antt no longer reads `module` and braces round a list
def turned(text: str) -> str:
    """The text with `mod _` for `module _`, and with its `use` and `open` lines written without brackets, as in
    `from a.b t use c` for `use (a.b t).{c}`. A `use` line whose group holds another stays as it is, and so does an
    `open` line whose groups nest more than eight deep."""
    use = rf"(?m)^(( *)(?:{one_of(MARKS_OF_A_USE_LINE)} )*)use "
    applied = r"\(\s*((?:.|\n(?=\2 ))*?)\s*\)"
    listed = lambda inside: rf"\{{\s*({inside}*?),?\s*\}}"
    fields = "[^{}]"
    for _ in range(8):
        fields = rf"(?:[^{{}}]|\{{{fields}*\}})"
    for old, new in (
        (rf"(?m)^( *)(?={SECTION})module", r"\1mod"),
        (use + r"([^{}\n]*\{(?:[^{}]*,)?\s*)\*(?=[\s,}])", r"\1use \3«*»"),
        (use + r"([^\s{(]+)\.\*(?!\S)", r"\1from \3 use *"),
        (use + r"([^\s{(]+)\." + listed("[^{}]"), r"\1from \3 use \4"),
        (use + applied + r"\." + listed("[^{}]"), r"\1from \3 use \4"),
        (use + applied + r"(?=(?: as \S+)? *(?:--.*)?$)", r"\1use \3"),
        (r"(?<=\suse )" + listed(fields), r"\1"),
    ):
        text = re.sub(old, new, text)
    return text


# A block comment may nest and span lines. Only its delimiters matter inside.
LIST_BARRIER = re.compile(rf"{QUOTED}|\{{-|{LINE_COMMENT.pattern}")
BLOCK_MARKER = re.compile(r"\{-|-\}")


def chained(text: str) -> str:
    """The text with `[ a, b ]` written `(a ∷ b ∷ [])`. It knows lists whose elements hold no operator, comma or list.
    What is opaque (a quoted text, a comment) is left as it stands: a list written there is not list syntax."""
    # Mask one character per source character so offsets still address the original.
    # A quoted value can be an element. A comment stops the simple list pattern.
    parts, at = [], 0
    while opaque := LIST_BARRIER.search(text, at):
        parts.append(text[at : opaque.start()])
        at = opaque.end()
        if opaque[0] == "{-":
            depth = 1
            for marker in BLOCK_MARKER.finditer(text, at):
                depth += 1 if marker[0] == "{-" else -1
                if depth == 0:
                    at = marker.end()
                    break
            else:
                at = len(text)
        mask = "=" if opaque[0].startswith(("{-", "--")) else "x"
        parts.append(mask * (at - opaque.start()))
    parts.append(text[at:])
    masked = "".join(parts)

    out, at = [], 0
    for match in re.finditer(r"\[\s([^\[\]↦=|]+)\s\]", masked):
        out.append(text[at : match.start()] + "(")
        start = match.start(1)
        for comma in re.finditer(r",\s+", match[1]):
            out.append(text[start : match.start(1) + comma.start()] + " ∷ ")
            start = match.start(1) + comma.end()
        out.append(text[start : match.end(1)] + " ∷ [])")
        at = match.end()
    out.append(text[at:])
    return "".join(out)


def same_words(a: str, b: str) -> bool:
    """Whether two texts differ only in white space, in the separators that `antt fmt` writes or leaves out by the layout,
    in lists that are `chained`, in lines that are `turned`, in how their plain imports are ordered and merged, and in the
    license lines at the top."""
    a, b = (unbroken(turned(LICENSE.sub("", it))) for it in (a, b))

    def brought(text: str) -> set:
        return {
            (path or module, " ".join(name.split()), alias)
            for path, names, module, alias in IMPORT.findall(text)
            for name in names.split(",")
            if name.strip() or module
        }

    def words(text: str) -> list:
        spaced = re.sub(r"[(){}⦃⦄,;]", r" \g<0> ", chained(text)).replace(";", " ")
        return re.sub(
            r",\s*([)}])", r"\1", re.sub(r"(\s\[)\s+\|\s", r"\1 ", spaced)
        ).split()

    return brought(a) == brought(b) and words(IMPORT.sub("", a)) == words(
        IMPORT.sub("", b)
    )


def write(path: str, text: str) -> None:
    """Writes `text` below the file's license lines unless the file has its words already, and says what is left to do."""
    with open(path, encoding="utf-8") as source:
        old = source.read()
    if not same_words(old, text):
        head = LICENSE.match(old)
        text = (head[0] if head else "") + LICENSE.sub("", text)
        with open(path, "w", encoding="utf-8") as output:
            output.write(text)
        print("written; now lay it out: antt fmt " + path)


CASES = [
    ("f :\n    A\n    → B\nf = g", "f : A → B\nf = g"),
    (
        "f = (\n  elim x [\n    | a ↦ b\n  ],\n  c,\n)\ng : A\ng = h",
        "f = ( elim x [ | a ↦ b ], c, )\ng : A\ng = h",
    ),
    (
        "f = record {\n  x = [\n    | i = 0 ↦ a\n  ];\n}\ng = h",
        "f = record { x = [ | i = 0 ↦ a ]; }\ng = h",
    ),
    (
        "f = g ⦃o = do\n    a\n    b⦄\n    c\ng = h",
        "f = g ⦃o = do\n    a\n    b⦄ c\ng = h",
    ),
    ("f = do\n  x ← a\n      b\n  c\ng = h", "f = do\n  x ← a b\n  c\ng = h"),
    ("f =\n    do a; b\n  where\n    a = c", "f = do a; b\n  where\n    a = c"),
    (
        "f = g\n  where\n    g :\n        A\n    g = a",
        "f = g where\n    g : A\n    g = a",
    ),
    ("f = ( -- note\n  a,\n  b,\n)\ng = h", "f = ( -- note\n  a, b, )\ng = h"),
    ('f = "(  --" «(» {- ( -}\n    a\ng = h', 'f = "(  --" «(» {- ( -} a\ng = h'),
    ("f = b'('\n    a\ng = h", "f = b'(' a\ng = h"),
    ("f =\n    {- alone -}\n    a--b\n    c", "f =\n    {- alone -}\n    a--b c"),
    ("from M use\n    a,\n    b\nf = g", "from M use a, b\nf = g"),
    ("mod M\n    (a : A) where\nf :\n    A", "mod M (a : A) where\nf : A"),
    (
        "mod _ (a : A) where\n  open a use\n      x,\n      y\n  f = g",
        "mod _ (a : A) where\n  open a use x, y\n  f = g",
    ),
]
TURNED = [
    (
        "module _ (a : A) where\n  module _{ℓ} where",
        "mod _ (a : A) where\n  mod _{ℓ} where",
    ),
    ("use M\nuse a.M as N\nuse M.{}", "use M\nuse a.M as N\nfrom M use "),
    ("pub use a.M.{\n  b,\n  c as d,\n}  -- e", "pub from a.M use b,\n  c as d  -- e"),
    ("unfoldable pub use a.M.*", "unfoldable pub from a.M use *"),
    (
        "use (M {x = y}\n    (f z)).{a}\nuse (M t) as N",
        "from M {x = y}\n    (f z) use a\nuse M t as N",
    ),
    ("  use (M t)\n  use (N ..).{a}", "  use M t\n  from N .. use a"),
    (
        "  pub open r use {a, f.{b, g.{d}}}\n  open s use c",
        "  pub open r use a, f.{b, g.{d}}\n  open s use c",
    ),
    ("from x = from (y)\n-- use M.{a}", "from x = from (y)\n-- use M.{a}"),
]
# a text, one that has the same words, and one that has not
SAME = [
    ("use M.{a}\nuse M.{b as c}", "from M use\n    b as c, a", "from M use a, b"),
    ("use M as N", "use M as N", "from M use N"),
    ("pub use M.{a}", "pub from M use a", "from M use a"),
    (
        "module _ where\n  open r use {a, b}",
        "mod _ where\n  open r use\n      a, b",
        "mod _ where\n  open r use a",
    ),
    ("f = [ a, b ]", "f = (a ∷ b ∷ [])", 'f = "[ a, b ]"'),
    ('f = "[ a, b ]"', 'f = "[ a, b ]"', 'f = "(a ∷ b ∷ [])"'),
    ("-- [ a, b ]\nf = g", "-- [ a, b ]\nf = g", "-- (a ∷ b ∷ [])\nf = g"),
]


def cases():
    prefix = (
        'f = "escaped \\" [ a, b ]" -- [ c, d ]\n{- [ e, f ]\n{- x -} [ g, h ] -}\n'
    )
    wrong = []
    if chained(prefix + "g = [ i, j ]") != prefix + "g = (i ∷ j ∷ [])":
        wrong.append("list syntax must leave strings and comments unchanged")
    quoted = '"a, b", "[ c, d ]", «[ e, f ]»'
    expanded = '("a, b" ∷ "[ c, d ]" ∷ «[ e, f ]» ∷ [])'
    if chained(f"[ {quoted} ]") != expanded or chained(expanded) != expanded:
        wrong.append("quoted list elements must remain intact")
    wrong += [
        f"{text!r} gave {unbroken(text)!r}"
        for text, joined in CASES
        if unbroken(text) != joined
    ]
    wrong += [
        f"{text!r} was turned to {turned(text)!r}"
        for text, new in TURNED
        if turned(text) != new or turned(new) != new
    ]
    wrong += [
        f"{text!r} is to have the words of {same!r}, and not those of {other!r}"
        for text, same, other in SAME
        if not same_words(text, same) or same_words(text, other)
    ]
    sys.exit("\n".join(wrong) or print("tools/unbroken: its own cases pass"))
