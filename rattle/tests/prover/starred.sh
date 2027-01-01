#!/bin/bash
# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0

# A raw pointer's address must survive the exchange at a starred return.
source "$(dirname "$0")/steps.sh"
library=app
step logic app "${logic[@]}"

cat > "$work/Invariants.antt" <<'END'
from RattleGenerated.Prelude use ThisTarget, ◌≡◌
mod invariants ⦃this_target : ThisTarget⦄ where
from Rattle.app.crate.given use same-given
from Rattle.app.specs use expected

abbrev pub same {𝓁} : same-given {𝓁, _}
same = record { returns*-requires = λ now. now.result.address ≡ expected now.args.p.address }
END

cat > "$work/Lib.antt" <<'END'
from RattleGenerated.Prelude use ThisTarget
mod proofs {𝓁} ⦃this_target : ThisTarget⦄ where
pub from native.List use lengths as default_tactic
use Rattle.app.crate.needs {𝓁} as needs
from Rattle.app.specs use expected
from RattleAssertions.Assertion {𝓁} use Resources
from RattleIntegers.Integer use negsuc, pos
from RattleLanguage.Value use Value
from RattleOwnership.Builtin {𝓁} use HasBuiltins
from RattleOwnership.References use pointer_from, scalar_model
from RattleOwnership.Setting {𝓁} use
    Setting, the_base, the_declarations, the_lifetimes, the_machine, the_notes
from RattleOwnership.Values use first_value, pointer_of
from RattleSep.Obtaining use learn
from RattleSpecs.Contract {𝓁} use the_logic
from RattleSpecs.Proofs.SepAssertion {𝓁} use itself, mono
from RattleSpecs.Proofs.SepQuantifiers use choosing, give
from RattleSpecs.Proofs.SepScript {𝓁} use begin, by, finish, ◌>>=◌, ◌>>◌
from RattleTypes.Observing use observed_mono, observed_possible
from RattleTyping.Entry {𝓁} use Entry
from std.List use [], ◌∷◌
from std.Option use none, some
from std.Path use ap, refl, sym, ◌∙◌, ◌≡◌

-- The parameter's model and MIR value agree on the address only.
address : (v : Value) → (pointer_from (scalar_model v)).address ≡ (pointer_of v).address
address (Value.int _ (pos _)) = refl
address (Value.int _ (negsuc _)) = refl
address (Value.maybe_nan _ none) = refl
address (Value.maybe_nan _ (some _)) = refl
address (Value.ptr _) = refl
address _ = refl

mod _ ⦃R : Resources⦄ ⦃S : Setting⦄ ⦃B : HasBuiltins⦄ where
  pub same-returns* : (e : Entry needs.same-subject) → needs.same-returns*-goal e
  same-returns* e passed h = record {
    same_locals = refl;
    steps = by do
      begin [ "alive", "known", "result", "prior" ]
      facts ← learn [ "known" ] (observed_possible _)
      let input = ap (λ m. (pointer_from m).address) (sym passed.0)
            ∙ address (first_value e.arguments.values)
      let post = facts.1.1 ∙ ap expected input
      finish [ "alive", "known", "result", "prior" ]
          (mono itself (choosing _ (needs.same-returns*-after e h (record {})).0
            (mono (observed_mono λ _ _. (refl, tt)) (mono itself (mono (give post) itself)))));
  }
END

check() {
  cat > "$work/Specs.antt" <<END
from Prim.Native.Nat use ℕ, suc
from RattleLanguage.Value use Pointer
abbrev pub view : Pointer → ℕ
view p = p.address
abbrev pub expected : ℕ → ℕ
expected n = $1 n
END
  step theorem app "${logic[@]}" --checked-logic "$work/app.logic" --spec "Lib.antt=$work/Specs.antt" \
    --antt "Invariants.antt=$work/Invariants.antt" --antt "Lib.antt=$work/Lib.antt" "$work/lib.rt"
}

for kind in const mut; do
  for address in 'result.address' 'specs.view result'; do
    cat > "$work/lib.rt" <<END
ghost { from RattleOwnership.Formula.Binders use ftruth as fact };
pub fn same(p: *$kind u8) -> *$kind u8
    ensures* { fact ($address ≡ specs.expected p.address) }
{ p }
END
    check ''
    if ! fails check suc || ! grep -qF 'goal returns*-requires,' "$work/errors"; then
      cat "$work/errors"
      exit 1
    fi
  done
done

# A valid return invariant cannot justify a different resource at the exchange.
sed -i 's/specs\.expected p\.address/0/' "$work/lib.rt"
if ! fails check '' || ! grep -qF 'Lib.antt:' "$work/errors" ||
    ! grep -qF '`0` (expected)' "$work/errors"; then
  cat "$work/errors"
  exit 1
fi
