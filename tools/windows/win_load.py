# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Project checked TOS PE fields into the Foundation WinLoad model."""

from struct import unpack_from

IMPORTS = """mod LoadBridge
from WindowsMapping.LoadBridge use replacementAt, slot_word, code_byte
from WinLoad.Bytes use File as LoadFile, every
from WinLoad.Image use Image as LoadImage, Section as LoadSection, Slot as LoadSlot, mayRead, mayWrite, mayExecute, inTable, within
from WinLoad.Loading use Process as LoadedProcess, Documented, Assumed
from WinLoad.Parse use isInTable, isWritableCode
from native.Bool use leb-eq-false_iff
from Prim.Native.Nat use bit_or, bit_xor
from native.Bits use bit_and_self, bit_xor_self, bit_and-eq-zero, bit_or-add-bit_and, bit_and-two-pow-sub-one, bit_and-bit_not-two-pow-sub-one
from native.List use get_or, length
from std.List use List, [], ◌∷◌
from std.Bool use not
from std.Path use sym
"""


def numbers(name):
    return "[ " + ", ".join(map(str, name.encode("ascii"))) + " ]"


def projection(data, index, slots):
    # check_image has fixed the PE signature, optional header and section count.
    if unpack_from("<H", data, 70)[0] != 7:
        raise ValueError("the loader bridge requires seven sections")
    entry = unpack_from("<I", data, 104)[0]
    size = unpack_from("<I", data, 144)[0]
    reserve, commit = unpack_from("<QQ", data, 160)
    iat, width = unpack_from("<II", data, 296)
    sections = []
    for n in range(7):
        memory, rva, raw, offset, flags = unpack_from(
            "<IIII12xI", data, 328 + 40 * n + 8
        )
        sections.append(
            f"record {{ rva = {rva}; memory = {memory}; offset = {offset}; raw = {raw}; flags = {flags} }}"
        )
    address = iat + 432
    if slots.get(address) != ("kernel32.dll", "TerminateProcess"):
        raise ValueError("missing WinLoad termination slot")
    names = sorted(slots)
    listed = "inr (" * names.index(address) + "inl refl" + ")" * names.index(address)
    imports = []
    for pos in names:
        dll, function = slots[pos]
        imports.append(
            f"record {{ rva = {pos}; dll = {numbers(dll)}; function = {numbers(function)} }}"
        )
    code = f"loadedCode{index}"
    slot = f"loadedExit{index}"
    image = f"loadedImage{index}"
    layout = f"sample{index}"
    replacement = f"(replacementAt p {layout}.imports)"
    resolved = f"(resolve {layout} (load {layout} file.byte 0) {replacement})"
    return f"""
abbrev {code} : LoadSection
{code} = {sections[1]}

abbrev {slot} : LoadSlot
{slot} = {imports[names.index(address)]}

abbrev {image} : LoadImage
{image} = record {{
  entry = {entry}; size = {size}; stackReserve = {reserve}; stackCommit = {commit};
  tableAt = {iat}; tableSize = {width};
  sections = [ {", ".join(sections)} ];
  slots = [ {", ".join(imports)} ];
}}

loadProfile{index} :
  (every (λ s. not (isWritableCode s)) {image}.sections ≡ true)
    × (every (isInTable {image}) {image}.slots ≡ true)
    × ({image}.tableAt + 8 * 54 ≡ {slot}.rva)
    × ({image}.tableAt ≡ {layout}.imports + 16)
unfolding every isWritableCode mayWrite mayExecute isInTable inTable within
loadProfile{index} = (refl, refl, refl, refl)

loadEntry{index} : (room : ℕ) (file : LoadFile) (p : LoadedProcess)
  → Documented file {image} p → Assumed room {image} p
  → (p.rip ≡ p.base + {layout}.entry)
    × (p.base + {layout}.size ≤ 140737488355328)
    × ((i : ℕ) → {layout}.text ≤ i → i < {layout}.writable
        → (p.memory.byte (p.base + i) ≡ {resolved} i)
          × (p.memory.readable (p.base + i) ≡ true)
          × (p.memory.writable (p.base + i) ≡ false)
          × (p.memory.executable (p.base + i) ≡ true))
    × ((i : ℕ) → i < 8
        → p.memory.byte (p.base + ({address} + i)) ≡ {resolved} ({address} + i))
    × (readWord 8 448 {replacement} ≡ p.target {slot})
unfolding resolve mayRead mayWrite mayExecute
loadEntry{index} room file p d a =
  (d.starts_at_entry, a.image_below_top,
   (λ i lo hi.
     let mapped = code_byte room file {image} p {code} i d a (inr (inl refl))
         lo omega omega refl omega omega refl refl refl in
     (mapped.0 ∙ sym (resolved_text {layout} file.byte 0 {replacement} i lo hi),
      mapped.1, mapped.2, mapped.3)),
   (λ i inside.
     let pos : {layout}.imports + ({address} + i - {layout}.imports) ≡ {address} + i = omega in
     rw ((ltb-eq-false_iff ({address} + i) {layout}.imports).1 omega)
        (ap (λ r. p.memory.byte (p.base + r)) (sym pos))),
   slot_word room {image} p {slot} {layout}.imports 448 a ({listed}) refl)
"""


def application(
    data,
    index,
    baseline,
    call,
    main,
    slot,
    state,
    state_names,
    before,
    file_premises,
    file_binders,
):
    """Supply the exit proof's mapped bytes and slot from one loaded process."""
    mapped = "(λ i lo hi. kept i lo hi ∙ (loaded.2 i lo hi).0)"
    bound = "(λ i inside. iat i inside ∙ loaded.3 i inside)"
    if baseline:
        requirements = f"""s + 8 ≤ 9223372036854775808 → limit + 184 ≤ s → bp < 18446744073709551616
  → (b + sample{index}.size ≤ s - 184) ⊎ (s + 8 ≤ b)
  → frameFile{index} file"""
        names = "low room word separate bytes"
        args = f"loaded.1 low room word separate {bound} {mapped} bytes"
    else:
        from leaf_fetch import fetch_inputs

        addresses, _, _ = fetch_inputs(data, index, call, main)
        fields = "".join(f"\n  → file {a} ≡ {data[a]}" for a in addresses)
        inputs = " ".join(f"h{i}" for i in range(len(addresses)))
        requirements = f"""8 ≤ s.register Rsp
  → (b + sample{index}.size ≤ s.register Rsp - 8) ⊎ (s.register Rsp ≤ b){fields}"""
        names = f"room separate {inputs}"
        args = f"room loaded.1 separate {mapped} {inputs} {bound}"
    return f"""

abbrev afterStartup{index} : (source : LoadFile) (p : LoadedProcess) {state} (mem : ℕ → ℕ) → Type 1
afterStartup{index} source p {state_names} mem =
    let b = p.base in
    let file = source.byte in
    let replacement = replacementAt p sample{index}.imports in
    ((i : ℕ) → sample{index}.text ≤ i → i < sample{index}.writable
      → {before} (b + i) ≡ mem (b + i))
  → ((i : ℕ) → i < 8 → {before} (b + ({slot} + i)) ≡ mem (b + ({slot} + i)))
  → {requirements}{file_premises}
  → spillFile{index} file → branchFile{index} file
  → (readWord 8 448 replacement ≡ p.target loadedExit{index})
    × exitFacts{index} b {state_names} file replacement

loadedRequest{index} : (reserve : ℕ) (source : LoadFile) (p : LoadedProcess) {state}
  → Documented source loadedImage{index} p → Assumed reserve loadedImage{index} p
  → afterStartup{index} source p {state_names} p.memory.byte
loadedRequest{index} reserve source p {state_names} d a kept iat {names}{file_binders} spills branches =
  let loaded = loadEntry{index} reserve source p d a in
  (loaded.4, exitRequest{index} p.base {state_names} source.byte (replacementAt p sample{index}.imports)
    {args}{file_binders} spills branches)

startedRequest{index} : (reserve : ℕ) (source : LoadFile) (p : LoadedProcess) {state}
  → Documented source loadedImage{index} p → Assumed reserve loadedImage{index} p
  → 215 ≤ reserve → (calls : StartCalls sample{index} p)
  → tlsSnapshot{index} calls.afterTls (beforeArgs sample{index} p calls) p.base calls.gs calls.raw (startTop p - 64)
    × afterStartup{index} source p {state_names} (beforeArgs sample{index} p calls)
startedRequest{index} reserve source p {state_names} d a enough calls =
  let preserved = startKeeps reserve loadedImage{index} p sample{index} calls a enough refl in
  let after = afterTlsKeeps reserve loadedImage{index} p sample{index} calls a enough refl in
  let addr : p.base + sample{index}.imports + 16 ≡ p.base + loadedImage{index}.tableAt = omega in
  let rebase = λ (q : ℕ). ap (λ t. tls_mem little calls.afterTls t calls.gs calls.raw (startTop p - 64) q) addr in
  ((λ i valid.
      (after (p.base + loadedImage{index}.tableAt - 8 + i) (inl (omega, omega))
         ∙ rebase (p.base + loadedImage{index}.tableAt - 8 + i),
       after (tls_slot calls.gs calls.raw + i) (inr (omega, omega))
         ∙ rebase (tls_slot calls.gs calls.raw + i))),
   λ kept iat. loadedRequest{index} reserve source p {state_names} d a
    (λ i lo hi. kept i lo hi ∙ preserved i omega (inl omega))
    (λ i inside. iat i inside ∙ preserved ({slot} + i) omega (inr omega)))
"""
