#!/usr/bin/env python3
"""
ALLOY CHARGE CALCULATOR  -  compositional control for melting & casting
=======================================================================
Tells you how many grams of base metal and of each master alloy to charge
into the furnace to reach a required alloy composition.

  * Base metal + its purity (e.g. 99.99 % Al)
  * Required final composition (type it in, or pick a standard alloy preset)
  * Master alloys: choose your own, or let the program suggest them
  * Optional melt-loss (recovery) factors for volatile / oxidising elements
  * Result for a 1 kg (1000 g) melt, and for any other casting weight
  * Check table (target vs. expected composition) + optional .txt report

Needs only Python 3.7+ (no extra packages).   Run:  python alloy_charge_calculator.py
"""

import re
import datetime

# ----------------------------------------------------------------------------
# DATA
# ----------------------------------------------------------------------------
ELEMENTS = set(
    "H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu "
    "Zn Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Ru Rh Pd Ag Cd In Sn Sb Te I Cs Ba La "
    "Ce Pr Nd Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Th U".split()
)

BASES = {  # key: (name, typical purity of commercial primary ingot, %)
    "1": ("Al", "Aluminium", 99.7),
    "2": ("Cu", "Copper", 99.95),
    "3": ("Mg", "Magnesium", 99.9),
    "4": ("Zn", "Zinc", 99.95),
}

# Nominal master-alloy compositions (wt %, balance = first element).
# (name, melts it is used for, rank [1 = preferred], note)
# NOTE: always check the supplier's certificate - actual compositions vary.
MASTER_DB = [
    # ---- aluminium melts
    ("Al-50Cu", {"Al"}, 1, "copper hardener"),
    ("Al-33Cu", {"Al"}, 2, "copper hardener (lower melting)"),
    ("Al-10Mn", {"Al", "Mg"}, 1, "manganese hardener, dissolves easily"),
    ("Al-20Mn", {"Al", "Mg"}, 2, "manganese hardener"),
    ("Al-20Si", {"Al"}, 1, "silicon hardener"),
    ("Al-10Sr", {"Al"}, 1, "eutectic Si modifier"),
    ("Al-10Ti", {"Al"}, 1, "titanium hardener / grain refiner"),
    ("Al-5Ti", {"Al"}, 2, "titanium hardener"),
    ("Al-5Ti-1B", {"Al"}, 3, "grain refiner (adds Ti + B)"),
    ("Al-4B", {"Al"}, 1, "boron hardener"),
    ("Al-20Ni", {"Al"}, 1, "nickel hardener"),
    ("Al-10Fe", {"Al"}, 1, "iron hardener"),
    ("Al-10Cr", {"Al"}, 1, "chromium hardener"),
    ("Al-5Zr", {"Al"}, 1, "zirconium hardener"),
    ("Al-10Zr", {"Al"}, 2, "zirconium hardener"),
    ("Al-10V", {"Al"}, 1, "vanadium hardener"),
    ("Al-5Be", {"Al"}, 1, "beryllium hardener (toxic - handle with care)"),
    ("Al-2Sc", {"Al"}, 1, "scandium hardener"),
    ("Al-10Co", {"Al"}, 1, "cobalt hardener"),
    ("Al-10Ce", {"Al"}, 1, "cerium hardener"),
    # ---- copper melts
    ("Cu-15P", {"Cu"}, 1, "phosphor copper (deoxidiser / P source)"),
    ("Cu-10P", {"Cu"}, 2, "phosphor copper"),
    ("Cu-10Si", {"Cu"}, 1, "silicon hardener"),
    ("Cu-30Mn", {"Cu"}, 1, "manganese hardener"),
    ("Cu-10Fe", {"Cu"}, 1, "iron hardener"),
    ("Cu-10Cr", {"Cu"}, 1, "chromium hardener"),
    ("Cu-50Zr", {"Cu"}, 1, "zirconium hardener"),
    ("Cu-4Be", {"Cu"}, 1, "beryllium master alloy (toxic - handle with care)"),
    ("Cu-10Mg", {"Cu"}, 1, "magnesium hardener"),
    ("Cu-10Co", {"Cu"}, 1, "cobalt hardener"),
    # ---- magnesium melts
    ("Mg-30Zr", {"Mg"}, 1, "zirconium grain refiner / hardener"),
    ("Mg-25Nd", {"Mg"}, 1, "neodymium hardener"),
    ("Mg-30Gd", {"Mg"}, 1, "gadolinium hardener"),
    ("Mg-30Y", {"Mg"}, 1, "yttrium hardener"),
    ("Mg-20Ca", {"Mg"}, 1, "calcium hardener"),
    ("Mg-20Sr", {"Mg"}, 1, "strontium hardener"),
]

# Elements that are normally charged as (almost) pure metal
PURE_PRACTICAL = {"Mg", "Zn", "Cu", "Si", "Sn", "Ni", "Ag", "Al", "Pb", "Bi"}
PURE_FIRST_CHOICE = {"Mg", "Zn", "Sn", "Ag", "Pb", "Bi", "Al", "Cu"}
PURE_PURITY = {"Mg": 99.9, "Zn": 99.9, "Cu": 99.9, "Si": 98.5, "Sn": 99.9,
               "Ni": 99.5, "Ag": 99.9, "Al": 99.7, "Pb": 99.9, "Bi": 99.9}

# Typical recoveries (%) - indicative only, adjust to your furnace practice
RECOVERY = {
    "Al": {"Mg": 95, "Zn": 95, "Sr": 90, "Li": 85, "Ca": 85, "Be": 90},
    "Cu": {"Zn": 95, "P": 80, "Mg": 70, "Al": 95, "Si": 90, "Zr": 80, "Cr": 85, "Be": 90},
    "Mg": {"Zn": 98, "Al": 98, "Mn": 85, "Zr": 60, "Ca": 90},
    "Zn": {"Mg": 90, "Al": 98},
}

PRESETS = {
    "Al": {
        "A356 (Al-7Si-0.35Mg)": {"Si": 7.0, "Mg": 0.35, "Ti": 0.1},
        "A413 / LM6 (Al-12Si)": {"Si": 12.0},
        "A319 (Al-6Si-3.5Cu)": {"Si": 6.0, "Cu": 3.5},
        "2024": {"Cu": 4.4, "Mg": 1.5, "Mn": 0.6},
        "5083": {"Mg": 4.5, "Mn": 0.7, "Cr": 0.15},
        "6061": {"Mg": 1.0, "Si": 0.6, "Cu": 0.28, "Cr": 0.2},
        "7075": {"Zn": 5.6, "Mg": 2.5, "Cu": 1.6, "Cr": 0.23},
    },
    "Cu": {
        "Brass 70/30": {"Zn": 30.0},
        "Tin bronze (Cu-10Sn)": {"Sn": 10.0},
        "Aluminium bronze (Cu-10Al-4Fe)": {"Al": 10.0, "Fe": 4.0},
        "CuCrZr": {"Cr": 0.8, "Zr": 0.1},
    },
    "Mg": {
        "AZ31B": {"Al": 3.0, "Zn": 1.0, "Mn": 0.3},
        "AZ91D": {"Al": 9.0, "Zn": 0.7, "Mn": 0.2},
        "WE43": {"Y": 4.0, "Nd": 2.25, "Zr": 0.5},
    },
    "Zn": {
        "Zamak 3": {"Al": 4.0, "Mg": 0.04},
        "Zamak 5": {"Al": 4.0, "Cu": 1.0, "Mg": 0.05},
        "ZA-8": {"Al": 8.4, "Cu": 1.0, "Mg": 0.023},
    },
}


# ----------------------------------------------------------------------------
# SMALL HELPERS (input handling)
# ----------------------------------------------------------------------------
def ask(prompt, default=None):
    suffix = f" [{default}]" if default is not None else ""
    s = input(f"{prompt}{suffix}: ").strip()
    return s if s else ("" if default is None else str(default))


def ask_float(prompt, default=None, lo=None, hi=None):
    while True:
        s = ask(prompt, default)
        try:
            v = float(s)
        except ValueError:
            print("   ! Please enter a number.")
            continue
        if (lo is not None and v < lo) or (hi is not None and v > hi):
            rng = f"between {lo} and {hi}" if lo is not None and hi is not None else \
                  (f">= {lo}" if lo is not None else f"<= {hi}")
            print(f"   ! Value must be {rng}.")
            continue
        return v


def yesno(prompt, default=True):
    d = "Y/n" if default else "y/N"
    while True:
        s = input(f"{prompt} [{d}]: ").strip().lower()
        if not s:
            return default
        if s in ("y", "yes"):
            return True
        if s in ("n", "no"):
            return False
        print("   ! Please answer y or n.")


def norm_symbol(s):
    s = s.strip()
    return s[:1].upper() + s[1:].lower()


def heading(text):
    print("\n" + "=" * 66)
    print(f"  {text}")
    print("=" * 66)


# ----------------------------------------------------------------------------
# MATERIALS
# ----------------------------------------------------------------------------
class Material:
    """A charge material: name + composition in wt % (may sum to < 100)."""

    def __init__(self, name, comp, pure=False, note=""):
        self.name, self.comp, self.pure, self.note = name, comp, pure, note


def pure_material(el, purity=None):
    p = purity if purity is not None else PURE_PURITY.get(el, 99.5)
    return Material(f"Pure {el} ({p:g}%)", {el: p}, pure=True)


def parse_material(text):
    """'Al-50Cu', 'Al-5Ti-1B', 'Mg' or 'Mg 99.5' -> Material.  Raises ValueError."""
    t = text.strip()
    m = re.fullmatch(r"([A-Za-z]{1,2})(?:\s+(\d+(?:\.\d+)?)\s*%?)?", t)
    if m and "-" not in t:
        el = norm_symbol(m.group(1))
        if el not in ELEMENTS:
            raise ValueError(f"'{m.group(1)}' is not an element symbol")
        p = float(m.group(2)) if m.group(2) else None
        if p is not None and not 50 <= p <= 100:
            raise ValueError("purity must be between 50 and 100 %")
        return pure_material(el, p)

    parts = t.replace(" ", "").split("-")
    base = norm_symbol(parts[0])
    if base not in ELEMENTS:
        raise ValueError(f"'{parts[0]}' is not an element symbol")
    comp = {}
    for p in parts[1:]:
        mm = re.fullmatch(r"(\d+(?:\.\d+)?)([A-Za-z]{1,2})", p)
        if not mm or norm_symbol(mm.group(2)) not in ELEMENTS:
            raise ValueError(f"cannot read '{p}' (use e.g. Al-50Cu or Al-5Ti-1B)")
        el = norm_symbol(mm.group(2))
        comp[el] = comp.get(el, 0) + float(mm.group(1))
    rest = 100 - sum(comp.values())
    if rest <= 0:
        raise ValueError("alloying additions add up to 100 % or more")
    comp[base] = comp.get(base, 0) + rest
    name = "-".join([base] + [f"{float(a):g}{norm_symbol(b)}" for a, b in
                              (re.fullmatch(r"(\d+(?:\.\d+)?)([A-Za-z]{1,2})", p).groups() for p in parts[1:])])
    return Material(name, comp)


def catalogue(base):
    """All catalogued materials usable for this base metal."""
    out = []
    for name, bases, rank, note in MASTER_DB:
        if base in bases:
            m = parse_material(name)
            m.note = note
            out.append(m)
    for el in sorted(PURE_PRACTICAL - {base}):
        m = pure_material(el)
        m.note = "pure metal addition"
        out.append(m)
    return out


def candidates(el, base, targets):
    """Catalogued materials that supply `el` without adding unwanted elements."""
    found = []
    for name, bases, rank, note in MASTER_DB:
        if base in bases:
            m = parse_material(name)
            m.note = note
            if el in m.comp and all(x == base or x in targets for x in m.comp):
                found.append((rank, 0, m))
    if el in PURE_PRACTICAL and el != base:
        m = pure_material(el)
        m.note = "pure metal addition"
        found.append((1 if el in PURE_FIRST_CHOICE else 2, 1, m))
    found.sort(key=lambda t: (t[0], t[1]))
    return [m for _, _, m in found]


# ----------------------------------------------------------------------------
# MATHS: solve for the masses (non-negative least squares, pure Python)
# ----------------------------------------------------------------------------
def gauss_solve(M, v):
    n = len(v)
    A = [row[:] + [v[i]] for i, row in enumerate(M)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(A[r][c]))
        A[c], A[p] = A[p], A[c]
        if abs(A[c][c]) < 1e-18:
            continue
        for r in range(n):
            if r != c:
                f = A[r][c] / A[c][c]
                for k in range(c, n + 1):
                    A[r][k] -= f * A[c][k]
    return [A[i][n] / A[i][i] if abs(A[i][i]) > 1e-18 else 0.0 for i in range(n)]


def solve_charge(A, b):
    """Find x >= 0 minimising |A x - b|  (x = grams of each material per gram of melt)."""
    rows, n = len(A), len(A[0])
    active = list(range(n))
    while active:
        M = [[sum(A[r][i] * A[r][j] for r in range(rows)) + (1e-9 if i == j else 0.0)
              for j in active] for i in active]
        v = [sum(A[r][i] * b[r] for r in range(rows)) for i in active]
        sol = gauss_solve(M, v)
        neg = [(s, i) for s, i in zip(sol, active) if s < -1e-12]
        if not neg:
            x = [0.0] * n
            for s, i in zip(sol, active):
                x[i] = max(s, 0.0)
            return x
        active.remove(min(neg)[1])
    return [0.0] * n


def calculate(base, purity, targets, mats, rec):
    els = list(targets)
    A = [[m.comp.get(e, 0) / 100 * rec.get(e, 1.0) for m in mats] for e in els]
    b = [targets[e] / 100 for e in els]
    x = solve_charge(A, b)
    base_frac = 1 - sum(x)

    kept = {}       # element -> mass fraction that ends up in the casting
    impurity = base_frac * (1 - purity / 100)
    for m, xj in zip(mats, x):
        for e, pc in m.comp.items():
            kept[e] = kept.get(e, 0) + xj * pc / 100 * rec.get(e, 1.0)
        impurity += xj * max(0.0, 1 - sum(m.comp.values()) / 100)
    kept[base] = kept.get(base, 0) + base_frac * purity / 100
    return x, base_frac, kept, impurity


# ----------------------------------------------------------------------------
# USER INTERFACE STEPS
# ----------------------------------------------------------------------------
def choose_base():
    heading("STEP 1 - BASE METAL")
    for k, (sym, name, _) in BASES.items():
        print(f"   [{k}] {name} ({sym})")
    print("   [5] Other metal (type its symbol)")
    while True:
        c = ask("Choose base metal", "1")
        if c in BASES:
            sym, name, typ = BASES[c]
            break
        if c == "5":
            sym = norm_symbol(ask("Element symbol of base metal"))
            if sym not in ELEMENTS:
                print("   ! Not a valid element symbol.")
                continue
            name, typ = sym, 99.9
            break
        print("   ! Choose 1-5.")
    purity = ask_float(f"Purity of the {name} in % (e.g. 99.7, 99.99)", typ, 90, 100)
    return sym, name, purity


def get_targets(base):
    heading("STEP 2 - REQUIRED ALLOY COMPOSITION (wt %)")
    presets = PRESETS.get(base, {})
    if presets and yesno("Use a standard alloy preset?", False):
        names = list(presets)
        for i, n in enumerate(names, 1):
            desc = ", ".join(f"{v:g}{k}" for k, v in presets[n].items())
            print(f"   [{i}] {n:<34} {desc}")
        while True:
            c = ask("Choose preset number")
            if c.isdigit() and 1 <= int(c) <= len(names):
                t = dict(presets[names[int(c) - 1]])
                print(f"   Using {names[int(c) - 1]}.  (Balance = {base})")
                return t
            print("   ! Invalid number.")

    print(f"   Enter each alloying element and its wt %.  The balance will be {base}.")
    targets = {}
    while True:
        s = ask("  Element symbol (Enter when finished)")
        if not s:
            if targets:
                break
            print("   ! Enter at least one alloying element.")
            continue
        el = norm_symbol(s)
        if el not in ELEMENTS:
            print("   ! Not a valid element symbol.")
            continue
        if el == base:
            print(f"   ! {el} is the base metal - it is the balance, no need to enter it.")
            continue
        pct = ask_float(f"  wt % of {el} in the final alloy", None, 0.0001, 99)
        targets[el] = pct
        total = sum(targets.values())
        if total >= 100:
            print("   ! Total alloying content reached 100 % - that entry was removed.")
            del targets[el]
            continue
        print(f"   -> so far: {', '.join(f'{v:g} {k}' for k, v in targets.items())}"
              f"  |  {base} balance = {100 - total:.3f} %")
    return targets


def print_catalogue(items):
    print()
    for i in range(0, len(items), 3):
        print("   " + "".join(f"[{j + 1:>2}] {items[j].name:<18}" for j in range(i, min(i + 3, len(items)))))
    print()


def add_material(mats, m):
    if any(x.name == m.name for x in mats):
        print(f"   (already selected: {m.name})")
    else:
        mats.append(m)
        print(f"   + added {m.name}")


def manual_selection(base, targets):
    heading("STEP 3 - MASTER ALLOYS (your choice)")
    items = catalogue(base)
    print("   Available master alloys / pure additions:")
    print_catalogue(items)
    print("   Enter numbers (e.g. 1,4,7), or type your own, e.g.  Al-45Cu  or  Al-5Ti-1B")
    print("   or a pure metal such as  Mg  or  Mg 99.5.   Press Enter when done.")
    mats = []
    while True:
        s = ask("  Add")
        if not s:
            if mats:
                break
            print("   ! Select at least one master alloy.")
            continue
        for tok in re.split(r"[,;]\s*", s) if re.fullmatch(r"[\d,;\s]+", s) else [s]:
            tok = tok.strip()
            if not tok:
                continue
            if tok.isdigit():
                k = int(tok)
                if 1 <= k <= len(items):
                    add_material(mats, items[k - 1])
                else:
                    print(f"   ! No item number {k}.")
            else:
                try:
                    add_material(mats, parse_material(tok))
                except ValueError as e:
                    print(f"   ! {e}")

    missing = [e for e in targets if not any(e in m.comp for m in mats)]
    if missing:
        print(f"\n   ! Nothing selected supplies: {', '.join(missing)}")
        if yesno("   Let me suggest master alloys for these elements?", True):
            suggest_materials(base, targets, mats)
    return mats


def suggest_materials(base, targets, mats):
    for el in targets:
        if any(el in m.comp for m in mats):
            continue
        print(f"\n   {el}  (target {targets[el]:g} %)")
        c = candidates(el, base, targets)
        if not c:
            print("    No catalogued master alloy fits this element.")
            while True:
                s = ask(f"    Type a custom master alloy for {el} (e.g. Al-10{el}) or Enter to skip")
                if not s:
                    break
                try:
                    add_material(mats, parse_material(s))
                    break
                except ValueError as e:
                    print(f"    ! {e}")
            continue
        for i, m in enumerate(c, 1):
            tag = "   <- recommended" if i == 1 else ""
            print(f"    [{i}] {m.name:<18} {m.note}{tag}")
        while True:
            s = ask("    Choose (number, or type your own)", "1")
            if s.isdigit() and 1 <= int(s) <= len(c):
                add_material(mats, c[int(s) - 1])
                break
            try:
                add_material(mats, parse_material(s))
                break
            except ValueError:
                print("    ! Invalid choice.")


def get_recovery(base, targets):
    heading("STEP 4 - MELT LOSSES (optional)")
    print("   Volatile / oxidising elements (Mg, Zn, Li, Sr, P ...) burn off partly.")
    if not yesno("Compensate for melt losses (recovery < 100 %)?", False):
        return {}
    defaults = RECOVERY.get(base, {})
    rec = {}
    print("   Typical values are pre-filled - press Enter to accept or type your own.")
    for el in targets:
        rec[el] = ask_float(f"  Recovery of {el} (%)", defaults.get(el, 100), 1, 100) / 100
    return rec


# ----------------------------------------------------------------------------
# REPORT
# ----------------------------------------------------------------------------
def fmt_w(grams, W):
    return f"{grams:,.3f}" if W < 100 else f"{grams:,.2f}"


def charge_table(W, base_label, base_frac, mats, x):
    L = [f"  CHARGE FOR A {W:g} g MELT" + ("  (1 kg)" if abs(W - 1000) < 1e-9 else ""),
         "  " + "-" * 62,
         f"  {'Material':<38}{'Weight (g)':>12}{'% of charge':>12}",
         "  " + "-" * 62,
         f"  {base_label:<38}{fmt_w(base_frac * W, W):>12}{base_frac * 100:>11.2f}%"]
    for m, xj in sorted(zip(mats, x), key=lambda t: -t[1]):
        if xj > 1e-9:
            L.append(f"  {m.name:<38}{fmt_w(xj * W, W):>12}{xj * 100:>11.2f}%")
    L += ["  " + "-" * 62, f"  {'TOTAL':<38}{fmt_w(W, W):>12}{100:>11.2f}%"]
    return L


def build_report(base, base_name, purity, targets, mats, rec, W):
    x, base_frac, kept, impurity = calculate(base, purity, targets, mats, rec)
    L = []
    warn = []
    base_label = f"{base_name} {purity:g}% ingot"

    if base_frac < 0:
        return None, ["The master alloys required exceed the total charge - this "
                      "composition cannot be reached with the selected materials."]

    L += ["", "=" * 66, "  ALLOY CHARGE CALCULATION", "=" * 66,
          f"  Date          : {datetime.datetime.now():%Y-%m-%d %H:%M}",
          f"  Base metal    : {base_name} ({base}), purity {purity:g} %",
          "  Target alloy  : " + ", ".join(f"{v:g}% {k}" for k, v in targets.items()) + f", balance {base}",
          "  Master alloys : " + ", ".join(m.name for m in mats)]
    if rec:
        L.append("  Recoveries    : " + ", ".join(f"{k} {v * 100:g}%" for k, v in rec.items()))
    L.append("")

    L += charge_table(1000.0, base_label, base_frac, mats, x)
    if abs(W - 1000) > 1e-9:
        L.append("")
        L += charge_table(W, base_label, base_frac, mats, x)

    # composition check
    L += ["", "  EXPECTED COMPOSITION OF THE CASTING (wt %)", "  " + "-" * 62,
          f"  {'Element':<12}{'Target':>12}{'Expected':>12}{'Difference':>12}", "  " + "-" * 62]
    worst = 0.0
    for e, t in targets.items():
        got = kept.get(e, 0) * 100
        worst = max(worst, abs(got - t))
        L.append(f"  {e:<12}{t:>12.3f}{got:>12.3f}{(got - t if abs(got - t) >= 0.0005 else 0.0):>+12.3f}")
    extras = {e: v for e, v in kept.items() if e not in targets and e != base}
    for e, v in extras.items():
        L.append(f"  {e + ' (extra)':<12}{'-':>12}{v * 100:>12.3f}{'':>12}")
        warn.append(f"The selected master alloys also introduce {e} ({v * 100:.3f} wt %), "
                    "which is not in your target.")
    L.append(f"  {base + ' (balance)':<12}{100 - sum(targets.values()):>12.3f}{kept.get(base, 0) * 100:>12.3f}")
    L.append(f"  {'Impurities':<12}{'':>12}{impurity * 100:>12.3f}   (from base metal / additions)")
    L.append("  " + "-" * 62)

    if worst > 0.0005:
        warn.append("The target cannot be matched exactly with the selected set "
                    "(e.g. an alloy supplies two elements in a fixed ratio). "
                    "Check the Difference column or change the master alloys.")
    for m, xj in zip(mats, x):
        if xj <= 1e-9:
            warn.append(f"{m.name} is not needed for this composition (0 g).")
    for e in targets:
        n = sum(1 for m in mats if e in m.comp and e != base)
        if n > 1:
            warn.append(f"{e} is supplied by {n} selected materials; the program uses the "
                        "minimum total weight split - pick only one if you want a specific one.")
            break

    if warn:
        L += ["", "  WARNINGS"] + [f"   ! {w}" for w in warn]
    L += ["", "  NOTES",
          "   - Master-alloy compositions are nominal; use your supplier's certificate.",
          "   - Add volatile/oxidising metals (Mg, Zn, Li, Sr) last, stir, skim/degas,",
          "     then take a spectro sample before pouring and trim if needed.",
          "   - Melt-loss compensation is an estimate; the charge total is kept equal to the",
          "     casting weight. Add runner/riser/dross allowance to the weight yourself.",
          "=" * 66]
    return L, warn


def run_once():
    base, base_name, purity = choose_base()
    targets = get_targets(base)

    heading("HOW SHOULD THE MASTER ALLOYS BE CHOSEN?")
    print("   [1] I will choose the master alloys myself")
    print("   [2] Suggest master alloys for my composition")
    mode = ""
    while mode not in ("1", "2"):
        mode = ask("Choose", "2")

    if mode == "1":
        mats = manual_selection(base, targets)
    else:
        heading("STEP 3 - SUGGESTED MASTER ALLOYS")
        print("   Press Enter to accept the recommendation for each element.")
        mats = []
        suggest_materials(base, targets, mats)
        if not mats:
            print("\n   ! No master alloys selected - cannot continue.")
            return

    rec = get_recovery(base, targets)

    heading("STEP 5 - CASTING WEIGHT")
    print("   Results are always given for a 1000 g (1 kg) melt.")
    W = 1000.0
    if yesno("Is your casting a different weight?", False):
        W = ask_float("  Casting weight in grams", 1000, 1, 1e9)

    lines, _ = build_report(base, base_name, purity, targets, mats, rec, W)
    if lines is None:
        print("\n   ! " + _[0])
        return
    print("\n".join(lines))

    if yesno("\nSave this report to a text file?", False):
        fn = f"alloy_charge_{datetime.datetime.now():%Y%m%d_%H%M%S}.txt"
        with open(fn, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        print(f"   Saved as {fn}")


def main():
    print("=" * 66)
    print("   ALLOY CHARGE CALCULATOR  -  melting & casting composition control")
    print("=" * 66)
    print("   Answer the questions; press Enter to accept a [default].")
    try:
        while True:
            run_once()
            if not yesno("\nCalculate another alloy?", False):
                break
    except (KeyboardInterrupt, EOFError):
        pass
    print("\nDone - good casting!")


if __name__ == "__main__":
    main()
