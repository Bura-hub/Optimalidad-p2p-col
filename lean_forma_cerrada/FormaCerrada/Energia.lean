import Mathlib

/-!
# Propiedad 1 (factibilidad y conservación) y parte de la 2

La función `sirve` de `core/reposo_mercado.py` (condición (ii) de A.1) entrega la energía
E primero a los compradores de precio más alto y, dentro de un grupo de igual precio, por
llenado de nivel, q_i = min(d_i, L).

**Cómo se modela.** En vez de un bucle sobre grupos, se usa una familia continua de
repartos indexada por un nivel global t ≥ 0:

  q_i(t) = min(d_i, max(0, t − K·r_i)),

donde r_i es el rango del precio de i (cuántos precios distintos son mayores que el suyo)
y K = Σ_i d_i + 1. Para t entre K·r y K·(r+1), los grupos de rango menor que r reciben
toda su importación, los de rango mayor nada y el grupo de rango r recibe
min(d_i, t − K·r): es exactamente la prioridad por precio con llenado por niveles. El nivel
t con Σ_i q_i(t) = E existe por el valor intermedio. Los teoremas de este archivo
prueban que esta familia tiene las dos propiedades que definen `sirve` (prioridad estricta
entre grupos y nivel común dentro de un grupo) y la propiedad 1.

Simplificación: la igualdad de precios es exacta; el código usa la tolerancia
`TOL_PRECIO` para agrupar.
-/

namespace FormaCerrada

open Finset

variable {ι : Type*} [Fintype ι]

/-- Rango del precio del comprador `i`: número de precios distintos mayores que z_i. -/
noncomputable def rango (z : ι → ℝ) (i : ι) : ℕ := by
  classical
  exact ((univ.image z).filter (fun p => z i < p)).card

/-- Constante de separación entre grupos: K = Σ_i d_i + 1. -/
noncomputable def sep (d : ι → ℝ) : ℝ := ∑ i, d i + 1

/-- Reparto de nivel t: q_i(t) = min(d_i, max(0, t − K·r_i)). -/
noncomputable def reparto (d z : ι → ℝ) (t : ℝ) (i : ι) : ℝ :=
  min (d i) (max 0 (t - sep d * rango z i))

lemma sep_pos (d : ι → ℝ) (hd : ∀ i, 0 ≤ d i) : 0 < sep d := by
  unfold sep
  have := Finset.sum_nonneg (s := univ) fun i (_ : i ∈ univ) => hd i
  linarith

lemma le_sep (d : ι → ℝ) (hd : ∀ i, 0 ≤ d i) (i : ι) : d i ≤ sep d := by
  unfold sep
  have := Finset.single_le_sum (f := d) (s := univ) (fun j _ => hd j) (mem_univ i)
  linarith

/-- **Propiedad 1, factibilidad.** 0 ≤ q_i ≤ d_i para todo nivel t, si d_i ≥ 0. -/
theorem reparto_factible (d z : ι → ℝ) (hd : ∀ i, 0 ≤ d i) (t : ℝ) (i : ι) :
    0 ≤ reparto d z t i ∧ reparto d z t i ≤ d i :=
  ⟨le_min (hd i) (le_max_left _ _), min_le_left _ _⟩

lemma continuous_suma_reparto (d z : ι → ℝ) :
    Continuous (fun t => ∑ i, reparto d z t i) := by
  unfold reparto
  fun_prop

lemma suma_reparto_cero (d z : ι → ℝ) (hd : ∀ i, 0 ≤ d i) :
    ∑ i, reparto d z 0 i = 0 := by
  apply Finset.sum_eq_zero
  intro i _
  unfold reparto
  have h1 : (0 : ℝ) - sep d * rango z i ≤ 0 := by
    have := (sep_pos d hd).le
    have : (0 : ℝ) ≤ sep d * rango z i := by positivity
    linarith
  rw [max_eq_left h1, min_eq_right (hd i)]

lemma rango_le (z : ι → ℝ) (i : ι) : rango z i ≤ Fintype.card ι := by
  classical
  unfold rango
  calc _ ≤ (univ.image z).card := Finset.card_filter_le _ _
    _ ≤ univ.card := Finset.card_image_le
    _ = Fintype.card ι := Finset.card_univ

/-- Nivel en que todos reciben su importación: T = K·(|ι| + 1). -/
noncomputable def nivelTope (d : ι → ℝ) : ℝ := sep d * (Fintype.card ι + 1)

lemma suma_reparto_tope (d z : ι → ℝ) (hd : ∀ i, 0 ≤ d i) :
    ∑ i, reparto d z (nivelTope d) i = ∑ i, d i := by
  apply Finset.sum_congr rfl
  intro i _
  unfold reparto nivelTope
  have hr : (rango z i : ℝ) ≤ Fintype.card ι := by exact_mod_cast rango_le z i
  have hK := sep_pos d hd
  have h : d i ≤ sep d * (Fintype.card ι + 1) - sep d * rango z i := by
    have := le_sep d hd i
    nlinarith
  rw [min_eq_left (h.trans (le_max_right _ _))]

/-- **Propiedad 1, conservación de la energía (existencia del nivel).** Si d_i ≥ 0 y
0 ≤ E ≤ Σ_i d_i, existe un nivel t ≥ 0 con Σ_i q_i(t) = E. Junto con `reparto_factible`,
el reparto de ese nivel cumple 0 ≤ q_i ≤ d_i y Σ q_i = E. -/
theorem existe_nivel (d z : ι → ℝ) (hd : ∀ i, 0 ≤ d i) (E : ℝ) (hE0 : 0 ≤ E)
    (hE : E ≤ ∑ i, d i) :
    ∃ t, 0 ≤ t ∧ ∑ i, reparto d z t i = E := by
  have hT : (0 : ℝ) ≤ nivelTope d := by
    unfold nivelTope; have := sep_pos d hd; positivity
  have := intermediate_value_Icc hT (continuous_suma_reparto d z).continuousOn
  rw [suma_reparto_cero d z hd, suma_reparto_tope d z hd] at this
  obtain ⟨t, ht, hsum⟩ := this ⟨hE0, hE⟩
  exact ⟨t, ht.1, hsum⟩

lemma rango_lt (z : ι → ℝ) {i k : ι} (h : z k < z i) : rango z i < rango z k := by
  classical
  unfold rango
  apply Finset.card_lt_card
  rw [Finset.ssubset_iff_of_subset]
  · refine ⟨z i, ?_, ?_⟩
    · simp only [Finset.mem_filter, Finset.mem_image, Finset.mem_univ, true_and]
      exact ⟨⟨i, rfl⟩, h⟩
    · simp
  · intro p hp
    simp only [Finset.mem_filter] at hp ⊢
    exact ⟨hp.1, h.trans hp.2⟩

/-- **Prioridad por precio (condición (ii)).** Si el precio de i es mayor que el de k y
k recibe algo de energía, i recibe toda su importación. Hipótesis: d ≥ 0. -/
theorem prioridad (d z : ι → ℝ) (hd : ∀ i, 0 ≤ d i) (t : ℝ) {i k : ι} (h : z k < z i)
    (hk : 0 < reparto d z t k) : reparto d z t i = d i := by
  unfold reparto at hk ⊢
  have hK := sep_pos d hd
  have hr : (rango z i : ℝ) + 1 ≤ rango z k := by exact_mod_cast rango_lt z h
  have htk : sep d * rango z k < t := by
    by_contra hc
    have hc := not_lt.mp hc
    have : max 0 (t - sep d * rango z k) = 0 := max_eq_left (by linarith)
    rw [this] at hk
    exact absurd hk (not_lt.mpr (min_le_right _ _))
  have : d i ≤ t - sep d * rango z i := by
    have := le_sep d hd i
    nlinarith
  exact min_eq_left (this.trans (le_max_right _ _))

/-- **Llenado por niveles dentro de un grupo (condición (ii)).** Dos compradores con el
mismo precio reciben min(d_i, L) y min(d_k, L) con el mismo nivel L ≥ 0. -/
theorem nivel_comun (d z : ι → ℝ) (t : ℝ) {i k : ι} (h : z i = z k) :
    ∃ L, 0 ≤ L ∧ reparto d z t i = min (d i) L ∧ reparto d z t k = min (d k) L := by
  have hr : rango z i = rango z k := by unfold rango; rw [h]
  refine ⟨max 0 (t - sep d * rango z i), le_max_left _ _, rfl, ?_⟩
  unfold reparto; rw [hr]

/-- **Propiedad 1 con sobra oferta.** Si un reparto factible (0 ≤ q_i ≤ d_i) transa
E = Σ_i d_i, cada comprador recibe su importación, q = d. -/
theorem sobra_oferta_recibe_todo (d q : ι → ℝ) (hq : ∀ i, q i ≤ d i)
    (hE : ∑ i, q i = ∑ i, d i) (i : ι) : q i = d i := by
  exact (Finset.sum_eq_sum_iff_of_le (fun j _ => hq j)).mp hE i (mem_univ i)

/-- **Propiedad 2(b) (igualdad de energía con sobra oferta).** Con sobra oferta
(E = Σ d), el reparto no depende de los precios: con dos vectores de precios cualesquiera
(los de R3 y los de R0) y sus niveles, q^{R3} = q^{R0} = d. -/
theorem igual_energia_sobra_oferta (d z z' : ι → ℝ) (hd : ∀ i, 0 ≤ d i) (t t' : ℝ)
    (h : ∑ i, reparto d z t i = ∑ i, d i) (h' : ∑ i, reparto d z' t' i = ∑ i, d i)
    (i : ι) : reparto d z t i = reparto d z' t' i := by
  rw [sobra_oferta_recibe_todo d _ (fun j => (reparto_factible d z hd t j).2) h i,
    sobra_oferta_recibe_todo d _ (fun j => (reparto_factible d z' hd t' j).2) h' i]

/-- **Propiedad 1 y 2(a) con un comprador.** Si hay un solo comprador y el reparto
factible transa E (Σ q = E), entonces q_1 = E ≤ d_1, cualquiera sea su precio; por tanto
R3 y R0, que solo difieren en el precio, dan la misma energía. -/
theorem un_comprador_energia [Unique ι] (d q : ι → ℝ) (E : ℝ) (hq : ∀ i, q i ≤ d i)
    (hE : ∑ i, q i = E) : q default = E ∧ E ≤ d default := by
  rw [Fintype.sum_unique] at hE
  exact ⟨hE, hE ▸ hq default⟩

end FormaCerrada
