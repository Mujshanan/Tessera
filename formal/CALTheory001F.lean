import Mathlib

namespace CAL.THEORY001F

inductive Verdict where
  | pass
  | fail
  | abstain
  deriving DecidableEq, Repr

inductive DepStatus where
  | resolved
  | missing
  | stale
  deriving DecidableEq, Repr

structure Edge (Node State : Type) where
  src : Node
  dst : Node
  active : State → Prop

inductive Reachable {Node State : Type}
    (edges : List (Edge Node State)) (s : State) :
    Node → Node → Prop where
  | refl (n : Node) : Reachable edges s n
  | step {x y z : Node} (e : Edge Node State)
      (he : e ∈ edges) (ha : e.active s)
      (hs : e.src = x) (hd : e.dst = y)
      (tail : Reachable edges s y z) :
      Reachable edges s x z

def EffectiveDep {Node State : Type}
    (edges : List (Edge Node State)) (s : State)
    (cert dep : Node) : Prop :=
  dep ≠ cert ∧ Reachable edges s cert dep

def ValuesEqualOn {Node Val State : Type}
    (valueOf : State → Node → Val) (s₀ s₁ : State)
    (pred : Node → Prop) : Prop :=
  ∀ n, pred n → valueOf s₀ n = valueOf s₁ n

def ClosureEqual {Node State : Type}
    (edges : List (Edge Node State)) (s₀ s₁ : State)
    (cert : Node) : Prop :=
  ∀ d, EffectiveDep edges s₀ cert d ↔
       EffectiveDep edges s₁ cert d

theorem missing_dependency_blocks_resolved
    {Node State : Type}
    (edges : List (Edge Node State))
    (status : State → Node → DepStatus)
    (s : State) (cert bad : Node)
    (hReach : EffectiveDep edges s cert bad)
    (hBad : status s bad ≠ DepStatus.resolved) :
    ¬ (∀ d, EffectiveDep edges s cert d →
        status s d = DepStatus.resolved) := by
  intro hAll
  exact hBad (hAll bad hReach)

def EvalNoninterference {Node Val State Cert : Type}
    (edges : List (Edge Node State))
    (valueOf : State → Node → Val)
    (eval : State → Cert → Verdict)
    (certNode : Cert → Node) : Prop :=
  ∀ s₀ s₁ c,
    ClosureEqual edges s₀ s₁ (certNode c) →
    ValuesEqualOn valueOf s₀ s₁
      (EffectiveDep edges s₀ (certNode c)) →
    eval s₀ c = eval s₁ c

theorem verdict_preserved
    {Node Val State Cert : Type}
    (edges : List (Edge Node State))
    (valueOf : State → Node → Val)
    (eval : State → Cert → Verdict)
    (certNode : Cert → Node)
    (hNoninterference :
      EvalNoninterference edges valueOf eval certNode)
    (s₀ s₁ : State) (c : Cert)
    (hClosure : ClosureEqual edges s₀ s₁ (certNode c))
    (hValues : ValuesEqualOn valueOf s₀ s₁
      (EffectiveDep edges s₀ (certNode c))) :
    eval s₀ c = eval s₁ c :=
  hNoninterference s₀ s₁ c hClosure hValues

end CAL.THEORY001F
