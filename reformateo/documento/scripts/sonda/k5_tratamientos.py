"""K-5: la direccion del sesgo del tratamiento de los datos faltantes.

Actividades 1.2 y 3.2. Decision K-5 del autor «Medirlo antes» (14-dic-2026).
Diseno: `Documentos/Tesis_entrega/revision_2026-12-14/tratamientos/k5_diseno.md`
(§2 tratamientos, §3 metrica y criterio, fijados ANTES de correr) y
`s2_chacon_diseno.md` §5.1.

QUE HACE. Reconstruye las series D y G del cargador (`data/preprocessing.py`)
por piezas, con las funciones del propio cargador, y cambia UN grupo de datos
faltantes a la vez; evalua cada serie en el punto base con el evaluador del
GSA (`gsa_directo.evaluador._evalua_todo`, el camino de M14) en los 13 casos.
No toca `data/`, `core/`, `scenarios/` ni `gsa_directo/`.

  T0   el canon (CONTROL 1: igual al bit a `evaluador.carga_mte`;
       CONTROL 2: el punto base de cada caso igual al peso a `punto_base.csv`
       de TE, §14.32)
  A1   866 horas incompletas: la media por n/30 (cota baja)            [cota]
  A2   866 incompletas: media de las horas completas de la misma
       institucion, hora del dia y mes (criterio de H-18)
  B1   341 horas sin lectura de los netos: la cascada de los brutos
       (interpolar <= 3 h, arrastrar <= 24 h, resto 0) sobre la demanda bruta
  B2   341 sin lectura: mediana de la misma hora, mismo tipo de dia, +-7 dias
  B3   341 sin lectura: la institucion no participa (D = G = 0)       [cota]
  C1   horas sin dato del inversor dentro de su periodo de registro: mediana
       de la misma hora, mismo tipo de dia, +-7 dias (tambien en los
       inversores de la generacion devuelta de los netos)
  D1   Udenar: k = 1,177 (pendiente por minimos cuadrados, CANON l. 5363)
  D2-  Udenar: k·(1 - 0,0478);  D2+  k·(1 + 0,0478) (error diario maximo)
  D3a  Udenar: k = 1 (referencia sin escalar)                         [cota]
  D3b  Udenar: sin reconstruccion (horas reconstruidas a 0)           [cota]
  Tmin, Tmax por caso: la combinacion de alternativas DEFENDIBLES (A2, B1, B2,
       C1, D1, D2-, D2+; una por grupo, o T0) que mas baja y mas sube P2P - C4.

UMBRAL, fijado antes: un cambio menor de 0,01 MCOP es nulo. Las cotas (A1, B3,
D3a, D3b) no cuentan para confirmar ni refutar.

NADA SE IMPUTA EN SILENCIO. Una evaluacion que falla queda en el CSV con su
motivo y su traza (k5_fallos.txt) y el codigo de salida es 3. Un control en
rojo sale con 1 y ninguna cifra vale.

    python -u reformateo/documento/scripts/sonda/k5_tratamientos.py \\
        --salida-dir SALIDAS_SERVIDOR/chacon_2026-12/k5 --procesos 8 \\
        [--solo-tabla] [--casos E0,E4] [--tratamientos T0,B1] \\
        [--almacen-e0 SALIDAS_SERVIDOR/matriz_reposo/E0/almacen] [--via-b]

Escribe solo en --salida-dir: tabla_sin_simular.csv, k5_tratamientos.csv,
veredicto.txt, procedencia.txt, k5_fallos.txt, cache/ (la carga del canon) y,
con --via-b, via_b/<caso>_<trat>_<esquina>/ y via_b.csv.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import platform
import subprocess
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[4]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

import numpy as np                                            # noqa: E402
import pandas as pd                                           # noqa: E402

UMBRAL_COP = 0.01e6
K_PENDIENTE = 1.177
ERROR_DIARIO = 0.0478
CASOS = ("E0", "E1", "E2", "E3", "E4", "E5", "P1", "P2", "K1", "I1", "N1",
         "CV2", "SINU")
CASOS_VIA_B = ("E0", "E3", "E4", "I1", "SINU")
CON_CORTE = ("E3", "E4", "I1")
GRUPOS = {"A": ("A1", "A2"), "B": ("B1", "B2", "B3"), "C": ("C1",),
          "D": ("D1", "D2-", "D2+", "D3a", "D3b")}
TRATAMIENTOS = ("T0",) + tuple(t for g in GRUPOS.values() for t in g)
COTAS = ("A1", "B3", "D3a", "D3b")
DEFENDIBLES = {"A": ("A2",), "B": ("B1", "B2"), "C": ("C1",),
               "D": ("D1", "D2-", "D2+")}
REF = RAIZ / "SALIDAS_SERVIDOR" / "tarifa_extrema_2026-10-06" / "base" / "punto_base.csv"
GUIONES = ["reformateo/documento/scripts/sonda/k5_tratamientos.py",
           "data/preprocessing.py", "data/xm_data_loader.py",
           "gsa_directo/evaluador.py", "gsa_directo/comun.py",
           "gsa_directo/tarifa_extrema.py"]
_EST = {}


# ── lectura cruda, una vez por carpeta ─────────────────────────────────────
def _cuenta_medidor(folder: Path, col: str, idx) -> pd.Series:
    """Muestras por hora despues del guardia, con la misma lectura que
    `_read_single_meter` (tramos fundidos por la media, guardia, horizonte)."""
    from data import preprocessing as P
    parts = []
    for path in sorted(folder.rglob("*.csv")):
        s = P._read_one(path, col)
        if s is not None and len(s) > 0:
            parts.append(s)
    if not parts:
        return pd.Series(0, index=idx)
    comb = pd.concat(parts, axis=1).mean(axis=1)
    marca = P._guardia_fisico(folder, verbose=False)
    if marca is not None:
        fuera = marca.reindex(comb.index).fillna(False)
        comb = comb[~fuera.values]
    t0, t1 = idx[0], idx[-1] + (idx[1] - idx[0])
    comb = comb.loc[t0:t1]
    return comb.resample("1h").count().reindex(idx).fillna(0).astype(int)


class Crudo:
    """Las piezas del cargador, leidas una vez."""

    def __init__(self, root: Path):
        from data import preprocessing as P
        self.P = P
        self.root = Path(root)
        self.idx = pd.date_range(P.T_START, P.T_END, freq="1h", inclusive="left")
        self.ag = {}
        for agent in P.AGENTS:
            a = dict(kind="gross", D=pd.Series(np.nan, index=self.idx),
                     cnt=pd.Series(0, index=self.idx), g=None, ref=None,
                     recon=[])
            adir = P._find_subdir(self.root, agent)
            if adir is None:
                raise FileNotFoundError(f"{agent}: carpeta no encontrada en {root}")
            cfg = P.DEMAND_METER_CONFIG[agent]
            a["kind"] = cfg.get("kind", "gross")
            mroot = P._find_subdir(adir, P.METER_FOLDER[agent])
            mdir = P._find_subdir(mroot, cfg["subfolder"]) if mroot else None
            if mdir is None:
                raise FileNotFoundError(f"{agent}: medidor {cfg['subfolder']}")
            a["D"] = P._read_single_meter(mdir, P.COL_DEMAND, self.idx,
                                          divide_by=1.0, guardia=True,
                                          etiqueta=agent)
            a["cnt"] = _cuenta_medidor(mdir, P.COL_DEMAND, self.idx)
            ok = (a["cnt"] == 0).values == a["D"].isna().values
            if not ok.all():
                raise ValueError(f"{agent}: las horas sin muestra no casan con "
                                 f"el cargador ({int((~ok).sum())} horas)")
            iroot = P._find_subdir(adir, P.INVERTER_FOLDER[agent])
            des = P.EMS_INVERTER_CONFIG.get(agent)
            ddir = P._find_subdir(iroot, des) if (iroot and des) else None
            if ddir is None:
                raise FileNotFoundError(f"{agent}: inversor {des}")
            a["g"] = P._read_single_inverter(ddir, self.idx)
            refn = P.EMS_INVERTER_BACKFILL_CONFIG.get(agent)
            if refn:
                rdir = P._find_subdir(iroot, refn)
                a["ref"] = P._read_single_inverter(rdir, self.idx)
            if a["kind"] in ("net", "net_partial"):
                for sub in P.RECONSTRUCTION_INVERTERS_CONFIG.get(agent, []):
                    sdir = P._find_subdir(iroot, sub)
                    if sdir is not None:
                        a["recon"].append(P._read_single_inverter(sdir, self.idx))
            self.ag[agent] = a


# ── rellenos ───────────────────────────────────────────────────────────────
def perfil_completas(s: pd.Series, completas: pd.Series) -> pd.Series:
    """Media de las horas completas de la misma hora del dia y mes."""
    df = pd.DataFrame({"v": s.where(completas)}, index=s.index)
    clave = [s.index.hour, s.index.month]
    m = df.groupby(clave)["v"].transform("mean")
    return m


def perfil_vecinos(s: pd.Series, objetivo: pd.Series, dias: int = 7) -> pd.Series:
    """Para las horas de `objetivo`: mediana de la misma hora del dia, mismo
    tipo de dia (laboral o fin de semana), en los +-`dias` dias, sin el
    propio; NaN si no hay ninguna."""
    fuera = pd.Series(np.nan, index=s.index)
    fechas = s.index.normalize()
    finde = s.index.dayofweek >= 5
    hora = s.index.hour
    tabla = pd.DataFrame({"v": s.values, "f": fechas, "h": hora, "w": finde})
    piv = tabla.pivot_table(index="f", columns="h", values="v", aggfunc="first")
    tipo = pd.Series(piv.index.dayofweek >= 5, index=piv.index)
    for t in s.index[objetivo.values]:
        f, h = t.normalize(), t.hour
        lo, hi = f - pd.Timedelta(days=dias), f + pd.Timedelta(days=dias)
        sel = (piv.index >= lo) & (piv.index <= hi) & (piv.index != f) & \
              (tipo.values == (t.dayofweek >= 5))
        if h in piv.columns:
            v = piv.loc[sel, h].dropna()
            if len(v):
                fuera[t] = float(v.median())
    return fuera


def cascada(s: pd.Series) -> pd.Series:
    from data.xm_data_loader import _clean
    return _clean(s, "k5")


def periodo(s: pd.Series) -> pd.Series:
    """Las horas dentro del periodo de registro (de la primera a la ultima
    lectura): un hueco ahi es un dato que falta; fuera, el equipo no estaba."""
    v = s.notna()
    if not v.any():
        return pd.Series(False, index=s.index)
    i0, i1 = np.argmax(v.values), len(v) - 1 - np.argmax(v.values[::-1])
    m = np.zeros(len(v), dtype=bool)
    m[i0:i1 + 1] = True
    return pd.Series(m, index=s.index)


# ── una serie por tratamiento ──────────────────────────────────────────────
def construye(cr: Crudo, trat: str | dict) -> tuple:
    """(D, G, idx_tz, marcas) del tratamiento. `trat` es un codigo o un
    diccionario {grupo: codigo} (combinacion, para Tmin y Tmax). `marcas`
    cuenta las horas-institucion tocadas por grupo."""
    P = cr.P
    sel = ({g: trat for g in GRUPOS if trat in GRUPOS[g]} if isinstance(trat, str)
           else dict(trat))
    sel = {g: v for g, v in sel.items() if v and v != "T0"}
    marcas = {}
    D_list, G_list = [], []
    for agent in P.AGENTS:
        a = cr.ag[agent]
        D_raw = a["D"].copy()
        cnt = a["cnt"]
        inc = (cnt > 0) & (cnt < 30)
        if sel.get("A") == "A1":
            D_raw[inc] = D_raw[inc] * cnt[inc] / 30.0
        elif sel.get("A") == "A2":
            pc = perfil_completas(a["D"], cnt == 30)
            D_raw[inc] = pc[inc].where(pc[inc].notna(), D_raw[inc])
        marcas.setdefault("A_incompletas", 0)
        marcas["A_incompletas"] += int(inc.sum())
        # generacion EMS, como _read_ems_generation, con el k del tratamiento
        g = a["g"]
        falta = g.isna()
        ref = a["ref"]
        G_ems = None
        if ref is not None and falta.any() and sel.get("D") != "D3b":
            solape = g.notna() & ref.notna()
            e_ref = float(ref[solape].sum())
            if int(solape.sum()) >= 24 and e_ref > 0.0:
                k = float(g[solape].sum()) / e_ref
                kk = {None: k, "D1": K_PENDIENTE, "D2-": k * (1 - ERROR_DIARIO),
                      "D2+": k * (1 + ERROR_DIARIO), "D3a": 1.0}[sel.get("D")]
                out = g.copy()
                out[falta] = kk * ref[falta]
                marcas["D_reconstruidas"] = int((falta & ref.notna()).sum())
                marcas["D_k"] = kk
                G_ems = out
        if G_ems is None:
            G_ems = g.copy()
        if sel.get("C") == "C1":
            cand = G_ems.isna() & periodo(G_ems)
            pv = perfil_vecinos(G_ems, cand)
            G_ems[cand] = pv[cand]
            marcas["C_ems"] = marcas.get("C_ems", 0) + int(cand.sum())
            marcas["C_ems_diurnas"] = marcas.get("C_ems_diurnas", 0) + int(
                (cand & (G_ems.index.hour >= 6) & (G_ems.index.hour < 18)).sum())
        G_ems = G_ems.fillna(0.0)
        if a["kind"] in ("net", "net_partial"):
            acc = pd.Series(0.0, index=cr.idx)
            for s in a["recon"]:
                s2 = s.copy()
                if sel.get("C") == "C1":
                    cand = s2.isna() & periodo(s2)
                    s2[cand] = perfil_vecinos(s2, cand)[cand]
                    marcas["C_devuelta"] = marcas.get("C_devuelta", 0) + int(cand.sum())
                acc = acc + s2.fillna(0.0)
            G_recon = acc.fillna(0.0)
            sin = D_raw.isna()
            marcas["B_sin_lectura"] = marcas.get("B_sin_lectura", 0) + int(sin.sum())
            if sel.get("B") == "B1":
                bruta = (D_raw + G_recon).clip(lower=0.0)
                D_recon = cascada(bruta)
            elif sel.get("B") == "B2":
                bruta = (D_raw + G_recon).clip(lower=0.0)
                pv = perfil_vecinos(bruta, sin)
                bruta[sin] = pv[sin]
                D_recon = bruta.fillna(0.0)
            else:
                D_recon = (D_raw.fillna(0.0) + G_recon).clip(lower=0.0)
            if sel.get("B") == "B3":
                D_recon[sin] = 0.0
                G_ems[sin] = 0.0
        else:
            D_recon = D_raw.clip(lower=0.0)
        D = cascada(D_recon)
        G = cascada(G_ems)
        D_list.append(D.values)
        G_list.append(G.values)
    D_arr = np.array(D_list, dtype=float)
    G_arr = np.array(G_list, dtype=float)
    if (D_arr < 0).any() or (G_arr < 0).any() or not (
            np.isfinite(D_arr).all() and np.isfinite(G_arr).all()):
        raise ValueError(f"{trat}: serie negativa o no finita")
    idx_tz = cr.idx.tz_localize("America/Bogota", nonexistent="shift_forward",
                                ambiguous="infer")
    return D_arr, G_arr, idx_tz, marcas


# ── la evaluacion ──────────────────────────────────────────────────────────
def _inicia(series):
    from gsa_directo import evaluador, comun
    evaluador.inicia_proceso()
    comun.salida_utf8()
    _EST["series"] = series


def _tarea(args):
    caso, nombre = args
    from gsa_directo import evaluador, comun
    t0 = time.time()
    try:
        D, G, idx = _EST["series"][nombre]
        with evaluador._silencio(True):
            ins = evaluador.prepara_caso(caso, (D, G, idx))
            out, _cr, _n = evaluador._evalua_todo(ins, comun.PUNTO_BASE, 1.0,
                                                  None, 1.0)
    except Exception as exc:                                  # noqa: BLE001
        return caso, nombre, None, time.time() - t0, \
            f"{type(exc).__name__}: {exc}", traceback.format_exc()
    return caso, nombre, {k: float(x) for k, x in out.items()}, \
        time.time() - t0, "", ""


def _git(*a) -> str:
    try:
        return subprocess.run(["git", *a], cwd=RAIZ, capture_output=True,
                              text=True, timeout=60).stdout.strip()
    except Exception as exc:                                  # noqa: BLE001
        return f"(git: {exc})"


def mercado_e0(almacen: Path | None, idx) -> np.ndarray | None:
    if almacen is None or not Path(almacen).is_dir():
        return None
    from core.almacen import lee
    h = lee(almacen, "m1", "horas")
    ok = h["resuelta"].fillna(False).astype(bool).values
    reg = h["regimen"].astype(str).values
    m = ok & ~np.isin(reg, ["sin_mercado", "sin_ganancia", "nan", ""])
    fechas = pd.to_datetime(h["fecha"]).dt.strftime("%Y-%m-%d %H:%M").values
    llave = set(fechas[m])
    return np.array([t.strftime("%Y-%m-%d %H:%M") in llave for t in idx])


def tabla_sin_simular(series, marcas, merc) -> list:
    D0, G0, _ = series["T0"]
    filas = []
    exc0 = np.maximum(G0 - D0, 0.0)
    for t, (D, G, _i) in series.items():
        if t == "T0":
            continue
        toc = (np.abs(D - D0) > 1e-12) | (np.abs(G - G0) > 1e-12)
        horas = toc.any(axis=0)
        filas.append(dict(
            tratamiento=t,
            horas_institucion_tocadas=int(toc.sum()),
            horas_tocadas=int(horas.sum()),
            horas_tocadas_con_generacion=int((toc & (G0 > 0)).any(axis=0).sum()),
            horas_tocadas_con_mercado_E0=(int((horas & merc).sum())
                                          if merc is not None else ""),
            delta_demanda_kWh=float((D - D0).sum()),
            delta_generacion_kWh=float((G - G0).sum()),
            delta_excedente_kWh=float((np.maximum(G - D, 0.0) - exc0).sum()),
            marcas=json.dumps(marcas.get(t, {}))))
    return filas


def via_b_hijo(argv) -> int:
    """Corre main_simulation.py con la serie de un .npz en lugar del
    cargador (B1 de k5_diseno §1.3): sustituye MTEDataLoader.load en memoria."""
    npz, resto = argv[0], argv[1:]
    with np.load(npz, allow_pickle=False) as z:
        D, G = np.array(z["D"]), np.array(z["G"])
        idx = pd.DatetimeIndex(z["idx"].astype("datetime64[ns]")).tz_localize(
            str(z["tz"]))
    import data.xm_data_loader as xdl

    def load(self, verbose=True, paso=1.0):
        if paso != 1.0:
            raise ValueError("K-5 via B solo con paso 1 h")
        return D.copy(), G.copy(), idx
    xdl.MTEDataLoader.load = load
    import runpy
    os.chdir(RAIZ)
    sys.argv = ["main_simulation.py"] + resto
    try:
        runpy.run_path(str(RAIZ / "main_simulation.py"), run_name="__main__")
    except SystemExit as e:
        return int(e.code or 0)
    return 0


def corre_via_b(series_tr, salida: Path, casos) -> list:
    from gsa_directo import comun
    import shlex
    filas = []
    base = ["--data", "real", "--full", "--include-c5", "--no-regulado",
            "--metodo", "reposo", "--modo-presupuesto", "sigma",
            "--regla-precio", "uniforme", "--despacho-vendedores", "piso",
            "--analisis-ligero"]
    for caso in casos:
        for trat, (D, G, idx) in series_tr(caso).items():
            npz = salida / "via_b" / f"serie_{caso}_{trat}.npz"
            npz.parent.mkdir(parents=True, exist_ok=True)
            np.savez(npz, D=D, G=G, idx=idx.tz_localize(None).to_numpy(
                dtype="datetime64[ns]"), tz=np.asarray(str(idx.tz), dtype="U64"))
            esquinas = [("ninguno", []), ("solo1", [])]
            if caso in CON_CORTE:
                esquinas.append(("solo1_iterado", ["--corte-piso", "iterado"]))
            for nombre, extra in esquinas:
                esq = "solo1" if nombre.startswith("solo1") else nombre
                d = salida / "via_b" / f"{caso}_{trat}_{nombre}"
                orden = [sys.executable, "-u", "-W", "ignore", str(Path(__file__)),
                         "--hijo-via-b", str(npz)] + base + [
                    "--esquina", esq, *extra, "--almacen", str(d / "almacen"),
                    *shlex.split(comun.CASOS[caso]), "--out-dir", str(d)]
                t0 = time.time()
                d.mkdir(parents=True, exist_ok=True)
                with open(d / "corrida.log", "w", encoding="utf-8") as fh:
                    fh.write(" ".join(orden) + "\n")
                    fh.flush()
                    cod = subprocess.run(orden, cwd=RAIZ, stdout=fh,
                                         stderr=subprocess.STDOUT).returncode
                fila = dict(caso=caso, tratamiento=trat, esquina=nombre,
                            codigo=cod, seg=round(time.time() - t0, 1))
                libro = d / "outputs" / "resultados_comparacion.xlsx"
                try:
                    r = pd.read_excel(libro, "Resumen").set_index(
                        "Escenario")["Ganancia_neta_COP"]
                    fila.update(P2P=float(r["P2P"]), C4=float(r["C4"]),
                                C1=float(r["C1"]),
                                S_menos_C4=float(r["P2P"]) - float(r["C4"]))
                except Exception as exc:                      # noqa: BLE001
                    fila["motivo"] = f"{type(exc).__name__}: {exc}"
                print(f"  via B {caso} {trat} {nombre}: codigo {cod}, "
                      f"{fila['seg']:.0f} s"
                      + (f", S - C4 = {fila['S_menos_C4'] / 1e6:.3f} MCOP"
                         if "S_menos_C4" in fila else f", {fila.get('motivo')}"),
                      flush=True)
                filas.append(fila)
    return filas


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "--hijo-via-b":
        return via_b_hijo(argv[1:])
    from gsa_directo import comun
    comun.salida_utf8()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--salida-dir", required=True)
    ap.add_argument("--procesos", type=int, default=8)
    ap.add_argument("--casos", default=",".join(CASOS))
    ap.add_argument("--tratamientos", default=",".join(TRATAMIENTOS))
    ap.add_argument("--referencia", default=str(REF))
    ap.add_argument("--almacen-e0", default=None)
    ap.add_argument("--solo-tabla", action="store_true")
    ap.add_argument("--via-b", action="store_true")
    ap.add_argument("--sin-envolvente", action="store_true",
                    help="no evalua Tmin y Tmax (humos)")
    args = ap.parse_args(argv)
    sal = Path(args.salida_dir).resolve()
    ref_p = Path(args.referencia).resolve()
    alm_e0 = Path(args.almacen_e0).resolve() if args.almacen_e0 else None
    casos = [c.strip() for c in args.casos.split(",") if c.strip()]
    trats = [t.strip() for t in args.tratamientos.split(",") if t.strip()]
    if "T0" not in trats:
        trats = ["T0"] + trats
    malos = [t for t in trats if t not in TRATAMIENTOS]
    if malos:
        ap.error(f"tratamientos desconocidos: {malos}")
    sal.mkdir(parents=True, exist_ok=True)
    t_ini = time.time()
    from gsa_directo import evaluador
    from gsa_directo.tarifa_extrema import compara_referencia, lee_referencia
    mte = comun.mte_root_defecto()
    print(f"K-5: MTE_ROOT {mte}; huella {comun.huella_datos(mte)}", flush=True)
    t0 = time.time()
    canon = evaluador.carga_mte(None, sal / "cache")
    print(f"  carga del canon: {time.time() - t0:.0f} s", flush=True)
    t0 = time.time()
    cr = Crudo(Path(mte))
    print(f"  lectura cruda por piezas: {time.time() - t0:.0f} s", flush=True)
    inc_tot = sum(int(((a['cnt'] > 0) & (a['cnt'] < 30)).sum())
                  for a in cr.ag.values())
    print(f"  horas-institucion incompletas segun la cuenta: {inc_tot} "
          f"(cifras.csv: 866)", flush=True)
    series, marcas = {}, {}
    t0 = time.time()
    for t in trats:
        D, G, idx, m = construye(cr, t)
        series[t] = (D, G, idx)
        marcas[t] = m
    print(f"  {len(series)} series en {time.time() - t0:.0f} s", flush=True)
    # CONTROL 1
    D0, G0, idx0 = series["T0"]
    c1 = (np.array_equal(D0, np.asarray(canon[0], float))
          and np.array_equal(G0, np.asarray(canon[1], float))
          and idx0.equals(canon[2]))
    if not c1:
        dD = float(np.nanmax(np.abs(D0 - canon[0])))
        dG = float(np.nanmax(np.abs(G0 - canon[1])))
        print(f"  CONTROL 1 EN ROJO: T0 por piezas no es la carga del canon "
              f"(max |dD| {dD:.3g}, max |dG| {dG:.3g}, idx igual "
              f"{idx0.equals(canon[2])}). Ninguna cifra vale.", flush=True)
        return 1
    print("  CONTROL 1: T0 por piezas == carga del canon, al bit", flush=True)
    merc = mercado_e0(alm_e0, cr.idx)
    filas_t = tabla_sin_simular(series, marcas, merc)
    with open(sal / "tabla_sin_simular.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(filas_t[0]) if filas_t else ["tratamiento"])
        w.writeheader()
        w.writerows(filas_t)
    print("  tabla sin simular:", flush=True)
    for f in filas_t:
        print(f"    {f['tratamiento']:<4s} horas {f['horas_tocadas']:5d} (con G "
              f"{f['horas_tocadas_con_generacion']}, con mercado E0 "
              f"{f['horas_tocadas_con_mercado_E0']}) dD {f['delta_demanda_kWh']:10.1f} "
              f"dG {f['delta_generacion_kWh']:10.1f} dExc "
              f"{f['delta_excedente_kWh']:10.1f} kWh", flush=True)
    if merc is None:
        print("  (sin --almacen-e0: la columna de horas con mercado de E0 va "
              "vacia)", flush=True)
    if args.solo_tabla:
        escribe_procedencia(sal, args, ref_p, 0, 0, "solo tabla", time.time() - t_ini)
        return 0

    trabajos = [(c, t) for c in casos for t in trats]
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=args.procesos, initializer=_inicia,
                             initargs=(series,)) as ex:
        res = list(ex.map(_tarea, trabajos))
    print(f"  {len(trabajos)} evaluaciones en {time.time() - t0:.0f} s", flush=True)
    por = {(c, t): (o, s, m, tr) for c, t, o, s, m, tr in res}
    # CONTROL 2
    ref = lee_referencia(ref_p)
    rojo = False
    for c in casos:
        o, _s, m, _tr = por[(c, "T0")]
        if o is None:
            print(f"  CONTROL 2 {c}: FALLA {m}", flush=True)
            rojo = True
            continue
        malas = compara_referencia(o, ref[c])
        print(f"  CONTROL 2 {c:<5}: " + ("al peso" if not malas else
                                        f"DIFIERE en {len(malas)}"), flush=True)
        for col, r, v, d, tl in malas[:10]:
            print(f"      {col}: ref {r!r} evaluado {v!r} |dif| {d:.3g}", flush=True)
        rojo |= bool(malas)

    # Tmin y Tmax por caso
    env = {}
    if not args.sin_envolvente and not rojo:
        combos = {}
        for c in casos:
            base = por[(c, "T0")][0]
            if base is None:
                continue
            for lado in ("min", "max"):
                elec = {}
                for g, alts in DEFENDIBLES.items():
                    mejor, valor = "T0", 0.0
                    for a in alts:
                        o = por.get((c, a), (None,))[0]
                        if o is None:
                            continue
                        d = o["P2P_menos_C4"] - base["P2P_menos_C4"]
                        if (lado == "min" and d < valor) or (lado == "max" and d > valor):
                            mejor, valor = a, d
                    elec[g] = mejor
                combos[(c, lado)] = elec
        sers = {}
        for (c, lado), elec in combos.items():
            D, G, idx, _m = construye(cr, elec)
            sers[f"T{lado}_{c}"] = (D, G, idx)
            env[(c, lado)] = elec
        with ProcessPoolExecutor(max_workers=args.procesos, initializer=_inicia,
                                 initargs=(sers,)) as ex:
            r2 = list(ex.map(_tarea, [(k.split("_", 1)[1], k) for k in sers]))
        for c, t, o, s, m, tr in r2:
            lado = t.split("_")[0]
            por[(c, lado)] = (o, s, m, tr)
            trats_env = lado
        print(f"  envolvente: {len(r2)} evaluaciones", flush=True)

    # CSV, fallos y veredicto
    filas, fallos = [], []
    for c in casos:
        base = por[(c, "T0")][0]
        for t in trats + (["Tmin", "Tmax"] if env else []):
            key = (c, t if t in trats else t)
            o, s, m, tr = por.get((c, t), (None, 0, "no evaluado", ""))
            fila = dict(caso=c, tratamiento=t, seg=round(s, 2), motivo=m,
                        combinacion=(json.dumps(env.get((c, t[1:])))
                                     if t in ("Tmin", "Tmax") else ""))
            if o is None:
                fallos.append((c, t, m, tr))
                filas.append(fila)
                continue
            for b in ("P2P_menos_C4", "P2P_menos_C1"):
                fila[b] = o[b]
                if base is not None:
                    fila[f"cambio_{b}"] = o[b] - base[b]
                    fila[f"cambio_pct_brecha_{b}"] = (
                        100 * (o[b] - base[b]) / base[b] if base[b] else float("nan"))
            fila["energia"] = o["energia"]
            fila["n_horas_mercado"] = o["n_horas_mercado"]
            if base is not None:
                fila["cambio_energia"] = o["energia"] - base["energia"]
            for k, v in o.items():
                if "__" in k and k.split("__")[0] in ("P2P_menos_C4", "P2P_menos_C1"):
                    fila[f"signo_{k}"] = int(np.sign(v))
            filas.append(fila)
    campos = []
    for f in filas:
        campos += [k for k in f if k not in campos]
    with open(sal / "k5_tratamientos.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=campos)
        w.writeheader()
        w.writerows(filas)
    with open(sal / "k5_fallos.txt", "w", encoding="utf-8") as fh:
        fh.write(f"{len(fallos)} evaluaciones fallidas\n")
        for c, t, m, tr in fallos:
            fh.write(f"\n== {c} {t}: {m}\n{tr}\n")
    txt = veredicto(filas, casos, trats, rojo)
    (sal / "veredicto.txt").write_text(txt, encoding="utf-8")
    print(txt, flush=True)

    if args.via_b and not rojo:
        def series_tr(caso):
            out = {"T0": series["T0"]}
            for lado in ("min", "max"):
                if (caso, lado) in env:
                    D, G, idx, _m = construye(cr, env[(caso, lado)])
                    out[f"T{lado}"] = (D, G, idx)
            return out
        fb = corre_via_b(series_tr, sal, [c for c in CASOS_VIA_B if c in casos])
        campos = []
        for f in fb:
            campos += [k for k in f if k not in campos]
        with open(sal / "via_b.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=campos)
            w.writeheader()
            w.writerows(fb)
    escribe_procedencia(sal, args, ref_p, len(trabajos), len(fallos),
                        "ROJO" if rojo else "al peso", time.time() - t_ini)
    if rojo:
        print("K-5: CONTROL EN ROJO; ninguna cifra vale", flush=True)
        return 1
    print("K-5 TERMINADA" + (f"; {len(fallos)} fallidas" if fallos else ""),
          flush=True)
    return 3 if fallos else 0


def veredicto(filas, casos, trats, rojo) -> str:
    L = ["K-5 · veredicto con el criterio fijado antes (k5_diseno §3)",
         f"umbral: {UMBRAL_COP / 1e6:g} MCOP; las cotas {', '.join(COTAS)} no "
         f"cuentan", f"CONTROL 2: {'ROJO' if rojo else 'al peso'}", ""]
    d = {(f["caso"], f["tratamiento"]): f for f in filas}
    defend = [t for g in DEFENDIBLES.values() for t in g if t in trats]
    baja, sube_e, baja_e, cambios_signo = [], 0, 0, []
    for c in casos:
        for t in defend:
            f = d.get((c, t))
            if not f or f.get("motivo"):
                continue
            for b in ("P2P_menos_C4", "P2P_menos_C1"):
                ch = f.get(f"cambio_{b}")
                if ch is not None and ch < -UMBRAL_COP:
                    baja.append((c, t, b, ch))
                base = d[(c, "T0")].get(b)
                if base is not None and np.sign(f[b]) != np.sign(base):
                    cambios_signo.append((c, t, b, base, f[b]))
            ce = f.get("cambio_energia", 0.0)
            sube_e += ce > 0
            baja_e += ce < 0
    L.append(f"Afirmacion 1 (el tratamiento hace el mercado mas pequeno): de las "
             f"evaluaciones defendibles, {sube_e} dan mas energia transada que T0 y "
             f"{baja_e} menos -> "
             + ("CONFIRMADA" if baja_e == 0 and sube_e > 0 else
                "REFUTADA" if sube_e == 0 and baja_e > 0 else "MIXTA"))
    L.append(f"Afirmacion 2 (el sesgo va en contra de la ventaja): "
             + ("CONFIRMADA: ninguna alternativa defendible baja una brecha mas "
                "que el umbral" if not baja else
                f"REFUTADA en {len(baja)} casos-tratamiento-brecha:"))
    for c, t, b, ch in baja[:40]:
        L.append(f"    {c} {t} {b}: {ch / 1e6:+.3f} MCOP")
    L.append(f"Cambios de signo de una brecha de comunidad: {len(cambios_signo)}")
    for c, t, b, x0, x in cambios_signo[:20]:
        L.append(f"    {c} {t} {b}: {x0 / 1e6:.3f} -> {x / 1e6:.3f}")
    maxabs = max((abs(f.get("cambio_P2P_menos_C4", 0.0)) for f in filas
                  if f["tratamiento"] in defend and not f.get("motivo")),
                 default=0.0)
    resultado = ("R2" if baja else "R1" if (baja_e == 0 and sube_e > 0)
                 else "R3")
    if maxabs < UMBRAL_COP:
        resultado = "R3"
    L.append(f"Resultado segun k5_diseno §5: {resultado} (mayor cambio "
             f"defendible de P2P - C4: {maxabs / 1e6:.3f} MCOP)")
    L.append("")
    L.append("Envolvente (P2P - C4, MCOP): caso, T0, Tmin, Tmax")
    for c in casos:
        t0 = d.get((c, "T0"), {}).get("P2P_menos_C4")
        lo = d.get((c, "Tmin"), {}).get("P2P_menos_C4")
        hi = d.get((c, "Tmax"), {}).get("P2P_menos_C4")
        fmt = lambda v: "-" if v is None else f"{v / 1e6:.3f}"   # noqa: E731
        L.append(f"    {c:<5} {fmt(t0)} {fmt(lo)} {fmt(hi)}")
    if "D2-" in trats and "D2+" in trats:
        L.append("")
        L.append("Udenar: cambio de P2P - C4 por punto porcentual del factor k "
                 "((D2+ - D2-)/(2·4,78)), MCOP")
        for c in casos:
            a, b = d.get((c, "D2-"), {}), d.get((c, "D2+"), {})
            if "P2P_menos_C4" in a and "P2P_menos_C4" in b:
                L.append(f"    {c:<5} {(b['P2P_menos_C4'] - a['P2P_menos_C4']) / (2 * 100 * ERROR_DIARIO) / 1e6:+.4f}")
    return "\n".join(L) + "\n"


def escribe_procedencia(sal, args, ref_p, n_eval, n_fallos, control, seg):
    import scipy
    from gsa_directo import comun
    with open(sal / "procedencia.txt", "w", encoding="utf-8", newline="\n") as fh:
        fh.write("K-5: tratamientos de los datos faltantes (k5_diseno.md)\n")
        fh.write(f"orden: {' '.join(sys.argv)}\n")
        fh.write(f"git rev-parse HEAD: {_git('rev-parse', 'HEAD')}\n")
        fh.write("cambios sin commit en los guiones:\n"
                 + (_git("status", "--porcelain", "--", *GUIONES) or "(ninguno)") + "\n")
        for g in GUIONES:
            b = (RAIZ / g).read_bytes()
            fh.write(f"  {g} {len(b)} {hashlib.sha256(b).hexdigest()}\n")
        if ref_p.is_file():
            fh.write(f"referencia: {ref_p} {hashlib.sha256(ref_p.read_bytes()).hexdigest()}\n")
        fh.write(f"python {platform.python_version()}, numpy {np.__version__}, "
                 f"scipy {scipy.__version__}, pandas {pd.__version__}\n")
        fh.write(f"MTE_ROOT {comun.mte_root_defecto()} huella "
                 f"{comun.huella_datos(comun.mte_root_defecto())}\n")
        fh.write(f"host {platform.node()}; procesos {args.procesos}; "
                 f"evaluaciones {n_eval}; fallidas {n_fallos}; control {control}; "
                 f"segundos {seg:.0f}\n")


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    sys.exit(main())
