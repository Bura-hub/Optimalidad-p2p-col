import Mathlib
import FormaCerrada.Presupuesto

/-!
# Propiedades 10, 11 y 12: equilibrio de Nash generalizado

**Modelo mínimo del juego.** Se toma el juego de A.1, ecs. (A1) y (A2), solo en lo que
hace falta para cada desviación unilateral:

* Bienestar del comprador i, ec. (A1), con P fijo (las entregas las eligen los
  vendedores): W_i = U_i + φ* q_i ln(1/(π_i + 1)) − β Σ_{ℓ≠i} π_ℓ q_ℓ, con q_i = Σ_j P_ji.
  `U i` es el valor del autoconsumo, dado para la hora.
* Restricciones del comprador sobre su propio precio: φ* ≤ π_i ≤ CU_i y la quinta de
  (A2), φ_j v_j ≤ Σ_i π_i P_ji para todo vendedor (juego de A.1), o b_j v_j ≤ Σ_i π_i P_ji
  (juego G_b de la propiedad 10).
* Con un solo comprador, P_j1 = v_j, de modo que la quinta restricción es π_1 v_j ≥ b_j v_j.
* Lado de los vendedores en G_b: W_j = U(a_j) + Σ_i π_i P_ji − b_j v_j.

Lo que no se modela: la elección de P por los vendedores con varios compradores (no hace
falta para negar el equilibrio, basta un comprador que mejora) ni el autoconsumo, que
está dado para la hora y entra como constante.
-/

set_option linter.unusedSectionVars false

namespace FormaCerrada

open Finset

/-- Término del bienestar del comprador que depende de su propio precio:
φ* q ln(1/(π + 1)). -/
noncomputable def terminoPrecio (φ q π : ℝ) : ℝ := φ * q * Real.log (1 / (π + 1))

/-- El término φ* q ln(1/(π+1)) es estrictamente decreciente en π ≥ 0 si φ* q > 0. -/
lemma terminoPrecio_estricto (φ q : ℝ) (hφq : 0 < φ * q) {π π' : ℝ} (hπ : 0 ≤ π)
    (hlt : π < π') : terminoPrecio φ q π' < terminoPrecio φ q π := by
  unfold terminoPrecio
  apply mul_lt_mul_of_pos_left _ hφq
  apply Real.log_lt_log
  · have : 0 < π' + 1 := by linarith
    positivity
  · apply one_div_lt_one_div_of_lt <;> linarith

/-! ## Propiedad 10: un comprador -/

section UnComprador

variable {κ : Type*} [Fintype κ]

/-- Precio factible del único comprador en G_b: φ* ≤ π ≤ CU_1 y π v_j ≥ b_j v_j. -/
def factibleGb (φ CU1 : ℝ) (b v : κ → ℝ) (π : ℝ) : Prop :=
  φ ≤ π ∧ π ≤ CU1 ∧ ∀ j, b j * v j ≤ π * v j

/-- **Propiedad 10, comprador.** Juego G_b con un comprador. Hipótesis: φ* ≥ 0,
φ* ≤ CU_1, b_marg ≤ CU_1, despacho por b creciente (v_j ≥ 0 y v_j > 0 ⇒ b_j ≤ b_marg) y un
vendedor marginal j₀ que vende (v_{j₀} > 0) con b_{j₀} = b_marg. Entonces
π* = max(φ*, b_marg) es factible, es el menor precio factible y, si φ* q > 0, es la
única mejor respuesta: todo otro precio factible da un bienestar estrictamente menor
(el resto de W_1 no depende de π_1 con P fijo). Además coincide con el precio de R3,
min(CU_1, max(φ*, b_marg)). -/
theorem gne_un_comprador (φ CU1 bm q : ℝ) (b v : κ → ℝ)
    (hφ : 0 ≤ φ) (hφCU : φ ≤ CU1) (hbm : bm ≤ CU1)
    (hv : ∀ j, 0 ≤ v j) (hdesp : ∀ j, 0 < v j → b j ≤ bm)
    (hmarg : ∃ j₀, 0 < v j₀ ∧ b j₀ = bm) :
    factibleGb φ CU1 b v (max φ bm)
    ∧ (∀ π, factibleGb φ CU1 b v π → max φ bm ≤ π)
    ∧ (0 < φ * q → ∀ π, factibleGb φ CU1 b v π → π ≠ max φ bm →
        terminoPrecio φ q π < terminoPrecio φ q (max φ bm))
    ∧ min CU1 (max φ bm) = max φ bm := by
  have hfac : factibleGb φ CU1 b v (max φ bm) := by
    refine ⟨le_max_left _ _, max_le hφCU hbm, fun j => ?_⟩
    rcases (hv j).lt_or_eq with hpos | hzero
    · exact mul_le_mul_of_nonneg_right ((hdesp j hpos).trans (le_max_right _ _)) (hv j)
    · rw [← hzero]; simp
  have hmin : ∀ π, factibleGb φ CU1 b v π → max φ bm ≤ π := by
    intro π ⟨h1, _, h3⟩
    obtain ⟨j₀, hv0, hb0⟩ := hmarg
    have := h3 j₀
    have hbπ : b j₀ ≤ π := le_of_mul_le_mul_right this hv0
    exact max_le h1 (hb0 ▸ hbπ)
  refine ⟨hfac, hmin, ?_, min_eq_right (max_le hφCU hbm)⟩
  intro hφq π hπ hne
  have hle := hmin π hπ
  exact terminoPrecio_estricto φ q hφq (hφ.trans (le_max_left _ _))
    (lt_of_le_of_ne hle (Ne.symm hne))

/-- **Propiedad 10, cada vendedor.** Con un comprador, la restricción de volumen
Σ_j P_j1 = E fija la entrega de cada vendedor dadas las de los demás: toda desviación
factible w de j (w_{j'} = v_{j'} para j' ≠ j y Σ w = E = Σ v) es w_j = v_j. Por tanto
ningún vendedor tiene una desviación que cambie su bienestar. -/
theorem vendedor_sin_desvio [DecidableEq κ] (v w : κ → ℝ) (E : ℝ) (j : κ)
    (hv : ∑ j', v j' = E) (hw : ∑ j', w j' = E) (hotros : ∀ j', j' ≠ j → w j' = v j') :
    w j = v j := by
  have h1 := Finset.add_sum_erase univ v (mem_univ j)
  have h2 := Finset.add_sum_erase univ w (mem_univ j)
  have h3 : ∑ j' ∈ univ.erase j, w j' = ∑ j' ∈ univ.erase j, v j' :=
    Finset.sum_congr rfl fun j' hj' => hotros j' (Finset.ne_of_mem_erase hj')
  linarith

/-- **Propiedad 10, lectura sumada del lado de los vendedores.** El despacho por b
creciente (v_j = s_j si b_j < b_marg, v_j = 0 si b_j > b_marg, Σ v = E) minimiza
Σ_j b_j v_j entre todos los despachos factibles (0 ≤ w_j ≤ s_j, Σ w = E). Como
Σ_j W_j = const + π_1 E − Σ_j b_j v_j con un comprador, ese despacho maximiza Σ_j W_j. -/
theorem despacho_por_costo_optimo (b s v w : κ → ℝ) (E bm : ℝ)
    (hbajo : ∀ j, b j < bm → v j = s j) (halto : ∀ j, bm < b j → v j = 0)
    (hv : ∑ j, v j = E) (hw0 : ∀ j, 0 ≤ w j) (hws : ∀ j, w j ≤ s j)
    (hw : ∑ j, w j = E) :
    ∑ j, b j * v j ≤ ∑ j, b j * w j := by
  have key : ∑ j, (b j - bm) * (w j - v j)
      = (∑ j, b j * w j - ∑ j, b j * v j) - (bm * ∑ j, w j - bm * ∑ j, v j) := by
    rw [Finset.mul_sum, Finset.mul_sum, ← Finset.sum_sub_distrib, ← Finset.sum_sub_distrib,
      ← Finset.sum_sub_distrib]
    exact Finset.sum_congr rfl fun j _ => by ring
  rw [hv, hw] at key
  have : 0 ≤ ∑ j, (b j - bm) * (w j - v j) := by
    apply Finset.sum_nonneg
    intro j _
    rcases lt_trichotomy (b j) bm with h | h | h
    · rw [hbajo j h]
      exact mul_nonneg_of_nonpos_of_nonpos (by linarith) (by linarith [hws j])
    · rw [h]; simp
    · rw [halto j h]
      exact mul_nonneg (by linarith) (by linarith [hw0 j])
  linarith

/-- **Propiedad 12 (la esquina de R4 no es GNE).** Con un comprador, φ* > 0, E > 0 y
CU_1 > max(φ*, b_marg), y las hipótesis de despacho de la propiedad 10, el comprador que
ofrece CU_1 (la esquina de R4) mejora estrictamente bajando a max(φ*, b_marg), que es
factible. Aquí q = E, la energía del único comprador. -/
theorem R4_no_es_gne (φ CU1 bm E : ℝ) (b v : κ → ℝ)
    (hφ : 0 < φ) (hE : 0 < E) (hCU : max φ bm < CU1)
    (hv : ∀ j, 0 ≤ v j) (hdesp : ∀ j, 0 < v j → b j ≤ bm)
    (hmarg : ∃ j₀, 0 < v j₀ ∧ b j₀ = bm) :
    factibleGb φ CU1 b v (max φ bm)
    ∧ terminoPrecio φ E CU1 < terminoPrecio φ E (max φ bm) := by
  have hφCU : φ ≤ CU1 := (le_max_left _ _).trans hCU.le
  have hbm : bm ≤ CU1 := (le_max_right _ _).trans hCU.le
  obtain ⟨hfac, _, hbest, _⟩ := gne_un_comprador φ CU1 bm E b v hφ.le hφCU hbm hv hdesp hmarg
  refine ⟨hfac, hbest (mul_pos hφ hE) CU1 ?_ hCU.ne'⟩
  refine ⟨hφCU, le_rfl, fun j => ?_⟩
  rcases (hv j).lt_or_eq with hpos | hzero
  · exact mul_le_mul_of_nonneg_right ((hdesp j hpos).trans hbm) (hv j)
  · rw [← hzero]; simp

end UnComprador

/-! ## Propiedad 11: dos o más compradores -/

section VariosCompradores

variable {ι κ : Type*} [Fintype ι] [Fintype κ] [DecidableEq ι]

/-- Bienestar del comprador i, ec. (A1), con P (y por tanto q) fijo:
W_i = U_i + φ* q_i ln(1/(π_i+1)) − β Σ_{ℓ≠i} π_ℓ q_ℓ. -/
noncomputable def bienestarComprador (U φ β : ℝ) (π q : ι → ℝ) (i : ι) : ℝ :=
  U + terminoPrecio φ (q i) (π i) - β * ∑ ℓ ∈ univ.erase i, π ℓ * q ℓ

/-- Con Σ_i π_i = Π > |ℐ*| φ*, algún comprador ofrece más que el piso del juego. -/
lemma existe_sobre_piso (π : ι → ℝ) (φ S : ℝ) (hS : ∑ i, π i = S)
    (hgt : (Fintype.card ι : ℝ) * φ < S) : ∃ i, φ < π i := by
  have : ∑ _i : ι, φ < ∑ i, π i := by
    rw [Finset.sum_const, Finset.card_univ, nsmul_eq_mul, hS]; exact hgt
  obtain ⟨i, _, hi⟩ := Finset.exists_lt_of_sum_lt this
  exact ⟨i, hi⟩

/-- Con σ > 0 y alguna tarifa sobre el piso (todas ≥ φ*), Π > |ℐ*| φ*. Con I ≥ 2,
σ = (I − 1)/I > 0. -/
lemma suma_sobre_piso (φ σ : ℝ) (CU : ι → ℝ) (hσ : 0 < σ) (hCU : ∀ i, φ ≤ CU i)
    (halguna : ∃ i, φ < CU i) :
    (Fintype.card ι : ℝ) * φ < sumaPrecios φ σ CU := by
  unfold sumaPrecios
  obtain ⟨i₀, hi₀⟩ := halguna
  have : ∑ _i : ι, φ < ∑ i, (φ + σ * (CU i - φ)) := by
    apply Finset.sum_lt_sum
    · intro i _; have := hCU i; nlinarith
    · exact ⟨i₀, mem_univ _, by nlinarith⟩
  rwa [Finset.sum_const, Finset.card_univ, nsmul_eq_mul] at this

/-- En el juego de A.1, la quinta restricción de (A2) se cumple sola cuando todos los
precios están sobre el piso del juego y el vendedor entra (φ_j ≤ φ*): φ_j v_j ≤ Σ_i π_i P_ji
con v_j = Σ_i P_ji y P ≥ 0. -/
lemma quinta_restriccion (P : ι → ℝ) (π : ι → ℝ) (φ φj : ℝ) (hP : ∀ i, 0 ≤ P i)
    (hπ : ∀ i, φ ≤ π i) (hφj : φj ≤ φ) (_hφj0 : 0 ≤ φj) :
    φj * ∑ i, P i ≤ ∑ i, π i * P i := by
  rw [Finset.mul_sum]
  exact Finset.sum_le_sum fun i _ =>
    mul_le_mul_of_nonneg_right (hφj.trans (hπ i)) (hP i)

/-- Si el comprador i baja su precio de π_i a p' (con 0 ≤ p' < π_i) y su energía y la de
los demás no cambian, su bienestar sube estrictamente cuando φ* q_i > 0. -/
lemma mejora_al_bajar (U φ β : ℝ) (π q : ι → ℝ) (i : ι) (p' : ℝ) (hp' : 0 ≤ p')
    (hlt : p' < π i) (hφq : 0 < φ * q i) :
    bienestarComprador U φ β π q i
      < bienestarComprador U φ β (Function.update π i p') q i := by
  unfold bienestarComprador
  have hotros : ∑ ℓ ∈ univ.erase i, Function.update π i p' ℓ * q ℓ
      = ∑ ℓ ∈ univ.erase i, π ℓ * q ℓ := by
    apply Finset.sum_congr rfl
    intro ℓ hℓ
    rw [Function.update_of_ne (Finset.ne_of_mem_erase hℓ)]
  rw [hotros, Function.update_self]
  have := terminoPrecio_estricto φ (q i) hφq hp' hlt
  linarith

/-- **Propiedad 11, sobra oferta (juego de A.1).** Hipótesis: φ* > 0, φ* ≤ CU_i, σ > 0
(dos o más compradores), alguna CU_i > φ*, precios del perfil en su banda con
Σ_i π_i = Π (propiedad 3), y sobra oferta: cada comprador recibe su importación
q_i = d_i > 0 cualquiera sea su precio (`sobra_oferta_recibe_todo`). Entonces existe un
comprador i con π_i > φ* para el que bajar a φ* es factible (banda y quinta restricción
para todo vendedor que entra, con P ≥ 0) y sube estrictamente su bienestar: el perfil
no es un GNE. -/
theorem no_gne_sobra_oferta (U β φ σ : ℝ) (CU π d : ι → ℝ) (P : κ → ι → ℝ) (φv : κ → ℝ)
    (hφ : 0 < φ) (hσ : 0 < σ) (hCU : ∀ i, φ ≤ CU i) (halguna : ∃ i, φ < CU i)
    (hπ : ∀ i, φ ≤ π i ∧ π i ≤ CU i) (hS : ∑ i, π i = sumaPrecios φ σ CU)
    (hd : ∀ i, 0 < d i) (hP : ∀ j i, 0 ≤ P j i) (hφv : ∀ j, φv j ≤ φ ∧ 0 ≤ φv j) :
    ∃ i, φ < π i ∧
      (φ ≤ Function.update π i φ i ∧ Function.update π i φ i ≤ CU i) ∧
      (∀ j, φv j * ∑ i', P j i' ≤ ∑ i', Function.update π i φ i' * P j i') ∧
      bienestarComprador U φ β π d i
        < bienestarComprador U φ β (Function.update π i φ) d i := by
  obtain ⟨i, hi⟩ := existe_sobre_piso π φ _ hS (suma_sobre_piso φ σ CU hσ hCU halguna)
  refine ⟨i, hi, ?_, ?_, ?_⟩
  · rw [Function.update_self]; exact ⟨le_rfl, hCU i⟩
  · intro j
    apply quinta_restriccion (P j) _ φ (φv j) (hP j) _ (hφv j).1 (hφv j).2
    intro i'
    by_cases h : i' = i
    · subst h; rw [Function.update_self]
    · rw [Function.update_of_ne h]; exact (hπ i').1
  · exact mejora_al_bajar U φ β π d i φ hφ.le hi (mul_pos hφ (hd i))

/-- **Propiedad 11, sobra demanda (juego de A.1), con la hipótesis adicional.** Si un
comprador i con π_i > φ* recibe energía (q_i > 0) y puede bajar a un p' ∈ [φ*, π_i) sin
perder su prioridad (hipótesis: con p' su energía y la de los demás no cambian, es
decir, el reparto q es el mismo), entonces p' es factible en el juego de A.1 y su
bienestar sube estrictamente: el perfil no es un GNE. En el juego G_b la conclusión es la
misma si además la quinta restricción con costo b sigue cumpliéndose con p' (hipótesis
que no se deduce: en G_b la quinta restricción no se sigue de la cuarta). -/
theorem no_gne_sobra_demanda (U β φ p' : ℝ) (CU π q : ι → ℝ) (P : κ → ι → ℝ)
    (φv : κ → ℝ) (i : ι)
    (hφ : 0 < φ) (hπ : ∀ i, φ ≤ π i ∧ π i ≤ CU i) (hp' : φ ≤ p') (hlt : p' < π i)
    (hq : 0 < q i) (hP : ∀ j i, 0 ≤ P j i) (hφv : ∀ j, φv j ≤ φ ∧ 0 ≤ φv j) :
    (φ ≤ Function.update π i p' i ∧ Function.update π i p' i ≤ CU i) ∧
      (∀ j, φv j * ∑ i', P j i' ≤ ∑ i', Function.update π i p' i' * P j i') ∧
      bienestarComprador U φ β π q i
        < bienestarComprador U φ β (Function.update π i p') q i := by
  refine ⟨?_, ?_, ?_⟩
  · rw [Function.update_self]; exact ⟨hp', hlt.le.trans (hπ i).2⟩
  · intro j
    apply quinta_restriccion (P j) _ φ (φv j) (hP j) _ (hφv j).1 (hφv j).2
    intro i'
    by_cases h : i' = i
    · subst h; rw [Function.update_self]; exact hp'
    · rw [Function.update_of_ne h]; exact (hπ i').1
  · exact mejora_al_bajar U φ β π q i p' (hφ.le.trans hp') hlt (mul_pos hφ hq)

end VariosCompradores

end FormaCerrada
