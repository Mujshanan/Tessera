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

/-- Guard inputs are explicit dependencies even when the guarded edge is inactive. -/
structure Edge (Node State : Type) where
  src : Node
  dst : Node
  active : State → Prop
  guardDeps : List Node

inductive Reachable {Node State : Type}
    (edges : List (Edge Node State)) (s : State) :
    Node → Node → Prop where
  | refl (n : Node) : Reachable edges s n
  | step {x y z : Node} (e : Edge Node State)
      (he : e ∈ edges) (ha : e.active s)
      (hs : e.src = x) (hd : e.dst = y)
      (tail : Reachable edges s y z) :
      Reachable edges s x z
  | guard {x y z : Node} (e : Edge Node State)
      (he : e ∈ edges) (hg : y ∈ e.guardDeps)
      (hs : e.src = x)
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

def ActiveEdgesAgree {Node State : Type}
    (edges : List (Edge Node State)) (s₀ s₁ : State) : Prop :=
  ∀ e, e ∈ edges → (e.active s₀ ↔ e.active s₁)

/-- If all edge activation decisions agree, state-indexed reachability agrees. -/
theorem reachable_iff_of_active_edges_agree
    {Node State : Type}
    (edges : List (Edge Node State))
    (s₀ s₁ : State)
    (hActive : ActiveEdgesAgree edges s₀ s₁)
    (x y : Node) :
    Reachable edges s₀ x y ↔ Reachable edges s₁ x y := by
  constructor
  · intro h
    induction h with
    | refl _ n =>
        exact Reachable.refl s₁ n
    | @step s x y z e he ha hs hd tail ih =>
        exact Reachable.step e he ((hActive e he).mp ha) hs hd ih
    | @guard s x y z e he hg hs tail ih =>
        exact Reachable.guard e he hg hs ih
  · intro h
    induction h with
    | refl _ n =>
        exact Reachable.refl s₀ n
    | @step s x y z e he ha hs hd tail ih =>
        exact Reachable.step e he ((hActive e he).mpr ha) hs hd ih
    | @guard s x y z e he hg hs tail ih =>
        exact Reachable.guard e he hg hs ih

theorem closure_equal_of_active_edges_agree
    {Node State : Type}
    (edges : List (Edge Node State))
    (s₀ s₁ : State)
    (hActive : ActiveEdgesAgree edges s₀ s₁)
    (cert : Node) :
    ClosureEqual edges s₀ s₁ cert := by
  intro d
  simp only [EffectiveDep]
  constructor
  · rintro ⟨hne, hreach⟩
    exact ⟨hne, (reachable_iff_of_active_edges_agree
      edges s₀ s₁ hActive cert d).mp hreach⟩
  · rintro ⟨hne, hreach⟩
    exact ⟨hne, (reachable_iff_of_active_edges_agree
      edges s₀ s₁ hActive cert d).mpr hreach⟩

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

/-- Include the certificate's own version/metadata in the observed state. -/
def ObservedNode {Node State : Type}
    (edges : List (Edge Node State)) (s : State)
    (cert n : Node) : Prop :=
  n = cert ∨ EffectiveDep edges s cert n

def EvalNoninterference {Node Val State Cert : Type}
    (edges : List (Edge Node State))
    (valueOf : State → Node → Val)
    (eval : State → Cert → Verdict)
    (certNode : Cert → Node) : Prop :=
  ∀ s₀ s₁ c,
    ClosureEqual edges s₀ s₁ (certNode c) →
    ValuesEqualOn valueOf s₀ s₁
      (ObservedNode edges s₀ (certNode c)) →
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
      (ObservedNode edges s₀ (certNode c))) :
    eval s₀ c = eval s₁ c :=
  hNoninterference s₀ s₁ c hClosure hValues

end CAL.THEORY001F
