<!-- Copyright 2026 Anthropic PBC -->
<!-- Copyright 2026 TOS Network -->
<!-- Modified by TOS Network in 2026. -->

# AnTT for tree-sitter

A grammar for `.antt` files: tokens, brackets and declarations, with queries for colors and for the names that a file declares.
It also reads one term alone, as in a clause of Rattle, a language built on AnTT.
It does not read the kernel's own format (`.core.antt`).
Text inside imported syntax, such as `⟦ ⟧`, is read as AnTT.
Its reserved words come from `tools/words/words.json`.
The grammar recognizes `pub instances s = …` as an instance set. It reads unmarked `instances s = …` as a clause because `instances` can also be a function name.
It differs from AnTT in a few corners: an indented file reads as one declaration, blocks nest 64 deep at most, and the `{!` of `open r use f.{!}` is colored as a hole.

The generated parser is not kept in the tree.
Make it in this folder, with Node, a C compiler and the `tree-sitter` command, version 0.25 or later.
Nix's package `tree-sitter` has the command.

```sh
tree-sitter generate && tree-sitter test
```

The editor has to load parsers of ABI 15, as Neovim 0.12 and Helix 25.07 do.
The queries use Neovim's names for colors.
With `DIR` for a folder on Neovim's `runtimepath`:

```sh
mkdir -p DIR/parser DIR/queries/antt
tree-sitter build -o DIR/parser/antt.so
cp queries/highlights.scm DIR/queries/antt/
```

Then set the file type, `vim.filetype.add({ extension = { antt = 'antt' } })`, and call `vim.treesitter.start()` for it.
