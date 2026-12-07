"""Instance and grid model (Section 3.2).

Cells are (x, y) with y increasing upward, so "descending y" in Section 3.3
means "upward first". Maps are written as text rows, top row first:
'#' is a wall and any other character is a traversable cell.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

Cell = Tuple[int, int]


@dataclass
class Instance:
    name: str
    rows: List[str]
    assigned: List[Tuple[str, Cell, Cell]]      # (id, start, goal)
    unassigned: List[Tuple[str, Cell]]          # (id, start), in identity order
    note: str = ""
    cells: set = field(init=False)
    width: int = field(init=False)
    height: int = field(init=False)

    def __post_init__(self):
        self.height = len(self.rows)
        self.width = max(len(r) for r in self.rows)
        self.cells = set()
        for r, row in enumerate(self.rows):
            y = self.height - 1 - r
            for x, ch in enumerate(row):
                if ch != '#':
                    self.cells.add((x, y))
        self.check()

    # ------------------------------------------------------------------
    def neighbors(self, c: Cell) -> List[Cell]:
        x, y = c
        out = []
        for d in ((0, 1), (-1, 0), (1, 0), (0, -1)):
            n = (x + d[0], y + d[1])
            if n in self.cells:
                out.append(n)
        return out

    def degree(self, c: Cell) -> int:
        return len(self.neighbors(c))

    @property
    def m(self) -> int:
        return len(self.unassigned)

    def occupant_map(self) -> Dict[Cell, str]:
        occ = {}
        for aid, s, _ in self.assigned:
            occ[s] = aid
        for uid, p in self.unassigned:
            occ[p] = uid
        return occ

    def check(self):
        seen = set()
        for aid, s, g in self.assigned:
            for c in (s, g):
                if c not in self.cells:
                    raise ValueError(f"invalid-input: endpoint {c} of {aid} is not a cell")
            if s in seen:
                raise ValueError("invalid-input: duplicate start")
            seen.add(s)
        goals = [g for _, _, g in self.assigned]
        if len(set(goals)) != len(goals):
            raise ValueError("invalid-input: duplicate goal")
        for uid, p in self.unassigned:
            if p not in self.cells or p in seen:
                raise ValueError(f"invalid-input: bad position for {uid}")
            seen.add(p)

    def to_json(self) -> dict:
        return {
            "name": self.name,
            "note": self.note,
            "width": self.width,
            "height": self.height,
            "cells": sorted(self.cells),
            "assigned": [{"id": a, "start": s, "goal": g} for a, s, g in self.assigned],
            "unassigned": [{"id": u, "start": p} for u, p in self.unassigned],
        }

    @staticmethod
    def from_json(d: dict) -> "Instance":
        return Instance(
            name=d["name"],
            rows=d["rows"],
            assigned=[(a["id"], tuple(a["start"]), tuple(a["goal"])) for a in d["assigned"]],
            unassigned=[(u["id"], tuple(u["start"])) for u in d["unassigned"]],
            note=d.get("note", ""),
        )

    @staticmethod
    def load(path: str) -> "Instance":
        with open(path) as f:
            return Instance.from_json(json.load(f))
