import Mathlib
import FormaCerrada.Presupuesto

/-!
# Propiedades 8 y 9: reposo con un comprador e inestabilidad de la esquina de R4

**Modelo (sección 5 de `diagnostico.md`, propiedad 8).** Con un comprador, la dinámica
de precios tiene dos precios, el del comprador π_1 y el virtual π_v, con suma constante
π_1 + π_v = φ* + CU_1. El peso de barrera es w(π) = (CU_1 − π)(π − φ*); sobre la recta
de suma constante, w(π_v) = w(π_1), de modo que los dos pesos son iguales (lema
`pesos_iguales`). Las aptitudes son F_v = π_1 − φ* y
F_1 = −κ(π_1) E + Σ_j y_j v_j, con κ(π) = φ*/(π + 1) + β y multiplicadores y_j ≥ 0
complementarios a (π_1 − b_j) v_j ≥ 0. Con pesos iguales, la aptitud media es
F̄ = (F_1 + F_v)/2 y el campo del comprador es π̇_1 = w (F_1 − F̄) = w (F_1 − F_v)/2
(lema `campo_con_media`). Este archivo trabaja con esa forma reducida, en una variable
(la posición sobre la recta).
-/

namespace FormaCerrada

open Finset

/-- Peso de barrera w(π) = (CU_1 − π)(π − φ*). -/
def pesoBarrera (φ CU1 π : ℝ) : ℝ := (CU1 - π) * (π - φ)

/-- κ(π) = φ*/(π + 1) + β. -/
noncomputable def kappa (φ β π : ℝ) : ℝ := φ / (π + 1) + β

/-- Sobre la recta π_1 + π_v = φ* + CU_1 los dos pesos de barrera son iguales. -/
lemma pesos_iguales (φ CU1 π1 : ℝ) :
    pesoBarrera φ CU1 (φ + CU1 - π1) = pesoBarrera φ CU1 π1 := by
  unfold pesoBarrera; ring

/-- Con dos jugadores de igual peso w > 0, w (F_1 − F̄) = w (F_1 − F_v)/2. -/
lemma campo_con_media (w F1 Fv : ℝ) (hw : 0 < w) :
    w * (F1 - (w * F1 + w * Fv) / (w + w)) = w * (F1 - Fv) / 2 := by
  field_simp
  ring

variable {κ : Type*} [Fintype κ]

/-- Aptitud del comprador: F_1 = −κ(π_1) E + Σ_j y_j v_j. -/
noncomputable def aptitudComprador (φ β E : ℝ) (y v : κ → ℝ) (π : ℝ) : ℝ :=
  -(kappa φ β π) * E + ∑ j, y j * v j

/-- Campo reducido del precio del comprador: π̇_1 = w(π_1)(F_1 − F_v)/2, F_v = π_1 − φ*. -/
noncomputable def campo (φ CU1 β E : ℝ) (y v : κ → ℝ) (π : ℝ) : ℝ :=
  pesoBarrera φ CU1 π * (aptitudComprador φ β E y v π - (π - φ)) / 2

/-- **Propiedad 8, reposo interior.** Con un comprador, φ* ≥ 0, β ≥ 0, E > 0,
φ* < b_marg < CU_1 y un vendedor marginal j₀ con v_{j₀} > 0 y b_{j₀} = b_marg, existe
y ≥ 0 (solo y_{j₀} > 0) complementario a (π_1 − b_j) v_j en π_1 = b_marg tal que
F_1 = F_v; por tanto π_1 = b_marg es un punto de reposo interior (w > 0 y campo nulo). -/
theorem reposo_interior [DecidableEq κ] (φ CU1 β E bm : ℝ) (b v : κ → ℝ)
    (hφ : 0 ≤ φ) (hβ : 0 ≤ β) (hE : 0 < E) (h1 : φ < bm) (h2 : bm < CU1)
    (j₀ : κ) (hv0 : 0 < v j₀) (hb0 : b j₀ = bm) :
    ∃ y : κ → ℝ, (∀ j, 0 ≤ y j)
      ∧ (∀ j, y j * ((bm - b j) * v j) = 0)
      ∧ aptitudComprador φ β E y v bm = bm - φ
      ∧ 0 < pesoBarrera φ CU1 bm
      ∧ campo φ CU1 β E y v bm = 0 := by
  set c := (bm - φ + kappa φ β bm * E) / v j₀ with hc
  have hk : 0 ≤ kappa φ β bm := by
    unfold kappa
    have : 0 < bm + 1 := by linarith
    positivity
  have hc0 : 0 ≤ c := by
    apply div_nonneg _ hv0.le
    have := mul_nonneg hk hE.le
    linarith
  refine ⟨(Pi.single j₀ c : κ → ℝ), ?_, ?_, ?_, ?_, ?_⟩
  · intro j
    by_cases h : j = j₀
    · subst h; simp [hc0]
    · simp [h]
  · intro j
    by_cases h : j = j₀
    · subst h; simp [hb0]
    · simp [h]
  · have hF : aptitudComprador φ β E (Pi.single j₀ c : κ → ℝ) v bm = bm - φ := by
      unfold aptitudComprador
      have hs : ∑ j, (Pi.single j₀ c : κ → ℝ) j * v j = c * v j₀ := by
        rw [Finset.sum_eq_single j₀]
        · simp
        · intro j _ hj; simp [hj]
        · simp
      rw [hs, hc, div_mul_cancel₀ _ hv0.ne']
      ring
    exact hF
  · unfold pesoBarrera
    exact mul_pos (by linarith) (by linarith)
  · unfold campo
    have hs : ∑ j, (Pi.single j₀ c : κ → ℝ) j * v j = c * v j₀ := by
      rw [Finset.sum_eq_single j₀]
      · simp
      · intro j _ hj; simp [hj]
      · simp
    unfold aptitudComprador
    rw [hs, hc, div_mul_cancel₀ _ hv0.ne']
    ring

/-- **Propiedad 8, reposo de frontera.** Si b_marg ≤ φ*, en π_1 = φ* todo vendedor
despachado (v_j > 0 ⇒ b_j ≤ b_marg) cumple (π_1 − b_j) v_j ≥ 0, y=0 es complementario y
el campo se anula porque el peso de barrera es cero en el piso. -/
theorem reposo_frontera (φ CU1 β E bm : ℝ) (b v : κ → ℝ) (hbm : bm ≤ φ)
    (hv : ∀ j, 0 ≤ v j) (hdesp : ∀ j, 0 < v j → b j ≤ bm) :
    (∀ j, 0 ≤ (φ - b j) * v j) ∧ campo φ CU1 β E 0 v φ = 0 := by
  refine ⟨fun j => ?_, ?_⟩
  · rcases (hv j).lt_or_eq with hpos | hzero
    · exact mul_nonneg (by linarith [hdesp j hpos]) (hv j)
    · rw [← hzero]; simp
  · unfold campo pesoBarrera; ring

/-- **Propiedad 9 (la esquina de R4 es inestable).** Con un comprador, φ* ≥ 0, β > 0,
E > 0, φ* < CU_1 e y = 0 (la restricción de costo está holgada en CU_1 cuando
b_marg < CU_1), el punto π_1 = CU_1 (π_v = φ*) anula el campo, y la derivada del campo
reducido a lo largo de la recta de suma constante es positiva en ese punto: el
autovalor de la linealización es positivo y toda perturbación interior (π_1 < CU_1)
se aleja de la esquina. -/
theorem esquina_inestable (φ CU1 β E : ℝ) (v : κ → ℝ)
    (hφ : 0 ≤ φ) (hβ : 0 < β) (hE : 0 < E) (hlt : φ < CU1) :
    campo φ CU1 β E 0 v CU1 = 0 ∧
      ∃ l : ℝ, 0 < l ∧ HasDerivAt (campo φ CU1 β E 0 v) l CU1 := by
  refine ⟨by unfold campo pesoBarrera; ring, ?_⟩
  -- h(π) = F_1 − F_v con y = 0
  set h : ℝ → ℝ := fun π => -(kappa φ β π) * E - (π - φ) with hh
  have hpos1 : CU1 + 1 ≠ 0 := by linarith
  have hdh : DifferentiableAt ℝ h CU1 := by
    simp only [hh, kappa]
    apply DifferentiableAt.sub
    · apply DifferentiableAt.mul_const
      apply DifferentiableAt.neg
      apply DifferentiableAt.add_const
      exact (differentiableAt_const _).div (differentiableAt_id.add_const 1) hpos1
    · exact differentiableAt_id.sub_const _
  have hw : HasDerivAt (pesoBarrera φ CU1) (-(CU1 - φ) + (CU1 - CU1)) CU1 := by
    have h1 : HasDerivAt (fun π : ℝ => CU1 - π) (-1) CU1 := by
      simpa using (hasDerivAt_id CU1).const_sub CU1
    have h2 : HasDerivAt (fun π : ℝ => π - φ) 1 CU1 := by
      simpa using (hasDerivAt_id CU1).sub_const φ
    have := h1.mul h2
    unfold pesoBarrera
    convert this using 1
    ring
  have hcampo : campo φ CU1 β E 0 v = fun π => pesoBarrera φ CU1 π * h π / 2 := by
    funext π
    simp [campo, aptitudComprador, hh]
  have hk : 0 < kappa φ β CU1 := by
    unfold kappa
    have : 0 < CU1 + 1 := by linarith
    positivity
  refine ⟨(-(CU1 - φ) + (CU1 - CU1)) * h CU1 / 2, ?_, ?_⟩
  · simp only [hh]
    have : 0 < kappa φ β CU1 * E := mul_pos hk hE
    nlinarith
  · rw [hcampo]
    have := (hw.mul hdh.hasDerivAt).div_const 2
    convert this using 1
    simp [pesoBarrera]

/-! ## Propiedad 7: reposo de la dinámica de precios con varios compradores

Campo π̇_i = w_i(π)(F_i − F̄) con w_i(π) = (CU_i − π_i)(π_i − φ*), F_i = −κ(π_i) q_i
(señales de los vendedores en cero, restricciones de ingreso holgadas) y
F̄ = Σ_i w_i F_i / Σ_i w_i. El comprador virtual tiene peso cero y no aporta a las
sumas; los compradores de peso cero tampoco, de modo que esta F̄ es la media sobre los de
peso positivo. Las energías q están fijas. -/

section VariosCompradores

variable {ι : Type*} [Fintype ι]

/-- Peso de barrera de cada comprador en los precios del estado. -/
noncomputable def pesoEstado (S φ : ℝ) (CU : ι → ℝ) (c : ι → Clase) (i : ι) : ℝ :=
  (CU i - preciosEstado S φ CU c i) * (preciosEstado S φ CU c i - φ)

/-- Aptitud de precios de cada comprador: F_i = −κ(π_i) q_i. -/
noncomputable def aptitudEstado (S φ β : ℝ) (CU q : ι → ℝ) (c : ι → Clase) (i : ι) : ℝ :=
  -(kappa φ β (preciosEstado S φ CU c i)) * q i

/-- Aptitud media ponderada F̄ = Σ w_i F_i / Σ w_i. -/
noncomputable def aptitudMedia (S φ β : ℝ) (CU q : ι → ℝ) (c : ι → Clase) : ℝ :=
  (∑ i, pesoEstado S φ CU c i * aptitudEstado S φ β CU q c i) / ∑ i, pesoEstado S φ CU c i

/-- **Propiedad 7 (reposo de la dinámica de precios, varios compradores).** Sea un estado
con ℒ ≠ ∅, precio interior ℓ estrictamente entre φ* y CU_i para todo i ∈ ℒ, y que cumple
(iii): todos los de ℒ reciben la misma energía q_ℒ. Entonces el vector de precios del
estado anula el campo: w_i (F_i − F̄) = 0 para todo comprador. Hipótesis: q fija. La
condición (iv-exacta) no hace falta para anular el campo (los de 𝒯 y ℱ tienen peso
cero); interviene en la estabilidad, que no se prueba aquí. -/
theorem reposo_varios (S φ β qL : ℝ) (CU q : ι → ℝ) (c : ι → Clase)
    (hL : ∃ i₀, c i₀ = Clase.interior)
    (hint : ∀ i, c i = Clase.interior →
      φ < precioInterior S φ CU c ∧ precioInterior S φ CU c < CU i)
    (hiii : ∀ i, c i = Clase.interior → q i = qL) (i : ι) :
    pesoEstado S φ CU c i * (aptitudEstado S φ β CU q c i - aptitudMedia S φ β CU q c) = 0 := by
  set cst := -(kappa φ β (precioInterior S φ CU c)) * qL with hcst
  have hwF : ∀ k, pesoEstado S φ CU c k * aptitudEstado S φ β CU q c k
      = pesoEstado S φ CU c k * cst := by
    intro k
    unfold pesoEstado aptitudEstado preciosEstado
    cases h : c k with
    | tarifa => simp
    | interior => simp [hiii k h, hcst]
    | piso => simp
  have hw0 : ∀ k, 0 ≤ pesoEstado S φ CU c k := by
    intro k
    unfold pesoEstado preciosEstado
    cases h : c k with
    | tarifa => simp
    | interior =>
      have := hint k h
      exact mul_nonneg (by linarith) (by linarith)
    | piso => simp
  obtain ⟨i₀, hi₀⟩ := hL
  have hpos : 0 < pesoEstado S φ CU c i₀ := by
    unfold pesoEstado preciosEstado
    rw [hi₀]
    have := hint i₀ hi₀
    exact mul_pos (by linarith) (by linarith)
  have hsum : 0 < ∑ k, pesoEstado S φ CU c k :=
    lt_of_lt_of_le hpos (Finset.single_le_sum (fun k _ => hw0 k) (Finset.mem_univ i₀))
  have hmedia : aptitudMedia S φ β CU q c = cst := by
    unfold aptitudMedia
    simp_rw [hwF]
    rw [← Finset.sum_mul, mul_div_assoc, mul_comm, div_mul_cancel₀ _ hsum.ne']
  rw [mul_sub, hwF, hmedia, sub_self]

end VariosCompradores

end FormaCerrada
