import Mathlib

/-!
# Propiedad 3: presupuesto

Notación del apartado A.1 de la respuesta a los revisores y de la sección 5 de
`diagnostico.md`. Los compradores que entran forman un tipo finito `ι`; los precios,
tarifas y pisos son números reales (COP/kWh). `φ` es el piso del juego φ*,
`CU i` la tarifa del comprador `i` y `S` la suma de los precios Π.

Un estado asigna a cada comprador una de tres clases: en su tarifa (𝒯), en el precio
interior común (ℒ) o en el piso del juego (ℱ).
-/

namespace FormaCerrada

open Finset

/-- Las tres clases de un estado: tarifa (𝒯), interior (ℒ) y piso (ℱ). -/
inductive Clase
  | tarifa
  | interior
  | piso
  deriving DecidableEq

variable {ι : Type*} [Fintype ι]

/-- Suma de los precios de la hora, ec. (A3): Π = Σ_i [φ* + σ (CU_i − φ*)]. -/
noncomputable def sumaPrecios (φ σ : ℝ) (CU : ι → ℝ) : ℝ :=
  ∑ i, (φ + σ * (CU i - φ))

/-- Número de compradores de una clase. -/
def nClase (c : ι → Clase) (k : Clase) : ℕ :=
  (univ.filter (fun i => c i = k)).card

/-- Precio interior del estado, ec. (A4):
ℓ = (Π − Σ_{𝒯} CU_i − |ℱ| φ*) / |ℒ|. -/
noncomputable def precioInterior (S φ : ℝ) (CU : ι → ℝ) (c : ι → Clase) : ℝ :=
  (S - ∑ i ∈ univ.filter (fun i => c i = Clase.tarifa), CU i
      - (nClase c Clase.piso : ℝ) * φ) / (nClase c Clase.interior : ℝ)

/-- Precio de cada comprador en el estado `c`: CU_i en 𝒯, ℓ en ℒ y φ* en ℱ. -/
noncomputable def preciosEstado (S φ : ℝ) (CU : ι → ℝ) (c : ι → Clase) (i : ι) : ℝ :=
  match c i with
  | Clase.tarifa => CU i
  | Clase.interior => precioInterior S φ CU c
  | Clase.piso => φ

lemma preciosEstado_descompone (S φ : ℝ) (CU : ι → ℝ) (c : ι → Clase) (i : ι) :
    preciosEstado S φ CU c i =
      (if c i = Clase.tarifa then CU i else 0)
      + (if c i = Clase.interior then precioInterior S φ CU c else 0)
      + (if c i = Clase.piso then φ else 0) := by
  unfold preciosEstado
  cases h : c i <;> simp

/-- **Propiedad 3 (presupuesto), igualdad de la suma.** En todo estado con ℒ ≠ ∅, los
precios del estado suman la suma de los precios: Σ_i π_i = Π. Hipótesis: solo que ℒ
tenga al menos un comprador (no hace falta que ℓ caiga en su banda). Sin
simplificación: vale para cualquier número finito de compradores. -/
theorem suma_preciosEstado (S φ : ℝ) (CU : ι → ℝ) (c : ι → Clase)
    (hL : 0 < nClase c Clase.interior) :
    ∑ i, preciosEstado S φ CU c i = S := by
  simp_rw [preciosEstado_descompone]
  rw [Finset.sum_add_distrib, Finset.sum_add_distrib]
  rw [← Finset.sum_filter, ← Finset.sum_filter, ← Finset.sum_filter]
  rw [Finset.sum_const, Finset.sum_const, nsmul_eq_mul, nsmul_eq_mul]
  have hLr : (nClase c Clase.interior : ℝ) ≠ 0 := by positivity
  unfold precioInterior
  simp only [nClase] at hLr ⊢
  field_simp
  ring

/-- **Propiedad 3 (presupuesto), banda de cada precio.** Si φ* ≤ CU_i para todo
comprador que entra (definición de ℐ*) y el precio interior cumple la condición (i),
φ* ≤ ℓ ≤ CU_i para todo i ∈ ℒ, entonces cada precio del estado queda en su banda,
φ* ≤ π_i ≤ CU_i. -/
theorem banda_preciosEstado (S φ : ℝ) (CU : ι → ℝ) (c : ι → Clase)
    (hCU : ∀ i, φ ≤ CU i)
    (hℓinf : φ ≤ precioInterior S φ CU c)
    (hℓsup : ∀ i, c i = Clase.interior → precioInterior S φ CU c ≤ CU i) (i : ι) :
    φ ≤ preciosEstado S φ CU c i ∧ preciosEstado S φ CU c i ≤ CU i := by
  unfold preciosEstado
  cases h : c i with
  | tarifa => exact ⟨hCU i, le_rfl⟩
  | interior => exact ⟨hℓinf, hℓsup i h⟩
  | piso => exact ⟨le_rfl, hCU i⟩

/-! ## La regla de saturación (A1 de A.1)

Los compradores ya ordenados se numeran r = 0, …, n − 1 (en el apéndice, r = 1, …, I);
`CU r` es la tarifa del comprador en la posición r. El comprador r* se caracteriza por
su definición: para todo r < r*, la suma de tarifas hasta r cabe,
Σ_{r' ≤ r} CU_{r'} ≤ Π − (n − 1 − r) φ*, y r* es el último o el primero en que ya no
cabe. -/

/-- Precios de la regla de saturación, ec. (A1). -/
noncomputable def preciosSaturacion (n rs : ℕ) (S φ : ℝ) (CU : ℕ → ℝ) (r : ℕ) : ℝ :=
  if r < rs then CU r
  else if r = rs then S - ∑ r' ∈ range rs, CU r' - ((n : ℝ) - 1 - rs) * φ
  else φ

/-- **Propiedad 3 (presupuesto) para la regla de saturación, igualdad de la suma.** La
regla conserva Π: Σ_r π_r = Π, para cualquier r* < n. -/
theorem suma_preciosSaturacion (n rs : ℕ) (S φ : ℝ) (CU : ℕ → ℝ) (hrs : rs < n) :
    ∑ r ∈ range n, preciosSaturacion n rs S φ CU r = S := by
  have h1 : ∑ r ∈ range n, preciosSaturacion n rs S φ CU r
      = ∑ r ∈ range rs, preciosSaturacion n rs S φ CU r
        + ∑ r ∈ Ico rs n, preciosSaturacion n rs S φ CU r := by
    rw [Finset.range_eq_Ico, Finset.range_eq_Ico,
      Finset.sum_Ico_consecutive _ (Nat.zero_le rs) hrs.le]
  have h2 : ∑ r ∈ Ico rs n, preciosSaturacion n rs S φ CU r
      = preciosSaturacion n rs S φ CU rs
        + ∑ r ∈ Ico (rs + 1) n, preciosSaturacion n rs S φ CU r :=
    Finset.sum_eq_sum_Ico_succ_bot hrs _
  have h3 : ∑ r ∈ range rs, preciosSaturacion n rs S φ CU r = ∑ r ∈ range rs, CU r := by
    apply Finset.sum_congr rfl
    intro r hr
    simp [preciosSaturacion, Finset.mem_range.mp hr]
  have h4 : ∑ r ∈ Ico (rs + 1) n, preciosSaturacion n rs S φ CU r
      = ∑ r ∈ Ico (rs + 1) n, φ := by
    apply Finset.sum_congr rfl
    intro r hr
    have hr' := (Finset.mem_Ico.mp hr).1
    have : ¬ r < rs := by omega
    have : r ≠ rs := by omega
    simp [preciosSaturacion, *]
  have h5 : preciosSaturacion n rs S φ CU rs
      = S - ∑ r' ∈ range rs, CU r' - ((n : ℝ) - 1 - rs) * φ := by
    simp [preciosSaturacion]
  rw [h1, h2, h3, h4, h5, Finset.sum_const, Nat.card_Ico, nsmul_eq_mul,
    Nat.cast_sub (by omega : rs + 1 ≤ n)]
  push_cast
  ring

/-- **Propiedad 3 (presupuesto) para la regla de saturación, banda de cada precio.**
Hipótesis: tarifas sobre el piso (φ* ≤ CU_r), Π en su rango (n φ* ≤ Π ≤ Σ_r CU_r, que se
cumple con σ ∈ [0, 1]) y r* definido como en (A1). Entonces φ* ≤ π_r ≤ CU_r para todo r. -/
theorem banda_preciosSaturacion (n rs : ℕ) (S φ : ℝ) (CU : ℕ → ℝ) (hrs : rs < n)
    (hCU : ∀ r, φ ≤ CU r)
    (hSinf : (n : ℝ) * φ ≤ S) (hSsup : S ≤ ∑ r ∈ range n, CU r)
    (hmin : ∀ r < rs, ∑ r' ∈ range (r + 1), CU r' ≤ S - ((n : ℝ) - 1 - r) * φ)
    (hfin : rs = n - 1 ∨ S - ((n : ℝ) - 1 - rs) * φ < ∑ r' ∈ range (rs + 1), CU r')
    (r : ℕ) :
    φ ≤ preciosSaturacion n rs S φ CU r ∧ preciosSaturacion n rs S φ CU r ≤ CU r := by
  unfold preciosSaturacion
  by_cases h1 : r < rs
  · simp [h1, hCU r]
  by_cases h2 : r = rs
  · subst h2
    simp only [h1, ite_false, ite_true]
    constructor
    · -- cota inferior: el comprador anterior a r* cabía (o r* = 0)
      rcases Nat.eq_zero_or_pos r with h0 | hpos
      · subst h0
        simp
        linarith
      · obtain ⟨k, rfl⟩ : ∃ k, r = k + 1 := ⟨r - 1, by omega⟩
        have := hmin k (by omega)
        push_cast at this ⊢
        linarith
    · -- cota superior: en r* ya no cabe, o es el último
      rcases hfin with hlast | hno
      · have hn : n = r + 1 := by omega
        subst hn
        rw [Finset.sum_range_succ] at hSsup
        push_cast
        linarith
      · rw [Finset.sum_range_succ] at hno
        linarith
  · simp [h1, h2, hCU r]

end FormaCerrada
