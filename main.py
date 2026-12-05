from __future__ import annotations

import hashlib
import json
import math
import os
import sqlite3
import time
from typing import Any, Dict, List, Optional, Tuple

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

app = FastAPI(title="CODE COLOSSEUM // TACTICAL AI ENGINE API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# SQLite path: Vercel serverless filesystem is read-only outside /tmp
IS_VERCEL = bool(os.environ.get("VERCEL"))
DB_PATH = "/tmp/code_colosseum.db" if IS_VERCEL else os.path.join(os.path.dirname(__file__), "code_colosseum.db")

# ---------------------------------------------------------------------------
# MASTER DATA (Synchronized 1:1 with index.html)
# ---------------------------------------------------------------------------
FRAMES: Dict[str, Dict[str, Any]] = {
    "light":    {"name": "LIGHT",    "weight": 80,  "max_load": 230, "en": 120, "hp": 700,  "turn": 260, "cool": 13, "step_invuln_bonus": 0.04, "kb_res": 0.0, "sense_mult": 1.0, "oh_dur": 3.0},
    "standard": {"name": "STANDARD", "weight": 120, "max_load": 310, "en": 140, "hp": 1100, "turn": 190, "cool": 12, "step_invuln_bonus": 0.0,  "kb_res": 0.0, "sense_mult": 1.0, "oh_dur": 3.0},
    "heavy":    {"name": "HEAVY",    "weight": 200, "max_load": 450, "en": 160, "hp": 1850, "turn": 110, "cool": 11, "step_invuln_bonus": 0.0,  "kb_res": 0.5, "sense_mult": 1.0, "oh_dur": 3.0},
    "radiator": {"name": "RADIATOR", "weight": 130, "max_load": 320, "en": 150, "hp": 1050, "turn": 180, "cool": 20, "step_invuln_bonus": 0.0,  "kb_res": 0.0, "sense_mult": 1.0, "oh_dur": 2.0},
    "stealth":  {"name": "STEALTH",  "weight": 90,  "max_load": 245, "en": 135, "hp": 680,  "turn": 240, "cool": 12, "step_invuln_bonus": 0.0,  "kb_res": 0.0, "sense_mult": 0.7, "oh_dur": 3.0},
}

CPUS: Dict[str, Dict[str, Any]] = {
    "simple":   {"name": "SIMPLE CHIP", "weight": 10, "en": -15, "cpu": 6,  "max_lines": 4,  "max_modes": 1},
    "tactical": {"name": "TACTICAL CORE", "weight": 25, "en": -35, "cpu": 14, "max_lines": 8,  "max_modes": 2},
    "super":    {"name": "SUPER COMP",  "weight": 50, "en": -70, "cpu": 26, "max_lines": 12, "max_modes": 3},
}

WEAPONS: Dict[str, Dict[str, Any]] = {
    "ar": {"name": "ASSAULT RIFLE",  "weight": 40, "en": -20, "range": 480, "dmg": 45, "cd": 0.25, "speed": 900,  "heat": 3,  "pellets": 1, "spread": 0.03, "kb": 8,  "type": "bullet"},
    "mg": {"name": "MACHINE GUN",    "weight": 45, "en": -25, "range": 340, "dmg": 22, "cd": 0.10, "speed": 850,  "heat": 2,  "pellets": 1, "spread": 0.09, "kb": 4,  "type": "bullet"},
    "sg": {"name": "SHOTGUN",        "weight": 55, "en": -30, "range": 220, "dmg": 28, "cd": 0.85, "speed": 750,  "heat": 8,  "pellets": 5, "spread": 0.28, "kb": 38, "type": "bullet"},
    "sr": {"name": "SNIPER RIFLE",   "weight": 65, "en": -35, "range": 850, "dmg": 160,"cd": 1.60, "speed": 1800, "heat": 14, "pellets": 1, "spread": 0.005,"kb": 24, "type": "bullet"},
    "lr": {"name": "LASER RIFLE",    "weight": 60, "en": -55, "range": 650, "dmg": 110,"cd": 1.10, "speed": 1100, "heat": 18, "pellets": 1, "spread": 0.0,  "kb": 6,  "type": "laser"},
    "pz": {"name": "PLASMA CANNON",  "weight": 70, "en": -45, "range": 450, "dmg": 75, "cd": 1.00, "speed": 520,  "heat": 10, "pellets": 1, "spread": 0.02, "kb": 16, "type": "plasma", "aoe": 65, "th_dmg": 18},
    "bl": {"name": "BLADE",          "weight": 35, "en": -15, "range": 90,  "dmg": 140,"cd": 0.65, "speed": 0,    "heat": 6,  "pellets": 1, "spread": 0.0,  "kb": 22, "type": "blade",  "lunge": 60},
    "ps": {"name": "PULSE GUN",      "weight": 35, "en": -25, "range": 320, "dmg": 25, "cd": 0.30, "speed": 750,  "heat": 4,  "pellets": 1, "spread": 0.04, "kb": 5,  "type": "pulse",  "slow": 0.35},
    "fl": {"name": "FLAMER",         "weight": 45, "en": -30, "range": 180, "dmg": 18, "cd": 0.12, "speed": 450,  "heat": 5,  "pellets": 2, "spread": 0.24, "kb": 3,  "type": "flamer", "th_dmg": 9},
}

SUBS: Dict[str, Dict[str, Any]] = {
    "missile":  {"name": "MICRO MISSILE", "weight": 40, "en": -20, "cd": 6.0},
    "repair":   {"name": "REPAIR BEAM",   "weight": 35, "en": -25, "cd": 5.0},
    "coolant":  {"name": "COOLANT PACK",  "weight": 20, "en": -15, "cd": 8.0},
    "shield":   {"name": "ENERGY SHIELD", "weight": 30, "en": -30, "cd": 9.0},
    "cloak":    {"name": "OPTICAL CLOAK", "weight": 25, "en": -35, "cd": 10.0},
    "emp":      {"name": "EMP SHOCK",     "weight": 40, "en": -30, "cd": 10.0},
    "decoy":    {"name": "DECOY POD",     "weight": 25, "en": -20, "cd": 9.0},
    "jammer":   {"name": "JAMMER POD",    "weight": 30, "en": -25, "cd": 8.0},
}

ENGINES: Dict[str, Dict[str, Any]] = {
    "bal":     {"name": "BALANCED",         "weight": 30, "en": -20, "spd": 175, "turn_mult": 1.00, "step_cd": 2.5},
    "assault": {"name": "ASSAULT THRUSTER", "weight": 40, "en": -30, "spd": 215, "turn_mult": 0.90, "step_cd": 2.5},
    "strafe":  {"name": "STRAFE ENGINE",    "weight": 35, "en": -25, "spd": 180, "turn_mult": 1.05, "step_cd": 2.2},
    "quick":   {"name": "QUICK STEP",       "weight": 35, "en": -25, "spd": 170, "turn_mult": 1.00, "step_cd": 1.2},
    "pivot":   {"name": "PIVOT TURBINE",    "weight": 45, "en": -30, "spd": 150, "turn_mult": 1.45, "step_cd": 2.5},
}

FIXED_WALLS: List[Dict[str, Any]] = [
    {"id": "w1", "x": 220, "y": 430, "w": 120, "h": 36, "hp": 450, "maxHp": 450, "destructible": True},
    {"id": "w2", "x": 460, "y": 430, "w": 120, "h": 36, "hp": 450, "maxHp": 450, "destructible": True},
    {"id": "w3", "x": 220, "y": 734, "w": 120, "h": 36, "hp": 450, "maxHp": 450, "destructible": True},
    {"id": "w4", "x": 460, "y": 734, "w": 120, "h": 36, "hp": 450, "maxHp": 450, "destructible": True},
    {"id": "w5", "x": 350, "y": 575, "w": 100, "h": 50, "hp": 999999, "maxHp": 999999, "destructible": False},
]


def rule_cpu_cost(r: Dict[str, Any]) -> int:
    cost = 1
    for key in ("c1", "c2"):
        c = r.get(key) or {}
        t = c.get("type", "none")
        if t in ("none", "always", "self_hp", "elapsed", "mode_is"):
            cost += 0
        elif t in ("dist", "has_los", "self_heat", "weapon_ready", "sub_ready", "alive_ally", "alive_enemy", "signal_rx"):
            cost += 1
        elif t in ("incoming_bullet", "pos_vs_enemy", "enemy_pos_vs_me", "target_state", "target_heat", "nearby_enemies", "nearby_allies", "self_status"):
            cost += 2
    act = r.get("action", "attack_main")
    if act in ("attack_main", "move_approach", "move_retreat", "move_hold", "set_mode", "send_signal"):
        cost += 0
    elif act in ("use_sub", "move_orbit_cw", "move_orbit_ccw", "move_cover", "move_shield_ally", "step_perp", "step_back"):
        cost += 1
    elif act in ("move_flank_rear", "move_back_to_wall"):
        cost += 2
    return max(1, cost)


def validate_unit_spec(u: Dict[str, Any]) -> Tuple[bool, str, int, int, int]:
    f_id = u.get("frame", "standard")
    c_id = u.get("cpu", "tactical")
    w_id = u.get("weapon", "ar")
    s_id = u.get("sub", "shield")
    e_id = u.get("engine", "bal")

    if f_id not in FRAMES or c_id not in CPUS or w_id not in WEAPONS or s_id not in SUBS or e_id not in ENGINES:
        return False, "INVALID_PART", 0, 0, 0

    f, c, w, s, e = FRAMES[f_id], CPUS[c_id], WEAPONS[w_id], SUBS[s_id], ENGINES[e_id]
    tot_w = f["weight"] + c["weight"] + w["weight"] + s["weight"] + e["weight"]
    tot_en = f["en"] + c["en"] + w["en"] + s["en"] + e["en"]

    if tot_w > f["max_load"]:
        return False, f"WEIGHT_EXCEEDED ({tot_w}/{f['max_load']})", tot_w, tot_en, 0
    if tot_en < 0:
        return False, f"ENERGY_DEFICIT ({tot_en})", tot_w, tot_en, 0

    ai_modes = u.get("ai") or [[], [], []]
    tot_cpu = 0
    for m_idx, mode_rules in enumerate(ai_modes[: c["max_modes"]]):
        if len(mode_rules) > c["max_lines"]:
            return False, f"MAX_LINES_EXCEEDED_MODE_{m_idx+1}", tot_w, tot_en, tot_cpu
        for r in mode_rules:
            tot_cpu += rule_cpu_cost(r)
    if tot_cpu > c["cpu"]:
        return False, f"CPU_EXCEEDED ({tot_cpu}/{c['cpu']})", tot_w, tot_en, tot_cpu

    return True, "OK", tot_w, tot_en, tot_cpu


# ---------------------------------------------------------------------------
# DETERMINISTIC SIMULATION ENGINE (Server-Authoritative Verification)
# ---------------------------------------------------------------------------
class SeededRNG:
    def __init__(self, seed: int):
        self.state = (int(seed) & 0xFFFFFFFF) or 1337

    def next(self) -> float:
        self.state = (self.state + 0x6D2B79F5) & 0xFFFFFFFF
        t = self.state
        t = ((t ^ (t >> 15)) * (1 | t)) & 0xFFFFFFFF
        t = (t + (((t ^ (t >> 7)) * (61 | t)) & 0xFFFFFFFF)) & 0xFFFFFFFF
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296.0

    def range(self, a: float, b: float) -> float:
        return a + (b - a) * self.next()


def _seg_intersects_rect(x1: float, y1: float, x2: float, y2: float, rx: float, ry: float, rw: float, rh: float) -> bool:
    tmin, tmax = 0.0, 1.0
    dx, dy = x2 - x1, y2 - y1
    for p, q in [(-dx, x1 - rx), (dx, (rx + rw) - x1), (-dy, y1 - ry), (dy, (ry + rh) - y1)]:
        if abs(p) < 1e-9:
            if q < 0:
                return False
        else:
            t = q / p
            if p < 0:
                if t > tmax:
                    return False
                if t > tmin:
                    tmin = t
            else:
                if t < tmin:
                    return False
                if t < tmax:
                    tmax = t
    return tmin <= tmax


def _has_los(x1: float, y1: float, x2: float, y2: float, walls: List[Dict[str, Any]]) -> bool:
    for w in walls:
        if w["hp"] > 0 and _seg_intersects_rect(x1, y1, x2, y2, w["x"], w["y"], w["w"], w["h"]):
            return False
    return True


def _circle_rect_push(x: float, y: float, r: float, w: Dict[str, Any]) -> Tuple[float, float]:
    cx = max(w["x"], min(x, w["x"] + w["w"]))
    cy = max(w["y"], min(y, w["y"] + w["h"]))
    dx, dy = x - cx, y - cy
    d2 = dx * dx + dy * dy
    if d2 < r * r:
        d = math.sqrt(d2) if d2 > 1e-6 else 0.001
        overlap = r - d
        return x + (dx / d) * overlap, y + (dy / d) * overlap
    return x, y


def _angle_diff_deg(a: float, b: float) -> float:
    d = ((b - a + 180.0) % 360.0) - 180.0
    return abs(d)


def simulate_battle(
    team_a: List[Dict[str, Any]],
    team_b: List[Dict[str, Any]],
    game_mode: str = "annihilation",
    seed: int = 1001,
    max_sec: float = 90.0,
) -> Dict[str, Any]:
    rng = SeededRNG(seed)
    dt = 1.0 / 60.0
    walls = [dict(w) for w in FIXED_WALLS]

    core_b = {"hp": 1200.0, "maxHp": 1200.0, "x": 400.0, "y": 110.0, "r": 34.0} if game_mode == "core_siege" else None
    zone = {"x": 400.0, "y": 600.0, "r": 150.0, "a_time": 0.0, "b_time": 0.0, "goal": 18.0} if game_mode == "zone_control" else None
    boss = {"hp": 3600.0, "maxHp": 3600.0, "x": 400.0, "y": 240.0, "r": 46.0, "atk_cd": 0.85} if game_mode == "boss_raid" else None

    def make_unit(idx: int, side: str, b: Dict[str, Any]) -> Dict[str, Any]:
        f = FRAMES[b["frame"]]
        c = CPUS[b["cpu"]]
        w = WEAPONS[b["weapon"]]
        s = SUBS[b["sub"]]
        e = ENGINES[b["engine"]]
        tot_w = f["weight"] + c["weight"] + w["weight"] + s["weight"] + e["weight"]
        w_ratio = tot_w / f["max_load"]
        speed_factor = max(0.45, 1.0 - max(0.0, w_ratio - 0.5) * 0.6)
        xs = [240.0, 400.0, 560.0]
        x = xs[idx % 3]
        y = 980.0 if side == "A" else 220.0
        if game_mode == "boss_raid" and side == "B":
            x, y = 400.0, 240.0
        return {
            "id": f"{side}{idx+1}",
            "side": side,
            "idx": idx,
            "build": b,
            "x": x,
            "y": y,
            "vx": 0.0,
            "vy": 0.0,
            "r": 24.0,
            "angle": -90.0 if side == "A" else 90.0,
            "hp": float(f["hp"]),
            "maxHp": float(f["hp"]),
            "heat": 0.0,
            "oh_timer": 0.0,
            "oh_dur": float(f["oh_dur"]),
            "cool_rate": float(f["cool"]),
            "move_spd": float(e["spd"]) * speed_factor,
            "turn_spd": float(f["turn"]) * float(e["turn_mult"]) * speed_factor,
            "kb_res": float(f["kb_res"]),
            "sense_mult": float(f["sense_mult"]),
            "step_invuln_bonus": float(f["step_invuln_bonus"]),
            "step_cd_max": float(e["step_cd"]),
            "tot_w": tot_w,
            "max_lines": int(c["max_lines"]),
            "max_modes": int(c["max_modes"]),
            "weapon": w,
            "sub": s,
            "engine": e,
            "atk_cd": 0.0,
            "sub_cd": 0.0,
            "step_cd": 0.0,
            "step_timer": 0.0,
            "step_vx": 0.0,
            "step_vy": 0.0,
            "shield_timer": 0.0,
            "cloak_timer": 0.0,
            "stun_timer": 0.0,
            "jam_timer": 0.0,
            "slow_timer": 0.0,
            "slow_factor": 0.0,
            "od_timer": 0.0,
            "mode": 1,
            "signals": {"A": 0.0, "B": 0.0, "C": 0.0},
            "dmg_dealt": 0.0,
            "dmg_taken": 0.0,
            "steps_used": 0,
        }

    units_a = [make_unit(i, "A", b) for i, b in enumerate(team_a[:3])]
    units_b = [make_unit(i, "B", b) for i, b in enumerate(team_b[:1 if game_mode == "boss_raid" else 3])]
    bullets: List[Dict[str, Any]] = []
    decoys: List[Dict[str, Any]] = []

    def alive(side: str) -> List[Dict[str, Any]]:
        return [u for u in (units_a if side == "A" else units_b) if u["hp"] > 0]

    elapsed = 0.0
    for t in range(int(max_sec * 60)):
        elapsed = (t + 1) * dt
        sd_factor = max(0.0, (elapsed - (max_sec - 30.0)) / 30.0) if elapsed > (max_sec - 30.0) else 0.0
        margin_x = 180.0 * sd_factor
        margin_y = 260.0 * sd_factor

        for u in units_a + units_b:
            if u["hp"] <= 0:
                continue
            u["atk_cd"] = max(0.0, u["atk_cd"] - dt)
            u["sub_cd"] = max(0.0, u["sub_cd"] - dt)
            u["step_cd"] = max(0.0, u["step_cd"] - dt)
            u["shield_timer"] = max(0.0, u["shield_timer"] - dt)
            u["cloak_timer"] = max(0.0, u["cloak_timer"] - dt)
            u["stun_timer"] = max(0.0, u["stun_timer"] - dt)
            u["jam_timer"] = max(0.0, u["jam_timer"] - dt)
            u["slow_timer"] = max(0.0, u["slow_timer"] - dt)
            u["od_timer"] = max(0.0, u["od_timer"] - dt)
            for k in ("A", "B", "C"):
                u["signals"][k] = max(0.0, u["signals"][k] - dt)

            if u["oh_timer"] > 0:
                u["oh_timer"] -= dt
                u["heat"] = max(0.0, u["heat"] - u["cool_rate"] * 1.5 * dt)
                if u["oh_timer"] <= 0:
                    u["heat"] = min(u["heat"], 30.0)
            else:
                moving_mag = math.hypot(u["vx"], u["vy"])
                rate_mult = 1.3 if moving_mag < 5.0 else 0.7
                u["heat"] = max(0.0, u["heat"] - u["cool_rate"] * rate_mult * dt)
                if u["heat"] >= 100.0:
                    u["heat"] = 100.0
                    u["oh_timer"] = u["oh_dur"]

            if sd_factor > 0:
                if u["x"] < margin_x or u["x"] > 800.0 - margin_x or u["y"] < margin_y or u["y"] > 1200.0 - margin_y:
                    u["hp"] -= 95.0 * dt
                    u["dmg_taken"] += 95.0 * dt

        decoys = [d for d in decoys if (d["ttl"] := d["ttl"] - dt) > 0 and d["hp"] > 0]

        if boss and boss["hp"] > 0:
            boss["atk_cd"] -= dt
            if boss["atk_cd"] <= 0:
                boss["atk_cd"] = 0.95
                targets = alive("A")
                if targets:
                    tgt = targets[t % len(targets)]
                    ang = math.atan2(tgt["y"] - boss["y"], tgt["x"] - boss["x"])
                    for off in (-0.24, -0.08, 0.08, 0.24):
                        bullets.append({
                            "side": "B", "owner": None, "x": boss["x"], "y": boss["y"],
                            "vx": math.cos(ang + off) * 580.0, "vy": math.sin(ang + off) * 580.0,
                            "dmg": 42.0, "th_dmg": 8.0, "aoe": 0.0, "kb": 12.0, "wtype": "bullet",
                            "ttl": 2.4, "hit_ids": set()
                        })

        for u in units_a + units_b:
            if u["hp"] <= 0:
                continue
            if game_mode == "boss_raid" and u["side"] == "B":
                continue
            enemies = alive("B" if u["side"] == "A" else "A")
            allies = [x for x in alive(u["side"]) if x["id"] != u["id"]]

            if u["stun_timer"] > 0 or u["oh_timer"] > 0:
                u["vx"] *= 0.8
                u["vy"] *= 0.8
                continue

            if u["step_timer"] > 0:
                u["step_timer"] -= dt
                u["x"] += u["step_vx"] * dt
                u["y"] += u["step_vy"] * dt
            else:
                ai_modes = u["build"].get("ai") or [[], [], []]
                rules = ai_modes[min(u["mode"] - 1, len(ai_modes) - 1)][: u["max_lines"]]
                chosen = None

                def resolve_target(tkey: str) -> Optional[Dict[str, Any]]:
                    enemy_decoys = [d for d in decoys if d["side"] != u["side"] and d["hp"] > 0]
                    if tkey == "self":
                        return {"x": u["x"], "y": u["y"], "hp": u["hp"], "maxHp": u["maxHp"], "heat": u["heat"], "angle": u["angle"]}
                    if tkey == "center_zone":
                        return {"x": 400.0, "y": 600.0, "hp": 1.0, "maxHp": 1.0, "heat": 0.0, "angle": 0.0}
                    if tkey == "enemy_core" and core_b:
                        return {"x": core_b["x"], "y": core_b["y"], "hp": core_b["hp"], "maxHp": core_b["maxHp"], "heat": 0.0, "angle": 0.0}
                    if tkey == "boss_target" and boss and boss["hp"] > 0:
                        return {"x": boss["x"], "y": boss["y"], "hp": boss["hp"], "maxHp": boss["maxHp"], "heat": 0.0, "angle": 0.0}
                    if tkey == "nearest_wall":
                        best_w, bd = None, 1e9
                        for w in walls:
                            if w["hp"] > 0:
                                cx, cy = w["x"] + w["w"] * 0.5, w["y"] + w["h"] * 0.5
                                d = math.hypot(cx - u["x"], cy - u["y"])
                                if d < bd:
                                    bd, best_w = d, {"x": cx, "y": cy, "hp": w["hp"], "maxHp": w["maxHp"], "heat": 0.0, "angle": 0.0}
                        return best_w
                    if tkey == "incoming_bullet":
                        best_b, bd = None, 280.0
                        for b in bullets:
                            if b["side"] != u["side"]:
                                d = math.hypot(b["x"] - u["x"], b["y"] - u["y"])
                                if d < bd:
                                    bd, best_b = d, {"x": b["x"], "y": b["y"], "vx": b["vx"], "vy": b["vy"], "hp": 1.0, "maxHp": 1.0, "heat": 0.0, "angle": 0.0}
                        return best_b
                    if tkey == "ally_lowest_hp" and allies:
                        return min(allies, key=lambda x: x["hp"] / max(1.0, x["maxHp"]))
                    if tkey in ("ally_1", "ally_2", "ally_3"):
                        ai = int(tkey.split("_")[1]) - 1
                        if 0 <= ai < len(allies):
                            return allies[ai]

                    vis = [e for e in enemies if not (e["cloak_timer"] > 0 and math.hypot(e["x"] - u["x"], e["y"] - u["y"]) > 180.0)]
                    pool = vis if vis else enemies
                    if enemy_decoys and rng.next() < 0.75 and tkey in ("nearest_enemy", "lowest_hp_enemy", "highest_hp_enemy"):
                        d0 = enemy_decoys[0]
                        return {"x": d0["x"], "y": d0["y"], "hp": d0["hp"], "maxHp": d0["maxHp"], "heat": 0.0, "angle": 0.0}
                    if not pool:
                        return None
                    if tkey == "farthest_enemy":
                        return max(pool, key=lambda e: math.hypot(e["x"] - u["x"], e["y"] - u["y"]))
                    if tkey == "lowest_hp_enemy":
                        return min(pool, key=lambda e: e["hp"])
                    if tkey == "highest_hp_enemy":
                        return max(pool, key=lambda e: e["hp"])
                    if tkey == "highest_heat_enemy":
                        return max(pool, key=lambda e: e["heat"])
                    return min(pool, key=lambda e: math.hypot(e["x"] - u["x"], e["y"] - u["y"]))

                def check_cond(c: Dict[str, Any], tgt: Optional[Dict[str, Any]]) -> bool:
                    if not c:
                        return True
                    ct = c.get("type", "none")
                    if ct in ("none", "always"):
                        return True
                    val = float(c.get("val", 50))
                    op = c.get("op", "gte")
                    if ct == "self_hp":
                        pct = (u["hp"] / max(1.0, u["maxHp"])) * 100.0
                        return pct >= val if op == "gte" else pct <= val
                    if ct == "self_heat":
                        return u["heat"] >= val if op == "gte" else u["heat"] <= val
                    if ct == "elapsed":
                        return elapsed >= val if op == "gte" else elapsed <= val
                    if ct == "mode_is":
                        return u["mode"] == int(val)
                    if ct == "signal_rx":
                        ch = c.get("flag", "A")
                        return u["signals"].get(ch, 0.0) > 0
                    if ct == "alive_enemy":
                        cnt = len(enemies) + (1 if (boss and boss["hp"] > 0 and u["side"] == "A") else 0)
                        return cnt >= val if op == "gte" else cnt <= val
                    if ct == "alive_ally":
                        cnt = len(allies) + 1
                        return cnt >= val if op == "gte" else cnt <= val
                    if ct == "weapon_ready":
                        return (1 if u["atk_cd"] <= 0 else 0) == int(val)
                    if ct == "sub_ready":
                        return (1 if u["sub_cd"] <= 0 else 0) == int(val)
                    if ct == "incoming_bullet":
                        inc = sum(1 for b in bullets if b["side"] != u["side"] and math.hypot(b["x"] - u["x"], b["y"] - u["y"]) < 260.0)
                        return inc >= max(1, int(val))
                    if not tgt:
                        return False
                    dist = math.hypot(tgt["x"] - u["x"], tgt["y"] - u["y"])
                    if ct == "dist":
                        return dist <= val if op == "lte" else dist >= val
                    if ct == "has_los":
                        return (1 if _has_los(u["x"], u["y"], tgt["x"], tgt["y"], walls) else 0) == int(val)
                    if ct == "enemy_pos_vs_me" and "angle" in tgt:
                        ang_to_me = math.degrees(math.atan2(u["y"] - tgt["y"], u["x"] - tgt["x"]))
                        diff = _angle_diff_deg(tgt["angle"], ang_to_me)
                        return diff >= val if op == "gte" else diff <= val
                    return True

                for r in rules:
                    t_obj = resolve_target(r.get("target", "nearest_enemy"))
                    if check_cond(r.get("c1"), t_obj) and check_cond(r.get("c2"), t_obj):
                        chosen = r
                        break

                if chosen:
                    t_obj = resolve_target(chosen.get("target", "nearest_enemy"))
                    act = chosen.get("action", "attack_main")
                    param = str(chosen.get("param", ""))

                    if act == "set_mode":
                        u["mode"] = max(1, min(u["max_modes"], int(param or 2)))
                    elif act == "send_signal":
                        ch = param if param in ("A", "B", "C") else "A"
                        for a in allies + [u]:
                            a["signals"][ch] = 3.5

                    aim_ang = u["angle"]
                    if t_obj and chosen.get("target") not in ("self", "nearest_wall", "incoming_bullet", "center_zone"):
                        aim_ang = math.degrees(math.atan2(t_obj["y"] - u["y"], t_obj["x"] - u["x"]))
                        jam_pen = 0.65 if u["jam_timer"] > 0 else 1.0
                        max_turn = u["turn_spd"] * jam_pen * dt
                        diff = ((aim_ang - u["angle"] + 180.0) % 360.0) - 180.0
                        u["angle"] += max(-max_turn, min(max_turn, diff))
                        u["angle"] = ((u["angle"] + 180.0) % 360.0) - 180.0

                    spd = u["move_spd"]
                    if u["slow_timer"] > 0:
                        spd *= (1.0 - u["slow_factor"])
                    if u["od_timer"] > 0:
                        spd *= 1.35

                    mvx, mvy = 0.0, 0.0
                    if act == "step_perp" and u["step_cd"] <= 0:
                        u["step_cd"] = u["step_cd_max"]
                        u["step_timer"] = 0.18
                        u["steps_used"] += 1
                        u["heat"] = min(100.0, u["heat"] + 8.0)
                        rad = math.radians(aim_ang) + (math.pi * 0.5 if t % 2 == 0 else -math.pi * 0.5)
                        u["step_vx"], u["step_vy"] = math.cos(rad) * 500.0, math.sin(rad) * 500.0
                    elif act == "step_back" and u["step_cd"] <= 0:
                        u["step_cd"] = u["step_cd_max"]
                        u["step_timer"] = 0.18
                        u["steps_used"] += 1
                        u["heat"] = min(100.0, u["heat"] + 8.0)
                        rad = math.radians(aim_ang) + math.pi
                        u["step_vx"], u["step_vy"] = math.cos(rad) * 500.0, math.sin(rad) * 500.0
                    elif t_obj and act not in ("move_hold",):
                        dx, dy = t_obj["x"] - u["x"], t_obj["y"] - u["y"]
                        d = math.hypot(dx, dy) or 1.0
                        ux, uy = dx / d, dy / d
                        if act == "move_approach":
                            mvx, mvy = ux * spd, uy * spd
                        elif act == "move_retreat":
                            mvx, mvy = -ux * spd, -uy * spd
                        elif act == "move_orbit_cw":
                            mvx, mvy = (-uy + ux * 0.2) * spd, (ux + uy * 0.2) * spd
                        elif act == "move_orbit_ccw":
                            mvx, mvy = (uy + ux * 0.2) * spd, (-ux + uy * 0.2) * spd
                        elif act == "move_flank_rear" and "angle" in t_obj:
                            rr = math.radians(t_obj["angle"] + 180.0)
                            tx, ty = t_obj["x"] + math.cos(rr) * 75.0, t_obj["y"] + math.sin(rr) * 75.0
                            rdx, rdy = tx - u["x"], ty - u["y"]
                            rd = math.hypot(rdx, rdy) or 1.0
                            mvx, mvy = (rdx / rd) * spd, (rdy / rd) * spd
                        elif act == "move_cover" and enemies:
                            ne = enemies[0]
                            adx, ady = t_obj["x"] - ne["x"], t_obj["y"] - ne["y"]
                            ad = math.hypot(adx, ady) or 1.0
                            gx, gy = t_obj["x"] + (adx / ad) * 48.0, t_obj["y"] + (ady / ad) * 48.0
                            gdx, gdy = gx - u["x"], gy - u["y"]
                            gd = math.hypot(gdx, gdy) or 1.0
                            if gd > 10.0:
                                mvx, mvy = (gdx / gd) * spd, (gdy / gd) * spd
                        elif act == "move_shield_ally" and allies and enemies:
                            a_ref = min(allies, key=lambda x: x["hp"])
                            ne = enemies[0]
                            adx, ady = ne["x"] - a_ref["x"], ne["y"] - a_ref["y"]
                            ad = math.hypot(adx, ady) or 1.0
                            gx, gy = a_ref["x"] + (adx / ad) * 55.0, a_ref["y"] + (ady / ad) * 55.0
                            gdx, gdy = gx - u["x"], gy - u["y"]
                            gd = math.hypot(gdx, gdy) or 1.0
                            if gd > 10.0:
                                mvx, mvy = (gdx / gd) * spd, (gdy / gd) * spd

                    u["vx"], u["vy"] = mvx, mvy
                    u["x"] += mvx * dt
                    u["y"] += mvy * dt

                    if act == "use_sub" and u["sub_cd"] <= 0:
                        sname = u["build"]["sub"]
                        u["sub_cd"] = float(u["sub"]["cd"])
                        if sname == "coolant":
                            u["heat"] = max(0.0, u["heat"] - 50.0)
                        elif sname == "shield":
                            u["shield_timer"] = 2.5
                        elif sname == "cloak":
                            u["cloak_timer"] = 3.5
                        elif sname == "jammer":
                            u["jam_timer"] = 3.5
                            for e in enemies:
                                if math.hypot(e["x"] - u["x"], e["y"] - u["y"]) <= 220.0:
                                    e["jam_timer"] = 3.5
                        elif sname == "emp":
                            for e in enemies:
                                if math.hypot(e["x"] - u["x"], e["y"] - u["y"]) <= 160.0:
                                    e["stun_timer"] = 1.5
                        elif sname == "decoy":
                            decoys.append({"side": u["side"], "x": u["x"], "y": u["y"], "hp": 350.0, "maxHp": 350.0, "ttl": 5.0})
                        elif sname == "repair" and allies:
                            a_tgt = min(allies, key=lambda x: x["hp"] / max(1.0, x["maxHp"]))
                            if math.hypot(a_tgt["x"] - u["x"], a_tgt["y"] - u["y"]) <= 420.0:
                                a_tgt["hp"] = min(a_tgt["maxHp"], a_tgt["hp"] + 220.0)
                        elif sname == "missile" and t_obj:
                            for k in range(3):
                                am = math.radians(aim_ang + (k - 1) * 28.0)
                                bullets.append({
                                    "side": u["side"], "owner": u, "x": u["x"], "y": u["y"],
                                    "vx": math.cos(am) * 440.0, "vy": math.sin(am) * 440.0,
                                    "dmg": 40.0, "th_dmg": 4.0, "aoe": 35.0, "kb": 8.0, "wtype": "missile",
                                    "ttl": 2.6, "target_ref": t_obj, "hit_ids": set()
                                })

                    if act == "attack_main" and t_obj and u["atk_cd"] <= 0:
                        w = u["weapon"]
                        dist = math.hypot(t_obj["x"] - u["x"], t_obj["y"] - u["y"])
                        los_ok = (w["type"] == "blade") or _has_los(u["x"], u["y"], t_obj["x"], t_obj["y"], walls)
                        if dist <= w["range"] and los_ok:
                            u["atk_cd"] = float(w["cd"])
                            u["heat"] = min(100.0, u["heat"] + float(w["heat"]))
                            if u["cloak_timer"] > 0:
                                u["cloak_timer"] = 0.0
                            if w["type"] == "blade":
                                rad = math.radians(aim_ang)
                                u["x"] += math.cos(rad) * float(w.get("lunge", 50.0))
                                u["y"] += math.sin(rad) * float(w.get("lunge", 50.0))
                                for e in enemies:
                                    if math.hypot(e["x"] - u["x"], e["y"] - u["y"]) <= 82.0:
                                        dmg = float(w["dmg"]) * (1.3 if e["oh_timer"] > 0 else 1.0)
                                        e["hp"] -= dmg
                                        u["dmg_dealt"] += dmg
                                        e["dmg_taken"] += dmg
                            else:
                                jam_sp = 0.14 if u["jam_timer"] > 0 else 0.0
                                for _ in range(int(w["pellets"])):
                                    sp = rng.range(-float(w["spread"]) - jam_sp, float(w["spread"]) + jam_sp)
                                    rad = math.radians(aim_ang) + sp
                                    spd_b = float(w["speed"])
                                    bullets.append({
                                        "side": u["side"], "owner": u, "x": u["x"], "y": u["y"],
                                        "vx": math.cos(rad) * spd_b, "vy": math.sin(rad) * spd_b,
                                        "dmg": float(w["dmg"]), "th_dmg": float(w.get("th_dmg", 0.0)),
                                        "aoe": float(w.get("aoe", 0.0)), "kb": float(w["kb"]), "wtype": w["type"],
                                        "slow": float(w.get("slow", 0.0)), "ttl": 1.6, "hit_ids": set()
                                    })

            u["x"] = max(28.0, min(772.0, u["x"]))
            u["y"] = max(28.0, min(1172.0, u["y"]))
            for w in walls:
                if w["hp"] > 0:
                    u["x"], u["y"] = _circle_rect_push(u["x"], u["y"], u["r"], w)

        next_bullets: List[Dict[str, Any]] = []
        for b in bullets:
            b["ttl"] -= dt
            if b["ttl"] <= 0:
                continue
            if b["wtype"] == "missile" and b.get("target_ref"):
                tref = b["target_ref"]
                if tref.get("hp", 0.0) > 0:
                    des_a = math.atan2(tref["y"] - b["y"], tref["x"] - b["x"])
                    cur_a = math.atan2(b["vy"], b["vx"])
                    diff = ((des_a - cur_a + math.pi) % (2.0 * math.pi)) - math.pi
                    cur_a += max(-4.2 * dt, min(4.2 * dt, diff))
                    spd_m = math.hypot(b["vx"], b["vy"])
                    b["vx"], b["vy"] = math.cos(cur_a) * spd_m, math.sin(cur_a) * spd_m

            nx, ny = b["x"] + b["vx"] * dt, b["y"] + b["vy"] * dt
            hit_wall = False
            for w in walls:
                if w["hp"] > 0 and _seg_intersects_rect(b["x"], b["y"], nx, ny, w["x"], w["y"], w["w"], w["h"]):
                    if w["destructible"]:
                        w["hp"] -= b["dmg"] * 0.8
                    hit_wall = True
                    break
            b["x"], b["y"] = nx, ny
            if hit_wall:
                continue

            opp = alive("B" if b["side"] == "A" else "A")
            consumed = False
            for e in opp:
                if e["id"] in b["hit_ids"]:
                    continue
                invuln = (e["step_cd_max"] - e["step_cd"]) <= (0.12 + e["step_invuln_bonus"]) and e["step_timer"] > 0
                if invuln:
                    continue
                if math.hypot(e["x"] - b["x"], e["y"] - b["y"]) <= e["r"] + 7.0:
                    b["hit_ids"].add(e["id"])
                    ang_b = math.degrees(math.atan2(b["y"] - e["y"], b["x"] - e["x"]))
                    theta = _angle_diff_deg(e["angle"], ang_b)
                    arm_mult = (0.0 if e["shield_timer"] > 0 else 0.5) if theta < 50.0 else (1.0 if theta < 130.0 else 2.0)
                    oh_mult = 1.3 if e["oh_timer"] > 0 else 1.0
                    dmg = b["dmg"] * arm_mult * oh_mult
                    e["hp"] -= dmg
                    e["dmg_taken"] += dmg
                    if b["owner"]:
                        b["owner"]["dmg_dealt"] += dmg
                    if b.get("th_dmg", 0.0) > 0:
                        th_m = 1.3 if math.hypot(e["vx"], e["vy"]) < 5.0 else 1.0
                        e["heat"] = min(100.0, e["heat"] + b["th_dmg"] * th_m)
                    if b.get("slow", 0.0) > 0:
                        e["slow_timer"] = 2.0
                        e["slow_factor"] = b["slow"]
                    kb = b["kb"] * (1.0 - e["kb_res"])
                    bspd = math.hypot(b["vx"], b["vy"]) or 1.0
                    e["x"] += (b["vx"] / bspd) * kb
                    e["y"] += (b["vy"] / bspd) * kb
                    consumed = True
                    break

            if not consumed and b["side"] == "A":
                if core_b and core_b["hp"] > 0 and math.hypot(core_b["x"] - b["x"], core_b["y"] - b["y"]) <= core_b["r"] + 7.0:
                    core_b["hp"] -= b["dmg"]
                    if b["owner"]:
                        b["owner"]["dmg_dealt"] += b["dmg"]
                    consumed = True
                elif boss and boss["hp"] > 0 and math.hypot(boss["x"] - b["x"], boss["y"] - b["y"]) <= boss["r"] + 7.0:
                    boss["hp"] -= b["dmg"]
                    if b["owner"]:
                        b["owner"]["dmg_dealt"] += b["dmg"]
                    consumed = True

            if not consumed and 0.0 <= b["x"] <= 800.0 and 0.0 <= b["y"] <= 1200.0:
                next_bullets.append(b)
        bullets = next_bullets

        if zone:
            a_in = any(math.hypot(u["x"] - zone["x"], u["y"] - zone["y"]) <= zone["r"] for u in alive("A"))
            b_in = any(math.hypot(u["x"] - zone["x"], u["y"] - zone["y"]) <= zone["r"] for u in alive("B"))
            if a_in and not b_in:
                zone["a_time"] += dt
                if zone["a_time"] >= zone["goal"]:
                    return {"winner": "A", "elapsed": round(elapsed, 2), "reason": "ZONE_CAPTURED"}
            elif b_in and not a_in:
                zone["b_time"] += dt
                if zone["b_time"] >= zone["goal"]:
                    return {"winner": "B", "elapsed": round(elapsed, 2), "reason": "ZONE_CAPTURED"}

        if game_mode == "core_siege" and core_b and core_b["hp"] <= 0:
            return {"winner": "A", "elapsed": round(elapsed, 2), "reason": "CORE_DESTROYED"}
        if game_mode == "boss_raid" and boss and boss["hp"] <= 0:
            return {"winner": "A", "elapsed": round(elapsed, 2), "reason": "BOSS_DEFEATED"}
        if game_mode != "boss_raid" and len(alive("B")) == 0:
            return {"winner": "A", "elapsed": round(elapsed, 2), "reason": "ENEMY_WIPED"}
        if len(alive("A")) == 0:
            return {"winner": "B", "elapsed": round(elapsed, 2), "reason": "ALLY_WIPED"}

    hp_a = sum(max(0.0, u["hp"]) for u in units_a) / max(1.0, sum(u["maxHp"] for u in units_a))
    hp_b = sum(max(0.0, u["hp"]) for u in units_b) / max(1.0, sum(u["maxHp"] for u in units_b))
    if zone and abs(zone["a_time"] - zone["b_time"]) > 0.5:
        return {"winner": "A" if zone["a_time"] > zone["b_time"] else "B", "elapsed": max_sec, "reason": "ZONE_TIME"}
    return {"winner": "A" if hp_a >= hp_b else "B", "elapsed": max_sec, "reason": "TIMEOUT_HP"}


# ---------------------------------------------------------------------------
# DATABASE (Records & Custom Puzzles)
# ---------------------------------------------------------------------------
def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_conn()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                stage_id TEXT NOT NULL,
                player_name TEXT NOT NULL,
                clear_time REAL NOT NULL,
                total_weight INTEGER NOT NULL,
                total_cpu INTEGER NOT NULL,
                seed INTEGER NOT NULL,
                squad_hash TEXT NOT NULL,
                created_at REAL NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS puzzles (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                creator TEXT NOT NULL,
                game_mode TEXT NOT NULL,
                enemy_squad_json TEXT NOT NULL,
                par_time REAL NOT NULL,
                clears INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


init_db()


class UnitPayload(BaseModel):
    name: str = Field(default="UNIT", max_length=24)
    frame: str = "standard"
    cpu: str = "tactical"
    weapon: str = "ar"
    sub: str = "shield"
    engine: str = "bal"
    ai: List[List[Dict[str, Any]]] = Field(default_factory=lambda: [[], [], []])


class RecordSubmitRequest(BaseModel):
    stage_id: str
    player_name: str = Field(default="PILOT", min_length=1, max_length=20)
    game_mode: str = "annihilation"
    seed: int = 1001
    squad: List[UnitPayload]
    enemy_squad: List[UnitPayload] = Field(default_factory=list)


class PuzzleCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=36)
    creator: str = Field(default="ARCHITECT", min_length=1, max_length=20)
    game_mode: str = "annihilation"
    par_time: float = Field(default=30.0, ge=5.0, le=90.0)
    enemy_squad: List[UnitPayload] = Field(min_length=1, max_length=3)


@app.get("/api/health")
def health() -> Dict[str, Any]:
    return {"status": "ok", "service": "code-colosseum-api", "timestamp": time.time()}


@app.post("/api/records/verify-and-submit")
def submit_record(req: RecordSubmitRequest) -> Dict[str, Any]:
    if not (1 <= len(req.squad) <= 3):
        raise HTTPException(status_code=400, detail="SQUAD_MUST_HAVE_1_TO_3_UNITS")

    squad_dicts = [u.model_dump() for u in req.squad]
    tot_w_all = 0
    tot_cpu_all = 0
    for u in squad_dicts:
        ok, reason, w, _, c = validate_unit_spec(u)
        if not ok:
            raise HTTPException(status_code=400, detail=f"INVALID_UNIT_{u.get('name')}:{reason}")
        tot_w_all += w
        tot_cpu_all += c

    # Default enemy formations if omitted
    enemy_dicts = [u.model_dump() for u in req.enemy_squad] if req.enemy_squad else [
        {"name": "AEGIS-V1", "frame": "heavy", "cpu": "tactical", "weapon": "pz", "sub": "emp", "engine": "pivot", "ai": [[{"c1": {"type": "always"}, "c2": {"type": "none"}, "target": "nearest_enemy", "action": "attack_main"}], [], []]},
        {"name": "PYRO-V2", "frame": "radiator", "cpu": "tactical", "weapon": "fl", "sub": "coolant", "engine": "assault", "ai": [[{"c1": {"type": "always"}, "c2": {"type": "none"}, "target": "nearest_enemy", "action": "move_approach"}], [], []]},
        {"name": "PULSE-V3", "frame": "standard", "cpu": "tactical", "weapon": "ps", "sub": "jammer", "engine": "strafe", "ai": [[{"c1": {"type": "always"}, "c2": {"type": "none"}, "target": "lowest_hp_enemy", "action": "attack_main"}], [], []]},
    ]

    sim = simulate_battle(squad_dicts, enemy_dicts, game_mode=req.game_mode, seed=req.seed)
    if sim["winner"] != "A":
        raise HTTPException(status_code=422, detail={"message": "VICTORY_NOT_VERIFIED", "simulation": sim})

    squad_hash = hashlib.sha256(json.dumps(squad_dicts, sort_keys=True).encode("utf-8")).hexdigest()[:12]
    now = time.time()

    conn = get_conn()
    try:
        conn.execute(
            """
            INSERT INTO records (stage_id, player_name, clear_time, total_weight, total_cpu, seed, squad_hash, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (req.stage_id, req.player_name.strip(), sim["elapsed"], tot_w_all, tot_cpu_all, req.seed, squad_hash, now),
        )
        if req.stage_id.startswith("puzzle_"):
            pid = req.stage_id.replace("puzzle_", "", 1)
            conn.execute("UPDATE puzzles SET clears = clears + 1 WHERE id = ?", (pid,))
        conn.commit()
    finally:
        conn.close()

    return {
        "verified": True,
        "simulation": sim,
        "record": {
            "stage_id": req.stage_id,
            "player_name": req.player_name.strip(),
            "clear_time": sim["elapsed"],
            "total_weight": tot_w_all,
            "total_cpu": tot_cpu_all,
            "squad_hash": squad_hash,
        },
    }


@app.get("/api/records/{stage_id}")
def get_records(stage_id: str) -> Dict[str, Any]:
    conn = get_conn()
    try:
        fastest = [dict(r) for r in conn.execute(
            "SELECT * FROM records WHERE stage_id = ? ORDER BY clear_time ASC, total_weight ASC LIMIT 10",
            (stage_id,),
        ).fetchall()]
        lightest = [dict(r) for r in conn.execute(
            "SELECT * FROM records WHERE stage_id = ? ORDER BY total_weight ASC, clear_time ASC LIMIT 10",
            (stage_id,),
        ).fetchall()]
        min_cpu = [dict(r) for r in conn.execute(
            "SELECT * FROM records WHERE stage_id = ? ORDER BY total_cpu ASC, clear_time ASC LIMIT 10",
            (stage_id,),
        ).fetchall()]
    finally:
        conn.close()
    return {"stage_id": stage_id, "fastest": fastest, "lightest": lightest, "min_cpu": min_cpu}


@app.post("/api/puzzles")
def create_puzzle(req: PuzzleCreateRequest) -> Dict[str, Any]:
    enemy_dicts = [u.model_dump() for u in req.enemy_squad]
    for u in enemy_dicts:
        ok, reason, _, _, _ = validate_unit_spec(u)
        if not ok:
            raise HTTPException(status_code=400, detail=f"INVALID_ENEMY_UNIT:{reason}")

    pid = hashlib.sha1(f"{req.title}:{time.time()}".encode("utf-8")).hexdigest()[:8]
    now = time.time()
    conn = get_conn()
    try:
        conn.execute(
            """
            INSERT INTO puzzles (id, title, creator, game_mode, enemy_squad_json, par_time, clears, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (pid, req.title.strip(), req.creator.strip(), req.game_mode, json.dumps(enemy_dicts), req.par_time, now),
        )
        conn.commit()
    finally:
        conn.close()
    return {"id": pid, "title": req.title.strip(), "creator": req.creator.strip(), "game_mode": req.game_mode, "par_time": req.par_time}


@app.get("/api/puzzles")
def list_puzzles() -> Dict[str, Any]:
    conn = get_conn()
    try:
        rows = conn.execute("SELECT * FROM puzzles ORDER BY created_at DESC LIMIT 30").fetchall()
    finally:
        conn.close()
    puzzles = []
    for r in rows:
        d = dict(r)
        d["enemy_squad"] = json.loads(d.pop("enemy_squad_json"))
        puzzles.append(d)
    return {"puzzles": puzzles}
