import Mathlib

/-!
# Forma cerrada del mercado P2P: objetos básicos

Proyecto para demostrar las propiedades de la regla horaria (forma cerrada) y de su
versión corregida frente a la dinámica de Chacón. Tesis de B. S. López-Méndez, MaIE,
Universidad de Nariño. Este archivo solo comprueba que Mathlib carga.
-/

/-- Balance presupuestario en su forma más simple: si cada comprador paga el mismo
precio por la energía que recibe y los vendedores cobran ese precio por lo que entregan,
lo que pagan los compradores es lo que cobran los vendedores cuando la energía cuadra. -/
theorem balance_simple {ι κ : Type*} [Fintype ι] [Fintype κ] (π : ℝ) (q : ι → ℝ) (v : κ → ℝ)
    (h : ∑ i, q i = ∑ j, v j) : ∑ i, π * q i = ∑ j, π * v j := by
  simp [← Finset.mul_sum, h]
