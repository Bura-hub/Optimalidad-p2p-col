import Mathlib

/-!
# Propiedades 4, 5 y 6: precio uniforme, racionalidad individual y balance

Notación de A.1: compradores en un tipo finito `ι`, vendedores en un tipo finito `κ`,
todo sobre ℝ (kWh y COP/kWh). `q i` es la energía que recibe el comprador `i`, `v j` la
que vende el vendedor `j`, `E` la energía transada, `π i` el precio del estado
(π^c_i), `CU i` la tarifa y `φ` el piso del juego φ*.

El ingreso a precio uniforme es f(u) = Σ_i min(u, CU_i) q_i, ec. (A6).
-/

set_option linter.unusedSectionVars false

namespace FormaCerrada

open Finset

variable {ι κ : Type*} [Fintype ι] [Fintype κ]

/-- Ingreso de los vendedores a precio uniforme u: f(u) = Σ_i min(u, CU_i) q_i. -/
noncomputable def ingresoUniforme (CU q : ι → ℝ) (u : ℝ) : ℝ :=
  ∑ i, min u (CU i) * q i

lemma continuous_ingresoUniforme (CU q : ι → ℝ) : Continuous (ingresoUniforme CU q) := by
  unfold ingresoUniforme
  fun_prop

/-- **Propiedad 4, primera parte.** f es no decreciente si toda energía es no negativa. -/
theorem monotone_ingresoUniforme (CU q : ι → ℝ) (hq : ∀ i, 0 ≤ q i) :
    Monotone (ingresoUniforme CU q) := by
  intro u w huw
  unfold ingresoUniforme
  apply Finset.sum_le_sum
  intro i _
  exact mul_le_mul_of_nonneg_right (min_le_min_right _ huw) (hq i)

/-- f(φ*) = φ* E cuando todas las tarifas están sobre el piso y Σ q = E. -/
lemma ingresoUniforme_piso (CU q : ι → ℝ) (φ E : ℝ) (hCU : ∀ i, φ ≤ CU i)
    (hE : ∑ i, q i = E) : ingresoUniforme CU q φ = φ * E := by
  unfold ingresoUniforme
  simp_rw [min_eq_left (hCU _)]
  rw [← Finset.mul_sum, hE]

/-- f(M) = Σ_i CU_i q_i cuando M es cota superior de las tarifas (M = max_i CU_i). -/
lemma ingresoUniforme_techo (CU q : ι → ℝ) (M : ℝ) (hM : ∀ i, CU i ≤ M) :
    ingresoUniforme CU q M = ∑ i, CU i * q i := by
  unfold ingresoUniforme
  simp_rw [min_eq_right (hM _)]

/-- **Propiedad 4 (existencia del precio uniforme).** Hipótesis: q_i ≥ 0, Σ_i q_i = E,
φ* ≤ π_i ≤ CU_i para todo comprador (propiedad 3) y M una cota superior de las tarifas
con φ* ≤ M (por ejemplo M = max_i CU_i). Entonces existe π^u ∈ [φ*, M] con
f(π^u) = Σ_i π_i q_i, por el teorema del valor intermedio. Sin simplificación del
modelo: finitos compradores, sobre ℝ. -/
theorem existe_precioUniforme (CU q π : ι → ℝ) (φ E M : ℝ)
    (hq : ∀ i, 0 ≤ q i) (hE : ∑ i, q i = E)
    (hπ : ∀ i, φ ≤ π i ∧ π i ≤ CU i) (hM : ∀ i, CU i ≤ M) (hφM : φ ≤ M) :
    ∃ u ∈ Set.Icc φ M, ingresoUniforme CU q u = ∑ i, π i * q i := by
  have hCU : ∀ i, φ ≤ CU i := fun i => (hπ i).1.trans (hπ i).2
  have hinf : ingresoUniforme CU q φ ≤ ∑ i, π i * q i := by
    rw [ingresoUniforme_piso CU q φ E hCU hE, ← hE, Finset.mul_sum]
    exact Finset.sum_le_sum fun i _ => mul_le_mul_of_nonneg_right (hπ i).1 (hq i)
  have hsup : ∑ i, π i * q i ≤ ingresoUniforme CU q M := by
    rw [ingresoUniforme_techo CU q M hM]
    exact Finset.sum_le_sum fun i _ => mul_le_mul_of_nonneg_right (hπ i).2 (hq i)
  have := intermediate_value_Icc hφM (continuous_ingresoUniforme CU q).continuousOn
    ⟨hinf, hsup⟩
  obtain ⟨u, hu, hfu⟩ := this
  exact ⟨u, hu, hfu⟩

/-- Precio medio que recibe cada vendedor: π̄ = f(π^u)/E. -/
noncomputable def precioMedio (CU q : ι → ℝ) (u E : ℝ) : ℝ :=
  ingresoUniforme CU q u / E

/-- **Propiedad 5 (racionalidad individual), compradores.** Cada comprador paga
min(π^u, CU_i) ≤ CU_i. Sin hipótesis. -/
theorem paga_bajo_tarifa (CU : ι → ℝ) (u : ℝ) (i : ι) : min u (CU i) ≤ CU i :=
  min_le_right _ _

/-- **Propiedad 5 (racionalidad individual), vendedores.** Si π^u resuelve (A6), φ* ≤ π_i
para todo comprador, q_i ≥ 0, Σ q = E > 0 y el vendedor j entra (φ_j ≤ φ*), cada vendedor
despachado recibe π̄ = f(π^u)/E ≥ φ* ≥ φ_j. -/
theorem vendedor_sobre_piso (CU q π : ι → ℝ) (φ φj E u : ℝ)
    (hq : ∀ i, 0 ≤ q i) (hE : ∑ i, q i = E) (hEpos : 0 < E)
    (hπ : ∀ i, φ ≤ π i) (hu : ingresoUniforme CU q u = ∑ i, π i * q i)
    (hφj : φj ≤ φ) :
    φj ≤ precioMedio CU q u E ∧ φ ≤ precioMedio CU q u E := by
  have h : φ * E ≤ ingresoUniforme CU q u := by
    rw [hu, ← hE, Finset.mul_sum]
    exact Finset.sum_le_sum fun i _ => mul_le_mul_of_nonneg_right (hπ i) (hq i)
  have : φ ≤ precioMedio CU q u E := by
    unfold precioMedio
    rw [le_div_iff₀ hEpos]
    linarith
  exact ⟨hφj.trans this, this⟩

/-- Con un solo comprador (q = E), el precio medio que recibe cada vendedor es
min(π^u, CU_1), y si π^u resuelve (A6) con π_1 ≤ CU_1, es π_1. -/
theorem precioMedio_un_comprador (CU1 π1 E u : ℝ) (hEpos : 0 < E)
    (hu : min u CU1 * E = π1 * E) :
    min u CU1 = π1 := by
  exact mul_right_cancel₀ hEpos.ne' hu

/-- Precio R3 con un comprador: π_1 = min(CU_1, max(φ*, b_marg)). -/
noncomputable def precioR3 (CU1 φ bm : ℝ) : ℝ := min CU1 (max φ bm)

/-- **Propiedad 3 con un comprador.** φ* ≤ π_1 ≤ CU_1 si φ* ≤ CU_1. -/
theorem banda_precioR3 (CU1 φ bm : ℝ) (h : φ ≤ CU1) :
    φ ≤ precioR3 CU1 φ bm ∧ precioR3 CU1 φ bm ≤ CU1 :=
  ⟨le_min h (le_max_left _ _), min_le_left _ _⟩

/-- **Propiedad 5 con un comprador (costo lineal cubierto).** Si b_marg ≤ CU_1, todo
vendedor con despacho v_j ≥ 0 por b creciente (v_j > 0 ⇒ b_j ≤ b_marg) cubre su costo
lineal al precio de R3: π_1 v_j ≥ b_j v_j. Por `precioMedio_un_comprador`, π_1 es lo que
recibe cada vendedor por kWh. -/
theorem cubre_costo_R3 (b v : κ → ℝ) (CU1 φ bm : ℝ) (hbm : bm ≤ CU1)
    (hv : ∀ j, 0 ≤ v j) (hdesp : ∀ j, 0 < v j → b j ≤ bm) (j : κ) :
    b j * v j ≤ precioR3 CU1 φ bm * v j := by
  rcases (hv j).lt_or_eq with hpos | hzero
  · apply mul_le_mul_of_nonneg_right _ (hv j)
    unfold precioR3
    exact le_min ((hdesp j hpos).trans hbm) ((hdesp j hpos).trans (le_max_right _ _))
  · rw [← hzero]; simp

/-- **Propiedad 6 (balance presupuestario).** Si Σ_j v_j = E ≠ 0, lo que pagan los
compradores es lo que cobran los vendedores:
Σ_i min(π^u, CU_i) q_i = π̄ E = Σ_j π̄ v_j. -/
theorem balance_presupuestario (CU q : ι → ℝ) (v : κ → ℝ) (u E : ℝ) (hE0 : E ≠ 0)
    (hv : ∑ j, v j = E) :
    ingresoUniforme CU q u = precioMedio CU q u E * E ∧
      precioMedio CU q u E * E = ∑ j, precioMedio CU q u E * v j := by
  refine ⟨?_, ?_⟩
  · unfold precioMedio; field_simp
  · rw [← Finset.mul_sum, hv]

/-- **Propiedad 6, consecuencia.** Para q y v dados, el beneficio de la comunidad no
depende del precio: con valoraciones `val i` de la energía de cada comprador y costos
`c j` de cada vendedor (cualesquiera), la suma de los beneficios de compradores
(val_i q_i − pago_i) y vendedores (π̄ v_j − c_j v_j) es Σ val_i q_i − Σ c_j v_j, para
todo π^u. Hipótesis: Σ_j v_j = E ≠ 0. -/
theorem comunidad_no_depende_del_precio (CU q val : ι → ℝ) (v c : κ → ℝ) (u E : ℝ)
    (hE0 : E ≠ 0) (hv : ∑ j, v j = E) :
    (∑ i, (val i * q i - min u (CU i) * q i))
      + ∑ j, (precioMedio CU q u E * v j - c j * v j)
      = ∑ i, val i * q i - ∑ j, c j * v j := by
  have hb := balance_presupuestario CU q v u E hE0 hv
  rw [Finset.sum_sub_distrib, Finset.sum_sub_distrib, ← hb.2, ← hb.1]
  unfold ingresoUniforme
  ring

end FormaCerrada
