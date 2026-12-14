"""
mediciones_n.py — Rehace las mediciones N de CANON §14.39 (punto NOV, 4-nov-2026),
perdidas con el disco. Encargo K-11b, decisión del autor del 14-dic-2026:
«Rehacer las que tienen definición».

Actividades 2.2, 3.1, 3.2 y 3.3 (las de la revisión de la tesis de noviembre).

Qué mide cada una (definición recuperada de la función `e1_nov` del
verificador de noviembre y de las claves que citaba la tesis r2 a r7):

  N1  E0: lo que gana cada institución con el mercado P2P y con el P2P
      colectivo frente a C1, por kWh que aporta al intercambio (vendido más
      comprado dentro). La comunidad es el total entre el aporte total.
      (K-11 la daba por irrecuperable; su definición está en `e1_nov`.)
  N2  Los 13 casos: medias por día entre semana (lunes a viernes, festivos
      incluidos) y de fin de semana, por institución y de la comunidad.
  N3  El valor de un kWh acreditado en C1 (CU − Cv) y en C4 (CU − Cv − Θ),
      con las tarifas medias del horizonte de cada comercializador, sin COT.
  N4  E0: la banda de cada vendedora por mes, techo del comprador menos piso
      del vendedor, ponderada por los kWh que vende.
  N6  Los 13 casos: la parte del vendedor con la forma cerrada (la del
      canon), con el punto medio de la banda y con la regla de la razón
      entre oferta y demanda (SDR, Liu et al. 2017). La ganancia total no
      cambia con el método de precio.
  N7  E0, mes a mes: inyección, importación, intercambio, demanda, la
      factura sin planta (CU·D) y la factura con C1, C4 y P2P
      (factura sin planta menos el beneficio).

No simula. Lee solo artefactos con huella única en HUELLAS.csv (sha256
exacto) y se detiene si una compuerta no se cumple.

  timeout 600 .venv/Scripts/python.exe -u reformateo/documento/scripts/mediciones_n_2026-12-14/mediciones_n.py

Salida: SALIDAS_LOCAL/mediciones_n_2026-12-14/ (tablas n*_*.csv, cifras.csv,
GUIONES.csv, HUELLAS_propuestas.csv, procedencia.txt y logs/).
"""
from __future__ import annotations

import hashlib
import platform
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[3]
SAL = RAIZ / "SALIDAS_SERVIDOR"
ENTREGA = SAL / "entrega_matriz_reposo_2026-09-19"
MATRIZ = ENTREGA / "SALIDAS_SERVIDOR" / "matriz_reposo"
HUELLAS = RAIZ / "Documentos" / "canon_2026-09" / "HUELLAS.csv"
OUT = RAIZ / "SALIDAS_LOCAL" / "mediciones_n_2026-12-14"
CARPETA_DESTINO = "mediciones_n_2026-12-14"      # ruta propuesta bajo SALIDAS_SERVIDOR/

CASOS = ["E0", "E1", "E2", "E3", "E4", "E5", "P1", "P2", "K1", "I1", "N1", "CV2", "SINU"]
INST = ["Udenar", "Mariana", "UCC", "HUDN", "Cesmag"]
MESES = ["2025-%02d" % m for m in range(4, 13)]
TIPO = {False: "entre_semana", True: "fin_de_semana"}


class MedicionError(RuntimeError):
    pass


def exige(c, m):
    if not c:
        raise MedicionError(m)


_H = pd.read_csv(HUELLAS)
LEIDOS: list[str] = []
COMPUERTAS: list[str] = []
CIFRAS: list[dict] = []
LOG: list[str] = []


def say(t):
    print(t)
    LOG.append(t)


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def huella(p: Path) -> None:
    pos = p.resolve().as_posix()
    f = _H[[pos.endswith("/" + r) for r in _H["ruta"]]]
    exige(len(f) == 1, f"{p}: {len(f)} huellas en HUELLAS.csv")
    h = sha256(p)
    exige(h == f["sha256"].iloc[0], f"{p}: sha256 distinta de HUELLAS.csv")
    LEIDOS.append(f"{p.relative_to(RAIZ).as_posix()} (grupo {f['grupo'].iloc[0]}; sha256 {h[:16]}...)")


def lee_csv(p: Path, **kw) -> pd.DataFrame:
    huella(p)
    return pd.read_csv(p, **kw)


def a64(d: pd.DataFrame) -> pd.DataFrame:
    for c in d.columns:
        if d[c].dtype == "float32":
            d[c] = d[c].astype("float64")
    return d


def tabla(caso: str, t: str) -> pd.DataFrame:
    partes = sorted((MATRIZ / caso / "almacen" / "m1" / t).glob("*.parquet"))
    exige(partes, f"sin partes en {caso}/{t}")
    for p in partes:
        huella(p)
    return a64(pd.concat([pd.read_parquet(p) for p in partes], ignore_index=True))


def igual(a, b, tol, que):
    exige(abs(float(a) - float(b)) <= tol, f"compuerta {que}: {float(a)!r} frente a {float(b)!r} (tol. {tol})")


def compuerta(texto):
    COMPUERTAS.append(texto)
    say(f"  [compuerta] {texto}")


def cifra(clave, valor, unidad, fuente):
    exige(np.isfinite(valor), f"cifra no finita: {clave}")
    CIFRAS.append(dict(clave=clave, valor=repr(float(valor)), unidad=unidad, fuente=fuente))


# ═══════════════════════════════════════════════════════════════════════════
def n1(pc: pd.DataFrame) -> pd.DataFrame:
    """N1: ganancia sobre C1 por kWh aportado al intercambio, E0."""
    e = pc[(pc.caso == "E0") & (pc.institucion.isin(INST))].set_index("institucion").loc[INST]
    ap = e.vendido_dentro_kwh + e.comprado_dentro_kwh
    igual(ap.sum(), 2 * 4592.02, 0.01, "N1: el aporte total es dos veces la energía transada de E0 (CANON §4)")
    filas = []
    for mec, col in (("P2P", "B_P2P_COP"), ("P2Pcom", "P2Pcom_COP")):
        g = e[col] - e.B_C1_COP
        for i in INST:
            filas.append(dict(mecanismo=mec, institucion=i, ganancia_COP=g[i], aporte_kwh=ap[i],
                              gan_kwh=g[i] / ap[i]))
            cifra(f"n1__E0__{mec}__{i}__gan_kwh", g[i] / ap[i], "COP/kWh", "e1/PC")
        filas.append(dict(mecanismo=mec, institucion="comunidad", ganancia_COP=g.sum(), aporte_kwh=ap.sum(),
                          gan_kwh=g.sum() / ap.sum()))
        cifra(f"n1__E0__{mec}__gan_media_kwh", g.sum() / ap.sum(), "COP/kWh", "e1/PC")
        cifra(f"n1__E0__{mec}__media_filas_kwh", float((g / ap).mean()), "COP/kWh", "e1/PC")
    d = pd.DataFrame(filas)
    # la ganancia del mercado sobre C1 de la comunidad es el ahorro del intercambio (la banda)
    ahorro = float(e.B_P2P_COP.sum() - e.B_C1_COP.sum())
    igual(d[(d.mecanismo == "P2P") & (d.institucion == "comunidad")].ganancia_COP.iloc[0], ahorro, 1e-6, "N1")
    compuerta("N1: aporte total = 2 × 4 592,02 kWh; la comunidad suma las cinco instituciones (e1/PC)")
    return d


def n2() -> pd.DataFrame:
    """N2: día entre semana frente a fin de semana, 13 casos."""
    filas = []
    pc = PC.set_index(["caso", "institucion"])
    for caso in CASOS:
        a = tabla(caso, "agentes")
        e = tabla(caso, "escenarios")
        a["finde"] = a.dia_semana >= 5
        e["finde"] = e.dia_semana >= 5
        exige(set(a.dia_semana.unique()) <= set(range(7)), f"{caso}: dia_semana fuera de 0 a 6")
        nd = a.groupby("finde").fecha.apply(lambda s: s.dt.normalize().nunique())
        exige(nd.sum() == 256, f"{caso}: {nd.sum()} días, no 256")
        if caso == "E0":
            exige((nd[False], nd[True]) == (182, 74), f"E0: {nd.to_dict()} días")
        B = e[e.escenario.isin(["P2P", "C1"])].groupby(["agente", "finde", "escenario"]).valor.sum().unstack()
        mags = ["demanda", "generacion", "sobrante", "faltante", "vende_p2p", "compra_p2p"]
        g = a.groupby(["agente", "finde"])[mags].sum()
        agentes = [x for x in INST if x in a.agente.unique()]
        for fin in (False, True):
            com = {m: 0.0 for m in mags}
            comB = {"P2P": 0.0, "C1": 0.0}
            for ag in agentes:
                fila = dict(caso=caso, institucion=ag, dia=TIPO[fin], n_dias=int(nd[fin]))
                for m in mags:
                    fila[m + "_kwh_dia"] = g.loc[(ag, fin), m] / nd[fin]
                    com[m] += g.loc[(ag, fin), m]
                fila["beneficio_P2P_COP_dia"] = B.loc[(ag, fin), "P2P"] / nd[fin]
                fila["ganancia_P2P_C1_COP_dia"] = (B.loc[(ag, fin), "P2P"] - B.loc[(ag, fin), "C1"]) / nd[fin]
                for k in ("P2P", "C1"):
                    comB[k] += B.loc[(ag, fin), k]
                filas.append(fila)
            fila = dict(caso=caso, institucion="comunidad", dia=TIPO[fin], n_dias=int(nd[fin]))
            for m in mags:
                fila[m + "_kwh_dia"] = com[m] / nd[fin]
            fila["beneficio_P2P_COP_dia"] = comB["P2P"] / nd[fin]
            fila["ganancia_P2P_C1_COP_dia"] = (comB["P2P"] - comB["C1"]) / nd[fin]
            filas.append(fila)
        # compuertas contra e1/PC: lo vendido y comprado dentro y P2P − C1 del horizonte
        for ag in agentes:
            v = sum(g.loc[(ag, f), "vende_p2p"] for f in (False, True))
            c = sum(g.loc[(ag, f), "compra_p2p"] for f in (False, True))
            gan = sum(B.loc[(ag, f), "P2P"] - B.loc[(ag, f), "C1"] for f in (False, True))
            igual(v, pc.loc[(caso, ag), "vendido_dentro_kwh"], 0.01, f"N2 {caso} {ag}: vendido dentro (e1/PC)")
            igual(c, pc.loc[(caso, ag), "comprado_dentro_kwh"], 0.01, f"N2 {caso} {ag}: comprado dentro (e1/PC)")
            igual(gan, pc.loc[(caso, ag), "B_P2P_COP"] - pc.loc[(caso, ag), "B_C1_COP"], 1.0,
                  f"N2 {caso} {ag}: P2P − C1 del horizonte (e1/PC)")
    d = pd.DataFrame(filas)
    # E0: la demanda del horizonte de cada institución es la de cifras_datos
    for i in INST:
        s = d[(d.caso == "E0") & (d.institucion == i)]
        igual((s.demanda_kwh_dia * s.n_dias).sum(), float(CD[f"demanda_kWh__{i}"]), 0.1, f"N2 E0 {i}: demanda (e1/D)")
    compuerta("N2: 182 días entre semana y 74 de fin de semana en E0 (256 en cada caso); demanda de E0 = e1/D (0,1 kWh); "
              "vendido y comprado dentro y P2P − C1 del horizonte = e1/PC en los 13 casos (0,01 kWh; 1 COP)")
    for r in d.itertuples():
        for col in ("demanda", "generacion", "sobrante", "faltante", "vende_p2p", "compra_p2p"):
            cifra(f"n2__{r.caso}__{r.institucion}__{r.dia}__{col}_kwh_dia", getattr(r, col + "_kwh_dia"), "kWh/día",
                  "almacén agentes")
        cifra(f"n2__{r.caso}__{r.institucion}__{r.dia}__beneficio_P2P_COP_dia", r.beneficio_P2P_COP_dia, "COP/día",
              "almacén escenarios")
        cifra(f"n2__{r.caso}__{r.institucion}__{r.dia}__ganancia_P2P_C1_COP_dia", r.ganancia_P2P_C1_COP_dia, "COP/día",
              "almacén escenarios")
    return d


def n3() -> pd.DataFrame:
    """N3: valor del kWh acreditado en C1 y en C4, sin COT (C-390)."""
    dd = pd.to_numeric(CD[CD.index.str.startswith("tarifa_media__")])
    filas = []
    for com, et in (("ASC", "A"), ("CEDENAR", "B")):
        cu, cvm, th = (dd[f"tarifa_media__{com}__{x}"] for x in ("CU_aplicado", "Cvm", "Theta"))
        c1, c4 = cu - cvm, cu - cvm - th
        # identidad del costo unitario: C4 es la generación más el COT
        igual(c4, dd[f"tarifa_media__{com}__Gm"] + dd[f"tarifa_media__{com}__COT"], 0.02,
              f"N3 {et}: CU − Cv − Θ = Gm + COT")
        filas.append(dict(comercializador=et, CU=cu, Cv=cvm, Theta=th, kwh_C1=c1, kwh_C4=c4))
        cifra(f"n3__{et}__kwh_C1", c1, "COP/kWh", "e1/D")
        cifra(f"n3__{et}__kwh_C4", c4, "COP/kWh", "e1/D")
    compuerta("N3: C1 = CU − Cv y C4 = CU − Cv − Θ de las medias de e1/D, sin descontar el COT; C4 = Gm + COT (0,02 COP/kWh)")
    return pd.DataFrame(filas)


def n4() -> pd.DataFrame:
    """N4: banda mensual de cada vendedora en E0, ponderada por los kWh que vende."""
    f = tabla("E0", "flujos")
    a = tabla("E0", "agentes")
    piso_foro = lee_csv(MATRIZ / "figuras_foro" / "foro_e1_piso_m1.csv").set_index("mes")
    valor_foro = lee_csv(MATRIZ / "figuras_foro" / "foro_e2_valor_m1.csv").set_index("mes")
    f["banda"] = f.techo_comprador - f.piso_vendedor
    exige((f.banda > 0).all(), "N4: banda no positiva")
    filas = []
    for mes in MESES:
        fm = f[f.mes == mes]
        igual((fm.banda * fm.kwh).sum(), fm.prima_vendedor.sum() + fm.ahorro_comprador.sum(), 0.5,
              f"N4 {mes}: banda × kWh = prima + ahorro")
        igual((fm.banda * fm.kwh).sum(), valor_foro.loc[mes, "ahorro"], 3e-4 * valor_foro.loc[mes, "ahorro"],
              f"N4 {mes}: ahorro del mes (foro_e2, sumado en float32)")
        for v in INST + ["comunidad"]:
            s = fm if v == "comunidad" else fm[fm.vendedor == v]
            piso_ag = (a[(a.mes == mes) & (a.agente == v)].piso.unique() if v != "comunidad" else np.array([np.nan]))
            if v != "comunidad":
                exige(len(piso_ag) == 1, f"N4 {mes} {v}: piso no constante en el mes")
                igual(piso_ag[0], piso_foro.loc[mes, v], 1e-3, f"N4 {mes} {v}: piso = foro_e1")
            k = s.kwh.sum()
            filas.append(dict(mes=mes, vendedor=v, kwh_vendido=k,
                              piso=piso_ag[0] if v != "comunidad" else np.nan,
                              techo_medio=(s.techo_comprador * s.kwh).sum() / k if k > 0 else np.nan,
                              banda=(s.banda * s.kwh).sum() / k if k > 0 else np.nan,
                              banda_x_kwh_COP=(s.banda * s.kwh).sum()))
    for v in INST + ["comunidad"]:
        s = f if v == "comunidad" else f[f.vendedor == v]
        filas.append(dict(mes="horizonte", vendedor=v, kwh_vendido=s.kwh.sum(), piso=np.nan,
                          techo_medio=(s.techo_comprador * s.kwh).sum() / s.kwh.sum(),
                          banda=(s.banda * s.kwh).sum() / s.kwh.sum(), banda_x_kwh_COP=(s.banda * s.kwh).sum()))
    d = pd.DataFrame(filas)
    igual(d[d.mes == "horizonte"].query("vendedor == 'comunidad'").kwh_vendido.iloc[0], 4592.02, 0.005,
          "N4: energía de E0 (CANON §4)")
    compuerta("N4: Σ banda·kWh = prima + ahorro (0,5 COP) y = ahorro del mes de foro_e2 (3·10⁻⁴ relativo, float32) en los 9 meses; "
              "piso del vendedor constante en el mes e igual a foro_e1 (10⁻³); energía 4 592,02 kWh")
    for r in d.itertuples():
        if r.kwh_vendido > 0:
            cifra(f"n4__E0__{r.mes}__{r.vendedor}__banda", r.banda, "COP/kWh", "almacén flujos")
            cifra(f"n4__E0__{r.mes}__{r.vendedor}__kwh_vendido", r.kwh_vendido, "kWh", "almacén flujos")
        if r.mes != "horizonte" and r.vendedor != "comunidad":
            cifra(f"n4__E0__{r.mes}__{r.vendedor}__piso", r.piso, "COP/kWh", "almacén agentes")
    return d


def precio_sdr(ls, lb, sdr):
    """Regla SDR (Liu et al., 2017): con SDR < 1, P = λb·λs / ((λb − λs)·SDR + λs); si no, λs."""
    return np.where(sdr < 1.0, lb * ls / ((lb - ls) * sdr + ls), ls)


def n6() -> pd.DataFrame:
    """N6: parte del vendedor con tres métodos de precio, 13 casos."""
    cmp_ = lee_csv(ENTREGA / "compara_matriz_reposo.csv", skiprows=1)
    cmp_ = cmp_[cmp_.institucion == "comunidad"].set_index("caso")
    filas = []
    for caso in CASOS:
        f = tabla(caso, "flujos")
        a = tabla(caso, "agentes")
        hs = a.groupby("hora")[["sobrante", "faltante"]].sum()
        exige((hs.loc[f.hora.unique(), "faltante"] > 0).all(), f"N6 {caso}: hora con mercado sin faltante")
        sdr = f.hora.map(hs.sobrante / hs.faltante).to_numpy()
        ls, lb, k = f.piso_vendedor.to_numpy(), f.techo_comprador.to_numpy(), f.kwh.to_numpy()
        banda = ((lb - ls) * k).sum()
        igual(banda, f.prima_vendedor.sum() + f.ahorro_comprador.sum(), max(1.0, 1e-7 * banda),
              f"N6 {caso}: la banda es prima + ahorro")
        metodos = {
            "forma_cerrada": f.prima_vendedor.sum() / (f.prima_vendedor.sum() + f.ahorro_comprador.sum()),
            "mid_market": (((ls + lb) / 2 - ls) * k).sum() / banda,
            "sdr": ((precio_sdr(ls, lb, sdr) - ls) * k).sum() / banda,
        }
        igual(metodos["forma_cerrada"], cmp_.loc[caso, "parte_vendedor_nueva"], 1e-9,
              f"N6 {caso}: forma cerrada = parte_vendedor_nueva (CANON §4)")
        for m, p in metodos.items():
            exige(0.0 <= p <= 1.0, f"N6 {caso} {m}: parte fuera de [0, 1]")
            filas.append(dict(caso=caso, metodo=m, parte_vendedor=p, ganancia_total_COP=banda,
                              prima_COP=p * banda, ahorro_comprador_COP=(1 - p) * banda,
                              horas_sdr_mayor_1=int((hs.loc[f.hora.unique()].sobrante
                                                     >= hs.loc[f.hora.unique()].faltante).sum()) if m == "sdr" else np.nan))
            cifra(f"n6__{caso}__{m}__parte_vendedor", p, "fracción", "almacén flujos y agentes")
    d = pd.DataFrame(filas)
    igual(round(d[(d.caso == "E0") & (d.metodo == "forma_cerrada")].parte_vendedor.iloc[0], 3), 0.542, 0,
          "N6: parte del vendedor de E0 = 0,542 (CANON §4)")
    exige((d.groupby("caso").ganancia_total_COP.agg(lambda x: x.max() - x.min()) <= 1.0).all(),
          "N6: la ganancia total cambia con el método")
    compuerta("N6: la forma cerrada reproduce parte_vendedor_nueva de compara_matriz_reposo.csv en los 13 casos "
              "(10⁻⁹; E0 0,542); la banda es prima + ahorro; la ganancia total no cambia con el método (1 COP)")
    return d


def n7() -> pd.DataFrame:
    """N7: E0 mes a mes, intercambio y facturas (factura = CU·D − B)."""
    a = tabla("E0", "agentes")
    e = tabla("E0", "escenarios")
    d72 = lee_csv(ENTREGA / "optimalidad_D72" / "E0_mensual.csv").set_index(["agente", "mes"])
    valor_foro = lee_csv(MATRIZ / "figuras_foro" / "foro_e2_valor_m1.csv").set_index("mes")
    a["cud"] = a.techo * a.demanda
    g = a.groupby(["agente", "mes"])[["sobrante", "faltante", "vende_p2p", "compra_p2p", "demanda", "generacion", "cud"]].sum()
    B = e[e.escenario.isin(["C1", "C4", "P2P"])].groupby(["agente", "mes", "escenario"]).valor.sum().unstack()
    filas = []
    for mes in MESES:
        tot = None
        for ag in INST:
            x = g.loc[(ag, mes)]
            fila = dict(mes=mes, institucion=ag, inyeccion_kWh=x.sobrante, importacion_kWh=x.faltante,
                        vendido_dentro_kWh=x.vende_p2p, comprado_dentro_kWh=x.compra_p2p,
                        demanda_kWh=x.demanda, generacion_kWh=x.generacion, factura_sin_gen=x.cud)
            for esc in ("C1", "C4", "P2P"):
                fila[esc] = B.loc[(ag, mes), esc]
                fila["factura_" + esc] = x.cud - B.loc[(ag, mes), esc]
            igual(fila["P2P"], d72.loc[(ag, mes), "B_P2P_COP"], 2.0, f"N7 {mes} {ag}: B_P2P = D72")
            igual(fila["C4"], d72.loc[(ag, mes), "B_C4_COP"], 2.0, f"N7 {mes} {ag}: B_C4 = D72")
            filas.append(fila)
            tot = {k: (v if not isinstance(v, str) else None) for k, v in fila.items()} if tot is None else \
                {k: (tot[k] + v if not isinstance(v, str) else None) for k, v in fila.items()}
        tot.update(mes=mes, institucion="comunidad")
        igual(tot["P2P"] - tot["C1"], valor_foro.loc[mes, "ahorro"], 3e-4 * valor_foro.loc[mes, "ahorro"],
              f"N7 {mes}: P2P − C1 = ahorro del mes (foro_e2, sumado en float32)")
        filas.append(tot)
    d = pd.DataFrame(filas)
    pc = PC[PC.caso == "E0"].set_index("institucion")
    for ag in INST:
        s = d[d.institucion == ag]
        for col, pcc, tol in (("inyeccion_kWh", "inyeccion_kwh", 0.01), ("importacion_kWh", "importacion_kwh", 0.05),
                              ("vendido_dentro_kWh", "vendido_dentro_kwh", 0.01),
                              ("comprado_dentro_kWh", "comprado_dentro_kwh", 0.01),
                              ("C1", "B_C1_COP", 2.0), ("C4", "B_C4_COP", 2.0), ("P2P", "B_P2P_COP", 2.0)):
            igual(s[col].sum(), pc.loc[ag, pcc], tol, f"N7 {ag}: {col} del horizonte (e1/PC)")
    exige(np.allclose(d.factura_C1, d.factura_sin_gen - d.C1) and np.allclose(d.factura_P2P, d.factura_sin_gen - d.P2P),
          "N7: factura mal formada")
    compuerta("N7: B de P2P y C4 por institución y mes = optimalidad_D72/E0_mensual.csv (2 COP); P2P − C1 de la comunidad "
              "= ahorro del mes de foro_e2 (3·10⁻⁴ relativo); inyección, importación, intercambio y B del horizonte = e1/PC")
    for r in d.itertuples():
        base = f"n7__E0__{r.mes}__{r.institucion}__"
        for col, u in (("inyeccion_kWh", "kWh"), ("importacion_kWh", "kWh"), ("vendido_dentro_kWh", "kWh"),
                       ("comprado_dentro_kWh", "kWh"), ("demanda_kWh", "kWh"), ("generacion_kWh", "kWh")):
            cifra(base + col, getattr(r, col), u, "almacén agentes")
        cifra(base + "factura_sin_gen_COP", r.factura_sin_gen, "COP", "almacén agentes (techo × demanda)")
        for esc in ("C1", "C4", "P2P"):
            cifra(base + f"B_{esc}_COP", getattr(r, esc), "COP", "almacén escenarios")
            cifra(base + f"factura_{esc}_COP", getattr(r, "factura_" + esc), "COP", "almacén agentes y escenarios")
    return d


# ═══════════════════════════════════════════════════════════════════════════
def main():
    global PC, CD
    t0 = datetime.now()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "logs").mkdir(exist_ok=True)
    say(f"[K-11b] mediciones N; salida {OUT}")
    PC = lee_csv(SAL / "p2p_comunitario_2026-10-02" / "p2p_comunitario_13casos.csv")
    CD = lee_csv(SAL / "cifras_datos_2026-09-28" / "cifras.csv", dtype={"valor": str}).set_index("clave")["valor"]
    tablas = {
        "n1_ganancia_aporte_E0.csv": n1(PC),
        "n2_semana_instituciones.csv": n2(),
        "n3_kwh_cargo.csv": n3(),
        "n4_banda_mensual_E0.csv": n4(),
        "n6_metodos_precio.csv": n6(),
        "n7_mes_E0.csv": n7(),
    }
    for nom, d in tablas.items():
        d.to_csv(OUT / nom, index=False, encoding="utf-8", float_format="%.10g", lineterminator="\n")
    c = pd.DataFrame(CIFRAS)
    exige(not c.clave.duplicated().any(), "claves repetidas")
    c.to_csv(OUT / "cifras.csv", index=False, encoding="utf-8", lineterminator="\n")
    guion = Path(__file__).resolve()
    pd.DataFrame([dict(ruta=guion.relative_to(RAIZ).as_posix(), bytes=guion.stat().st_size, sha256=sha256(guion))]) \
        .to_csv(OUT / "GUIONES.csv", index=False, lineterminator="\n")
    leidos = sorted(set(LEIDOS))
    (OUT / "procedencia.txt").write_text(
        f"Mediciones N de CANON §14.39, rehechas (K-11b), {t0:%Y-%m-%d %H:%M}\n"
        f"Guion: {guion.relative_to(RAIZ).as_posix()} (sha256 {sha256(guion)})\n"
        f"Python {platform.python_version()}, numpy {np.__version__}, pandas {pd.__version__}\n"
        f"compuertas: {len(COMPUERTAS)}\ncifras: {len(c)}\n"
        f"Artefactos leídos con huella ({len(leidos)}):\n" + "".join(f"  - {x}\n" for x in leidos)
        + "Compuertas:\n" + "".join(f"  - {x}\n" for x in COMPUERTAS), encoding="utf-8")
    say(f"[K-11b] {len(COMPUERTAS)} compuertas, {len(c)} cifras, {len(leidos)} artefactos con huella, "
        f"{(datetime.now() - t0).total_seconds():.0f} s")
    (OUT / "logs" / "mediciones_n.log").write_text("\n".join(LOG) + "\n", encoding="utf-8")
    # huellas propuestas, con la ruta relativa a SALIDAS_SERVIDOR/ que tendrá la carpeta al registrarla
    filas = []
    for p in sorted(OUT.rglob("*")):
        if p.is_file() and p.name != "HUELLAS_propuestas.csv":
            filas.append(dict(grupo="e1/NV", ruta=f"{CARPETA_DESTINO}/{p.relative_to(OUT).as_posix()}",
                              bytes=p.stat().st_size, sha256=sha256(p)))
    pd.DataFrame(filas).to_csv(OUT / "HUELLAS_propuestas.csv", index=False, lineterminator="\n")


if __name__ == "__main__":
    try:
        main()
    except MedicionError as ex:
        print(f"[K-11b] DETENIDO: {ex}")
        sys.exit(2)
