import Mathlib
import FormaCerrada.Dinamica

/-!
# Estabilidad de los compradores en la frontera (tarifa o piso)

Modelo: el de la propiedad 7 (`reposo_varios`): campo de precios
π̇_i = w_i(π_i) (F_i(π_i) − F̄(π)), con w_i(π) = (CU_i − π)(π − φ*),
F_i(π) = −κ(π) q_i y energías q fijas. `reposo_varios` prueba que todo estado
con ℒ ≠ ∅ y energía común en ℒ es un reposo de ese campo, y deja la estabilidad
sin probar.

Aquí se prueba la parte de la estabilidad que toca a los compradores de 𝒯 y ℱ:
1. Su peso de barrera vale cero en la frontera, de modo que la derivada de su
   componente del campo respecto del precio de otro comprador es cero
   (`fila_frontera_fuera_diagonal`): su fila del jacobiano solo tiene la diagonal,
   que es entonces un autovalor.
2. Esa diagonal vale −(CU_i − φ*)(F_i − F̄) en la tarifa (`derivada_tarifa`) y
   (CU_i − φ*)(F_i − F̄) en el piso (`derivada_piso`), cualquiera que sea la media
   F̄, siempre que sea diferenciable: el término de su derivada va multiplicado
   por w_i = 0.
3. Con F̄ igual a la aptitud del interior, F̄ = −κ(ℓ) q_ℒ (lo que prueba
   `reposo_varios` en el reposo), ese autovalor es negativo si y solo si se
   cumple la condición exacta (iv) estricta: κ(CU_i) q_i < κ(ℓ) q_ℒ en la tarifa
   (`estable_tarifa_iff`) y κ(φ*) q_i > κ(ℓ) q_ℒ en el piso (`estable_piso_iff`).

Lectura: en este modelo reducido, la condición exacta (iv), la de R2, es la
condición de estabilidad lineal de los compradores en la frontera. La condición
simplificada (comparar q y no κ q) no lo es. No se prueba aquí nada sobre los
modos del interior ni sobre el sistema completo con el reparto y los
multiplicadores.
-/

namespace FormaCerrada

/-- El peso de barrera se anula en la tarifa. -/
lemma pesoBarrera_tarifa (φ CU : ℝ) : pesoBarrera φ CU CU = 0 := by
  unfold pesoBarrera; ring

/-- El peso de barrera se anula en el piso. -/
lemma pesoBarrera_piso (φ CU : ℝ) : pesoBarrera φ CU φ = 0 := by
  unfold pesoBarrera; ring

/-- Derivada del peso de barrera: w'(π) = (CU − π) − (π − φ*). -/
lemma hasDerivAt_pesoBarrera (φ CU π : ℝ) :
    HasDerivAt (pesoBarrera φ CU) ((CU - π) - (π - φ)) π := by
  have h1 : HasDerivAt (fun x : ℝ => CU - x) (-1) π := by
    simpa using (hasDerivAt_id π).const_sub CU
  have h2 : HasDerivAt (fun x : ℝ => x - φ) 1 π := by
    simpa using (hasDerivAt_id π).sub_const φ
  have := h1.mul h2
  unfold pesoBarrera
  convert this using 1
  ring

/-- **Fila fuera de la diagonal.** Si el comprador i está en la frontera (w_i = 0),
su componente del campo no depende del precio de otro comprador: la derivada
respecto de ese precio es cero, sea cual sea H (la diferencia de aptitudes vista
como función del otro precio). -/
theorem fila_frontera_fuera_diagonal (w0 : ℝ) (hw0 : w0 = 0) (H : ℝ → ℝ) (x : ℝ) :
    HasDerivAt (fun y => w0 * H y) 0 x := by
  subst hw0
  simpa using (hasDerivAt_const x (0 : ℝ))

/-- **Diagonal en la tarifa.** Para cualquier aptitud propia F y media F̄
diferenciables en CU, la componente w(π)(F(π) − F̄(π)) tiene derivada
−(CU − φ*)(F(CU) − F̄(CU)) en π = CU. -/
theorem derivada_tarifa (φ CU : ℝ) (F Fbar : ℝ → ℝ) (F' Fbar' : ℝ)
    (hF : HasDerivAt F F' CU) (hFb : HasDerivAt Fbar Fbar' CU) :
    HasDerivAt (fun π => pesoBarrera φ CU π * (F π - Fbar π))
      (-(CU - φ) * (F CU - Fbar CU)) CU := by
  have h := (hasDerivAt_pesoBarrera φ CU CU).mul (hF.sub hFb)
  convert h using 1
  rw [pesoBarrera_tarifa]
  simp only [Pi.sub_apply]
  ring

/-- **Diagonal en el piso.** La misma componente tiene derivada
(CU − φ*)(F(φ*) − F̄(φ*)) en π = φ*. -/
theorem derivada_piso (φ CU : ℝ) (F Fbar : ℝ → ℝ) (F' Fbar' : ℝ)
    (hF : HasDerivAt F F' φ) (hFb : HasDerivAt Fbar Fbar' φ) :
    HasDerivAt (fun π => pesoBarrera φ CU π * (F π - Fbar π))
      ((CU - φ) * (F φ - Fbar φ)) φ := by
  have h := (hasDerivAt_pesoBarrera φ CU φ).mul (hF.sub hFb)
  convert h using 1
  rw [pesoBarrera_piso]
  simp only [Pi.sub_apply]
  ring

/-- La aptitud de precios F(π) = −κ(π) q es diferenciable donde π + 1 ≠ 0. -/
lemma hasDerivAt_aptitud (φ β q π : ℝ) (hπ : π + 1 ≠ 0) :
    HasDerivAt (fun x => -(kappa φ β x) * q) (-(-(φ / (π + 1) ^ 2)) * q) π := by
  have hk : HasDerivAt (fun x => kappa φ β x) (-(φ / (π + 1) ^ 2)) π := by
    unfold kappa
    have hd : HasDerivAt (fun x : ℝ => x + 1) 1 π := by
      simpa using (hasDerivAt_id π).add_const 1
    have := (hasDerivAt_const π φ).div hd hπ
    have := this.add_const β
    convert this using 1
    simp
    ring
  exact hk.neg.mul_const q

/-- **Estabilidad en la tarifa.** Con F(π) = −κ(π) q_i y la media igual a la aptitud
del interior en el reposo, F̄(CU) = −κ(ℓ) q_ℒ, el autovalor de la frontera,
−(CU − φ*)(F(CU) − F̄(CU)), es negativo si y solo si κ(CU) q_i < κ(ℓ) q_ℒ
(condición exacta (iv) estricta). -/
theorem estable_tarifa_iff (φ CU β qi ℓ qL : ℝ) (hlt : φ < CU) :
    -(CU - φ) * (-(kappa φ β CU) * qi - (-(kappa φ β ℓ) * qL)) < 0
      ↔ kappa φ β CU * qi < kappa φ β ℓ * qL := by
  have hpos : 0 < CU - φ := by linarith
  have key : -(CU - φ) * (-(kappa φ β CU) * qi - (-(kappa φ β ℓ) * qL))
      = (CU - φ) * (kappa φ β CU * qi - kappa φ β ℓ * qL) := by ring
  rw [key]
  constructor
  · intro h
    by_contra hc
    have := mul_nonneg hpos.le (sub_nonneg.mpr (not_lt.mp hc))
    linarith
  · intro h
    exact mul_neg_of_pos_of_neg hpos (by linarith)

/-- **Estabilidad en el piso.** El autovalor (CU − φ*)(F(φ*) − F̄(φ*)) es negativo si y
solo si κ(φ*) q_i > κ(ℓ) q_ℒ. -/
theorem estable_piso_iff (φ CU β qi ℓ qL : ℝ) (hlt : φ < CU) :
    (CU - φ) * (-(kappa φ β φ) * qi - (-(kappa φ β ℓ) * qL)) < 0
      ↔ kappa φ β ℓ * qL < kappa φ β φ * qi := by
  have hpos : 0 < CU - φ := by linarith
  have key : (CU - φ) * (-(kappa φ β φ) * qi - (-(kappa φ β ℓ) * qL))
      = (CU - φ) * (kappa φ β ℓ * qL - kappa φ β φ * qi) := by ring
  rw [key]
  constructor
  · intro h
    by_contra hc
    have := mul_nonneg hpos.le (sub_nonneg.mpr (not_lt.mp hc))
    linarith
  · intro h
    exact mul_neg_of_pos_of_neg hpos (by linarith)

/-- **Inestabilidad en la tarifa cuando falla la condición exacta.** Si
κ(CU) q_i > κ(ℓ) q_ℒ, el autovalor de la frontera es positivo: el comprador en su
tarifa se aleja de ella ante una perturbación hacia el interior. -/
theorem inestable_tarifa (φ CU β qi ℓ qL : ℝ) (hlt : φ < CU)
    (h : kappa φ β ℓ * qL < kappa φ β CU * qi) :
    0 < -(CU - φ) * (-(kappa φ β CU) * qi - (-(kappa φ β ℓ) * qL)) := by
  have hpos : 0 < CU - φ := by linarith
  have : -(kappa φ β CU) * qi - (-(kappa φ β ℓ) * qL) < 0 := by linarith
  nlinarith

end FormaCerrada
