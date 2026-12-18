# SPDX-License-Identifier: Apache-2.0
"""B1 tile-layout statistics for the slot-major band schedule."""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

import torch
from common import EXPERTS, HIDDEN, ROWS, TOPK, write_json


def slot_layout_stats(ids_cpu, block_m):
    phases = []
    total_pairs = 0
    total_tiles = 0
    for k in range(TOPK):
        flat = ids_cpu[:, k].to(torch.int64)
        counts = torch.bincount(flat, minlength=EXPERTS).tolist()
        active = [c for c in counts if c > 0]
        tiles = sum((c + block_m - 1) // block_m for c in active)
        padded = tiles * block_m
        live = int(sum(active))
        # exact per-tile live-row distribution
        tile_lives = []
        for c in active:
            rem = c
            while rem > 0:
                tile_lives.append(min(rem, block_m))
                rem -= block_m
        hist = {
            "le16": sum(1 for x in tile_lives if x <= 16),
            "le32": sum(1 for x in tile_lives if x <= 32),
            "le48": sum(1 for x in tile_lives if x <= 48),
            "full": sum(1 for x in tile_lives if x == block_m),
        }
        phases.append(
            {
                "phase": k,
                "active_expert_pairs": len(active),
                "live_routes": live,
                "tiles": tiles,
                "capacity_rows": padded,
                "padding_rows": padded - live,
                "padding_frac": round(1.0 - live / padded, 4),
                "max_routes_one_expert": int(max(active)),
                "max_tiles_one_expert": int(
                    max((c + block_m - 1) // block_m for c in active)
                ),
                "tile_live_rows": hist,
            }
        )
        total_pairs += len(active)
        total_tiles += tiles
    live_total = sum(p["live_routes"] for p in phases)
    cap_total = total_tiles * block_m
    # dispatch (expert-major, all six slots merged per expert), as baseline down
    flat = ids_cpu.reshape(-1)
    counts = torch.bincount(flat, minlength=EXPERTS).tolist()
    active = [c for c in counts if c > 0]
    dispatch_live_tiles = sum((c + block_m - 1) // block_m for c in active)
    dispatch_cap_live = dispatch_live_tiles * block_m
    return {
        "block_m": block_m,
        "phases": phases,
        "total_active_expert_pairs": total_pairs,
        "uniform_expert_x_topk_pairs": EXPERTS * TOPK,
        "total_live_routes": live_total,
        "total_tiles": total_tiles,
        "capacity_rows": cap_total,
        "padding_frac_vs_capacity": round(1.0 - live_total / cap_total, 4),
        "dispatch_layout_live_tiles": dispatch_live_tiles,
        "dispatch_layout_live_capacity": dispatch_cap_live,
        "dispatch_layout_padding_frac": round(
            1.0 - live_total / dispatch_cap_live, 4
        ),
        "slot_vs_dispatch_tile_ratio": round(
            total_tiles / dispatch_live_tiles, 4
        ),
    }


def main():
    base = torch.load("/work/out/baseline.pt", map_location="cpu", weights_only=False)
    ids_cpu = base["topk_ids"].to(torch.int64)
    out = {}
    for bm in (64, 128):
        out[f"block_m_{bm}"] = slot_layout_stats(ids_cpu, bm)
        s = out[f"block_m_{bm}"]
        print(
            "block_m",
            bm,
            "active_pairs",
            s["total_active_expert_pairs"],
            "tiles",
            s["total_tiles"],
            "capacity",
            s["capacity_rows"],
            "pad_frac",
            s["padding_frac_vs_capacity"],
            "dispatch_tiles",
            s["dispatch_layout_live_tiles"],
            "ratio",
            s["slot_vs_dispatch_tile_ratio"],
            flush=True,
        )
        for p in s["phases"]:
            print(
                " phase",
                p["phase"],
                "pairs",
                p["active_expert_pairs"],
                "tiles",
                p["tiles"],
                "live",
                p["live_routes"],
                "pad",
                p["padding_frac"],
                "tile_lives",
                p["tile_live_rows"],
                flush=True,
            )
    write_json("step1_layout_stats.json", out)


if __name__ == "__main__":
    main()
