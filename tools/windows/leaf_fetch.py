# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Bind the projected instruction states to eleven bytes of the mapped PE."""


def fetch_inputs(data, index, call, body):
    layout = f"sample{index}"
    addresses = [*range(call, call + 5), *range(body, body + 6)]
    fields = "\n".join(f"  → file {a} ≡ {data[a]}" for a in addresses)
    args = " ".join(f"h{i}" for i in range(11))

    premises = f"""  → 8 ≤ s.register Rsp → b + {layout}.size ≤ 140737488355328
  → (b + {layout}.size ≤ s.register Rsp - 8) ⊎ (s.register Rsp ≤ b)
  → ((i : ℕ) → {layout}.text ≤ i → i < {layout}.writable
     → s.bytes (b + i) ≡ resolve {layout} (load {layout} file 0) replacement i)
{fields}"""
    return addresses, premises, f"room fits separate mapped {args}"


def fetch_claim(data, index, call, body, offset, value):
    layout = f"sample{index}"
    addresses, premises, args = fetch_inputs(data, index, call, body)

    def word(start, read):
        parts = [
            f"{read} {addresses[i]} omega omega ∙ h{i}" for i in range(start, start + 4)
        ]
        return "(" + ",\n     ".join(parts) + ", omega)"

    return f"""
leafFetch{index} : (s : Core) (b : ℕ) (file replacement : ℕ → ℕ)
{premises}
  → Fetched s b {call} {offset} {body} {value}
leafFetch{index} s b file replacement {args} =
  (before {call} omega omega ∙ h0,
   {word(1, "before")},
   after {body} omega omega ∙ h5,
   {word(6, "after")},
   after {body + 5} omega omega ∙ h10,
   leafExecution{index} s b room fits)
  where
    before : (i : ℕ) → {layout}.text ≤ i → i < {layout}.writable
      → s.bytes (b + i) ≡ file i
    before i lo hi = mapped i lo hi ∙ resolved_text {layout} file 0 replacement i lo hi

    after : (i : ℕ) → {layout}.text ≤ i → i < {layout}.writable
      → (pushed s b {call} {offset}).bytes (b + i) ≡ file i
    after i lo hi =
      push_keeps s b {call} {offset} i omega room ∙ before i lo hi
"""
