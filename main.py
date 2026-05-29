"""
BTD6 Farm-Optimizer (main.py)

STRUKTUR:
  1. Enums         -- Difficulty, BuffType
  2. Dataclasses   -- Upgrade, FarmPath, BuffCondition, Buff, BuffConfig
  3. Upgrade-Daten -- TOP_PATH, MID_PATH
  4. BUFFS-Dict    -- Referenzdaten fuer apply_buffs()
  5. Registry      -- ALL_PATHS
  6. Farm + FarmCollection
  7. Hilfsfunktionen -- generate_valid_farms, optimize_farms, apply_buffs
  8. Hauptprogramm
"""

from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum


class Difficulty(Enum):
    """Skaliert Income und Kaufpreise. Wert = Multiplikator (Medium = Spielbasis)."""
    EASY       = 1.00
    MEDIUM     = 0.85
    HARD       = 0.70
    IMPOPPABLE = 0.60


class BuffType(Enum):
    MULTIPLICATIVE   = "multiplicative"
    ADDITIVE_FLAT    = "additive_flat"
    SPEED_MULTIPLIER = "speed_multiplier"


# ==============================================================================
# 2. DATACLASSES
# ==============================================================================

@dataclass
class Upgrade:
    """Ein einzelnes Upgrade-Tier eines FarmPath."""
    tier:             int
    notation:         str
    name:             str
    cost_medium:      int    # Kaufpreis auf Medium in $
    income_per_round: int    # Cash-Output pro Runde auf Medium


@dataclass
class FarmPath:
    """
    Ein Farm-Upgrade-Pfad (Top / Mid).

    FELDER:
        path_id           "top" oder "mid"
        path_number       Pfadnummer im Spiel: 1 oder 2
        name              Anzeigename
        base_cost_medium  Kaufpreis der Basis-Farm (ohne Upgrades) auf Medium
        base_income       Income der Basis-Farm pro Runde (Medium)
        upgrades          Liste von Upgrade-Objekten (Tier 1-5)
    """
    path_id:          str
    path_number:      int
    name:             str
    base_cost_medium: int
    base_income:      int
    upgrades:         list[Upgrade] = field(default_factory=list)

    def income_at_tier(self, tier: int) -> int:
        """Income/Runde bei Tier t (0 = Basis-Farm)."""
        return self.base_income if tier == 0 else self.upgrades[tier - 1].income_per_round


@dataclass
class BuffCondition:
    """Filtert auf welche Farmen ein Buff in apply_buffs() wirkt."""
    target_notations: list[str] = field(default_factory=list)  # leer = alle Farmen

    def matches(self, notation: str) -> bool:
        return not self.target_notations or notation in self.target_notations


@dataclass
class Buff:
    """
    Referenzdaten eines Buffs fuer apply_buffs().
    Der Optimizer nutzt Farm.engineer und FarmCollection.effective_income() stattdessen.

    FELDER:
        source           Quelle des Buffs
        name             Anzeigename
        buff_type        Rechenart (BuffType)
        value            Basiswert (Faktor oder Betrag)
        value_per_stack  Zusatz pro weiterem Stack (0 = nicht stapelbar)
        max_stacks       0 = unbegrenzt, sonst Cap
        duration_rounds  0 = permanent, >0 = temporaer
        cost_medium      Kosten des Buff-Towers auf Medium
        condition        Welche Farmen werden betroffen
    """
    source:          str
    name:            str
    buff_type:       BuffType
    value:           float
    value_per_stack: float        = 0.0
    max_stacks:      int          = 0
    duration_rounds: int          = 0
    cost_medium:     int          = 0
    condition:       BuffCondition = field(default_factory=BuffCondition)

    def effective_value(self, stacks: int = 1) -> float:
        if self.max_stacks > 0:
            stacks = min(stacks, self.max_stacks)
        return self.value + self.value_per_stack * (stacks - 1)

    def apply(self, income: float, stacks: int = 1) -> float:
        v = self.effective_value(stacks)
        match self.buff_type:
            case BuffType.MULTIPLICATIVE | BuffType.SPEED_MULTIPLIER:
                return income * v
            case BuffType.ADDITIVE_FLAT:
                return income + v
            case _:
                return income


@dataclass
class BuffConfig:
    """
    Konfiguration fuer apply_buffs() -- manuelles Werkzeug, nicht vom Optimizer genutzt.
    Felder mit False/0 = nicht aktiv.
    """
    banana_central:       bool = False  # Banana Central (5-0-0) aktiv
    overclock_stacks:     int  = 0      # 0=aus, 1=aktiv (Engineer 4-0-0)
    ultraboost_stacks:    int  = 0      # 0-10 Stacks (Engineer 5-0-0)
    central_market_farms: int  = 0      # Anzahl Farmen fuer 0-4-0 Synergy


# ==============================================================================
# 3. UPGRADE-DATEN
#
#    Vorlage:
#        Upgrade(
#            tier             = 1,
#            notation         = "1-0-0",
#            name             = "Name im Spiel",
#            cost_medium      = 350,
#            income_per_round = 160,
#        ),
# ==============================================================================

# -- Pfad 1: Top (X-0-0) ------------------------------------------------------
TOP_PATH = FarmPath(
    path_id          = "top",
    path_number      = 1,
    name             = "More Bananas",
    base_cost_medium = 1250,
    base_income      = 80,
    upgrades = [
        Upgrade(tier=1, notation="1-0-0", name="Increased Production",    cost_medium=350,     income_per_round=160),
        Upgrade(tier=2, notation="2-0-0", name="Greater Production",       cost_medium=600,     income_per_round=240),
        Upgrade(tier=3, notation="3-0-0", name="Banana Salvage",           cost_medium=2_000,   income_per_round=320),
        Upgrade(tier=4, notation="4-0-0", name="Banana Research Facility", cost_medium=14_000,  income_per_round=1_500),
        Upgrade(tier=5, notation="5-0-0", name="Banana Central",           cost_medium=100_000, income_per_round=3_200),
    ],
)

# -- Pfad 2: Mid (0-X-0) ------------------------------------------------------
MID_PATH = FarmPath(
    path_id          = "mid",
    path_number      = 2,
    name             = "Banana Plantation",
    base_cost_medium = 1250,
    base_income      = 80,
    upgrades = [
        Upgrade(tier=1, notation="0-1-0", name="Fertilizer",         cost_medium=300,    income_per_round=180),
        Upgrade(tier=2, notation="0-2-0", name="Banana Plantation",  cost_medium=2_000,  income_per_round=500),
        Upgrade(tier=3, notation="0-3-0", name="Marketplace",        cost_medium=4_000,  income_per_round=700),
        Upgrade(tier=4, notation="0-4-0", name="Central Market",     cost_medium=15_000, income_per_round=1_100),
        Upgrade(tier=5, notation="0-5-0", name="Monkey Wall Street", cost_medium=60_000, income_per_round=2_000),
    ],
)


# ==============================================================================
# 4. BUFFS-REFERENZDATEN  (fuer apply_buffs)
#
#    Neuen Buff hinzufuegen:
#      1. Eintrag hier anlegen
#      2. Feld in BuffConfig ergaenzen
#      3. Logik in apply_buffs() verknuepfen
# ==============================================================================

BUFFS: dict[str, Buff] = {

    # Im Optimizer ueber FarmCollection.banana_central_active abgebildet.
    "banana_central": Buff(
        source    = "Banana Farm",
        name      = "Banana Central Boost",
        buff_type = BuffType.MULTIPLICATIVE,
        value     = 1.25,
        cost_medium = 100_000,
        condition = BuffCondition(target_notations=["4-0-0"]),
    ),

    # Im Optimizer ueber Farm.engineer abgebildet ($27.000, x1.666).
    "overclock": Buff(
        source          = "Engineer Monkey",
        name            = "Overclock",
        buff_type       = BuffType.SPEED_MULTIPLIER,
        value           = 1.666,
        max_stacks      = 1,
        duration_rounds = 15,
        cost_medium     = 27_000,
    ),

    # Im Optimizer vorerst ignoriert.
    "ultraboost": Buff(
        source          = "Engineer Monkey",
        name            = "Ultraboost",
        buff_type       = BuffType.SPEED_MULTIPLIER,
        value           = 1.10,
        value_per_stack = 0.10,
        max_stacks      = 10,
        cost_medium     = 90_000,
    ),

    # +$10 pro Banana Farm auf der Map fuer die Central Market Farm selbst.
    "central_market_synergy": Buff(
        source          = "Banana Farm",
        name            = "Central Market Farm Synergy",
        buff_type       = BuffType.ADDITIVE_FLAT,
        value           = 10,
        value_per_stack = 10,
        condition       = BuffCondition(target_notations=["0-4-0"]),
    ),
}


# ==============================================================================
# 5. REGISTRY
#
#    Neuen Pfad hinzufuegen:
#      1. FarmPath-Objekt in Abschnitt 3 erstellen
#      2. Hier eintragen: ALL_PATHS["key"] = MY_PATH
# ==============================================================================

ALL_PATHS: dict[str, FarmPath] = {
    "top": TOP_PATH,
    "mid": MID_PATH,
}


# ==============================================================================
# 6. FARM + FARMCOLLECTION
#
#    SPIELREGELN (pro Farm):
#      - Max 1 Pfad ueber Tier 2
#      - Max 2 Pfade ueber Tier 0
#      - engineer=True: Overclock-Engineer fest zugewiesen (+$27.000, x1.666 Income)
#
#    GLOBALE BUFF-REGELN (FarmCollection):
#      - Pro Pfad max. 1 Farm auf Tier 5
#      - Banana Central (+25%) wirkt automatisch auf alle BRF-Farmen (top_tier=4)
# ==============================================================================

_PATH_IDS   = ("top", "mid")
_TIER_ATTRS = ("top_tier", "mid_tier")

_ENGINEER_COST_MEDIUM = 27_000
_OVERCLOCK_MULT       = 1.666


@dataclass
class Farm:
    """
    Eine Banana-Farm mit Upgrades auf bis zu zwei Pfaden und optionalem Engineer.

    BEISPIELE:
        Farm(4, 0)              -> 4-0-0    (BRF)
        Farm(5, 2)              -> 5-2-0    (Banana Central + Plantation)
        Farm(4, 2, engineer=True) -> 4-2-0+E (BRF mit Overclock, +$27k, x1.666)
    """
    top_tier: int  = 0
    mid_tier: int  = 0
    engineer: bool = False

    @property
    def notation(self) -> str:
        base = f"{self.top_tier}-{self.mid_tier}-0"
        return base + "+E" if self.engineer else base

    @property
    def tiers(self) -> tuple[int, int]:
        return (self.top_tier, self.mid_tier)

    def is_valid(self) -> tuple[bool, str]:
        paths_above_0 = sum(1 for t in self.tiers if t > 0)
        paths_above_2 = sum(1 for t in self.tiers if t > 2)
        if paths_above_0 > 2:
            return False, "Max 2 Pfade duerfen ueber Tier 0 sein"
        if paths_above_2 > 1:
            return False, "Max 1 Pfad darf ueber Tier 2 sein"
        return True, ""

    def primary_path(self) -> tuple[str, int]:
        """Pfad mit dem hoechsten Tier. Bei Gleichstand: top > mid."""
        return max(zip(_PATH_IDS, self.tiers), key=lambda x: x[1])

    def total_cost(self, difficulty: Difficulty = Difficulty.MEDIUM) -> int:
        """Gesamtkosten inkl. aller Upgrades und optionalem Engineer."""
        scale = difficulty.value / Difficulty.MEDIUM.value
        cost  = ALL_PATHS["top"].base_cost_medium
        for path_id, tier in zip(_PATH_IDS, self.tiers):
            cost += sum(u.cost_medium for u in ALL_PATHS[path_id].upgrades[:tier])
        if self.engineer:
            cost += _ENGINEER_COST_MEDIUM
        return round(cost * scale)

    def base_income(self, difficulty: Difficulty = Difficulty.MEDIUM) -> int:
        """Income/Runde ohne globale Buffs, mit Engineer-Overclock falls aktiv."""
        scale      = difficulty.value / Difficulty.MEDIUM.value
        prim_id, _ = self.primary_path()
        prim_tier  = getattr(self, f"{prim_id}_tier")
        income     = ALL_PATHS[prim_id].income_at_tier(prim_tier)
        for path_id, tier in zip(_PATH_IDS, self.tiers):
            if path_id != prim_id and tier > 0:
                p       = ALL_PATHS[path_id]
                income += p.income_at_tier(tier) - p.base_income
        if self.engineer:
            income *= _OVERCLOCK_MULT
        return round(income * scale)


@dataclasss
class FarmCollection:
    """
    Gruppe von Farmen mit automatischen globalen Buff-Regeln.
    Banana Central (+25%) wird aktiv sobald eine 5-0-0 Farm in der Collection ist.
    """
    farms: list[Farm] = field(default_factory=list)

    @property
    def banana_central_active(self) -> bool:
        return any(f.top_tier >= 5 for f in self.farms)

    def can_add(self, farm: Farm) -> tuple[bool, str]:
        valid, reason = farm.is_valid()
        if not valid:
            return False, reason
        for attr, path_id in zip(_TIER_ATTRS, _PATH_IDS):
            if getattr(farm, attr) >= 5 and sum(1 for f in self.farms if getattr(f, attr) >= 5) >= 1:
                return False, f"Bereits eine Tier-5-Farm auf Pfad '{path_id}'"
        return True, ""

    def add(self, farm: Farm) -> Farm:
        ok, reason = self.can_add(farm)
        if not ok:
            raise ValueError(f"Ungueltige Farm [{farm.notation}]: {reason}")
        self.farms.append(farm)
        return farm

    def effective_income(self, farm: Farm, difficulty: Difficulty = Difficulty.MEDIUM) -> int:
        """Income einer Farm nach globalen Buffs (Banana Central +25% fuer top_tier=4)."""
        income = farm.base_income(difficulty)
        if self.banana_central_active and farm.top_tier == 4:
            income = round(income * 1.25)
        return income

    def total_income(self, difficulty: Difficulty = Difficulty.MEDIUM) -> int:
        return sum(self.effective_income(f, difficulty) for f in self.farms)

    def total_cost(self, difficulty: Difficulty = Difficulty.MEDIUM) -> int:
        return sum(f.total_cost(difficulty) for f in self.farms)

    def summary(self, difficulty: Difficulty = Difficulty.MEDIUM) -> str:
        lines = [f"  {'Notation':<14} {'Kosten':>9} {'Income/R':>9} {'BE-Runden':>10}"]
        lines.append("  " + "-" * 46)
        for f in self.farms:
            eff = self.effective_income(f, difficulty)
            be  = round(f.total_cost(difficulty) / eff, 1) if eff > 0 else float("inf")
            lines.append(
                f"  {f.notation:<14}"
                f"  ${f.total_cost(difficulty):>7,}"
                f"  ${eff:>6,}/R"
                f"  {be:>8.1f}"
            )
        lines.append("  " + "-" * 46)
        lines.append(
            f"  {'GESAMT':<14}"
            f"  ${self.total_cost(difficulty):>7,}"
            f"  ${self.total_income(difficulty):>6,}/R"
        )
        return "\n".join(lines)


# ==============================================================================
# 7. HILFSFUNKTIONEN
# ==============================================================================

def generate_valid_farms() -> list[Farm]:
    """Alle gueltigen Farm-Konfigurationen inkl. Engineer-Varianten."""
    farms = []
    for t in range(6):
        for m in range(6):
            if t == 0 and m == 0:
                continue
            f = Farm(t, m)
            ok, _ = f.is_valid()
            if ok:
                farms.append(f)
                farms.append(Farm(t, m, engineer=True))
    return farms


def optimize_farms(
    budget:     int,
    rounds:     int,
    max_farms:  int,
    difficulty: Difficulty = Difficulty.MEDIUM,
) -> FarmCollection:
    """
    Greedy-Optimierer: waehlt Farmen die den Netto-Profit maximieren.
    Profit = effective_income * rounds - total_cost

    Engineers werden als separate Kandidaten bewertet -- der Optimizer
    entscheidet selbst ob ein Engineer sich amortisiert.
    Banana Central wird automatisch erkannt sobald eine 5-0-0 Farm gewaehlt wird.
    """
    candidates = generate_valid_farms()
    collection = FarmCollection()
    remaining  = budget

    for _ in range(max_farms):
        best: Farm | None = None
        best_profit = 0
        for farm in candidates:
            cost = farm.total_cost(difficulty)
            if cost > remaining:
                continue
            ok, _ = collection.can_add(farm)
            if not ok:
                continue
            profit = collection.effective_income(farm, difficulty) * rounds - cost
            if profit > best_profit:
                best_profit = profit
                best = farm
        if best is None:
            break
        collection.add(best)
        remaining -= best.total_cost(difficulty)

    return collection


def apply_buffs(
    base_income: float,
    notation:    str,
    config:      BuffConfig,
    difficulty:  Difficulty = Difficulty.MEDIUM,
) -> dict:
    """
    Manuelles Buff-Berechnungs-Werkzeug (nicht vom Optimizer genutzt).
    Wendet alle in config aktiven Buffs auf base_income an und gibt
    den skalierten Income plus eine Schritt-fuer-Schritt-Aufschluesselung zurueck.
    """
    income    = float(base_income)
    breakdown = []

    def _step(label: str, source: str, new_income: float, stacks: int = 1) -> None:
        nonlocal income
        breakdown.append({
            "buff":         label,
            "source":       source,
            "delta":        round(new_income - income, 2),
            "income_after": round(new_income, 2),
            "stacks":       stacks,
        })
        income = new_income

    if config.banana_central:
        b = BUFFS["banana_central"]
        if b.condition.matches(notation):
            _step(b.name, b.source, b.apply(income))

    if config.overclock_stacks > 0:
        b = BUFFS["overclock"]
        _step(f"{b.name} (temporaer, ~{b.duration_rounds} Runden)", b.source, b.apply(income))

    if config.ultraboost_stacks > 0:
        b = BUFFS["ultraboost"]
        _step(f"{b.name} ({config.ultraboost_stacks}x)", b.source,
              b.apply(income, config.ultraboost_stacks), config.ultraboost_stacks)

    if config.central_market_farms > 0:
        b = BUFFS["central_market_synergy"]
        if b.condition.matches(notation):
            bonus = config.central_market_farms * b.value
            _step(f"{b.name} ({config.central_market_farms} Farmen)", b.source,
                  income + bonus, config.central_market_farms)

    scaled = income / Difficulty.MEDIUM.value * difficulty.value
    _step(f"Difficulty: {difficulty.name}", "Game", scaled)

    return {
        "buffed_income": round(income),
        "breakdown":     breakdown,
        "total_bonus":   round(income - base_income),
        "multiplier":    round(income / base_income, 3) if base_income else 0,
    }


# ==============================================================================
# 8. HAUPTPROGRAMM
# ==============================================================================

def _ask_int(prompt: str, min_val: int = 1) -> int:
    while True:
        try:
            v = int(input(prompt))
            if v >= min_val:
                return v
            print(f"    Bitte eine Zahl >= {min_val} eingeben.")
        except ValueError:
            print("    Ungueltige Eingabe -- bitte eine ganze Zahl eingeben.")


if __name__ == "__main__":
    W = 62
    print("=" * W)
    print("  BTD6 FARM OPTIMIZER")
    print("=" * W)

    budget    = _ask_int("  Budget ($):         ", min_val=1)
    rounds    = _ask_int("  Runden verbleibend: ", min_val=1)
    max_farms = _ask_int("  Max. Farmen:        ", min_val=1)

    print()
    result = optimize_farms(budget, rounds, max_farms)

    print("=" * W)
    if not result.farms:
        print("  Kein Farm-Setup gefunden das sich in den Runden amortisiert.")
        print(f"  Budget ${budget:,} | {rounds} Runden | max. {max_farms} Farm(en)")
    else:
        spent        = result.total_cost()
        total_income = result.total_income()
        earned       = total_income * rounds
        profit       = earned - spent

        print(f"  OPTIMALES SETUP  --  {len(result.farms)} Farm(en)  |  MEDIUM")
        print("=" * W)
        print(result.summary())
        if result.banana_central_active:
            print("  [*] Banana Central aktiv -> +25% fuer alle BRF-Farmen")
        print()
        print(f"  Investiert:             ${spent:>10,}")
        print(f"  Restbudget:             ${budget - spent:>10,}")
        print(f"  Income/Runde (gesamt):  ${total_income:>10,}")
        print(f"  Verdienst ({rounds:>3} Runden): ${earned:>10,}")
        print(f"  Netto-Profit:           ${profit:>10,}")

    print("=" * W)
