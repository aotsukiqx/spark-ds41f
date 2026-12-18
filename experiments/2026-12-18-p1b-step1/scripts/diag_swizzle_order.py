# SPDX-License-Identifier: Apache-2.0
"""B3: baseline rasterization2DRow(panel=4) mapping and candidate tile panels."""

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

import torch
from common import EXPERTS, ROWS, TOPK, write_json


def rasterization2d_row(block_idx, panel_width, grid_x, grid_y):
    panel_size = panel_width * grid_x
    panel_offset = block_idx % panel_size
    panel_idx = block_idx // panel_size
    total_panel = (grid_x * grid_y + panel_size - 1) // panel_size
    stride = panel_width if panel_idx + 1 < total_panel else (grid_x * grid_y - panel_idx * panel_size) // grid_x
    col = (
        grid_x - 1 - panel_offset // stride
        if (panel_idx & 1)
        else panel_offset // stride
    )
    row = panel_offset % stride + panel_idx * panel_width
    return col, row


def main():
    ids_cpu = torch.load("/work/out/baseline.pt", map_location="cpu", weights_only=False)[
        "topk_ids"
    ].to(torch.int64)
    res = {}
    # Baseline grid: x = 40 bands, y = 1911 tiles, panel=4
    grid_x, grid_y = 40, 1911
    first = [rasterization2d_row(i, 4, grid_x, grid_y) for i in range(16)]
    res["baseline_first_16_block_to_(band,tile)"] = first
    res["baseline_distinct_first_16"] = len(set(first))
    # Candidate A1: one band in flight -> grid x = 1
    identity_ok = True
    seen = []
    for nt in (392, 398, 391, 403):
        for i in range(nt):
            col, row = rasterization2d_row(i, 4, 1, nt)
            if col != 0 or row != i:
                identity_ok = False
            if len(seen) < 8:
                seen.append((col, row, i))
    res["a1_grid_x_1_identity"] = identity_ok
    res["a1_first_8"] = seen

    # Panel-of-4 expert homogeneity in the slot layout (same as candidate order)
    phases = []
    for k in range(TOPK):
        flat = ids_cpu[:, k]
        order = torch.argsort(flat, stable=True)
        counts = torch.bincount(flat, minlength=EXPERTS).tolist()
        experts = []
        off = 0
        for e, cnt in enumerate(counts):
            if cnt == 0:
                continue
            off += cnt
            ntile = (cnt + 63) // 64
            experts.extend([e] * ntile)
        panels = [experts[i : i + 4] for i in range(0, len(experts), 4)]
        same = sum(1 for p in panels if len(set(p)) == 1)
        phases.append(
            {
                "phase": k,
                "tiles": len(experts),
                "panels_of_4": len(panels),
                "panels_all_same_expert": same,
                "same_expert_panel_frac": round(same / len(panels), 4),
            }
        )
    res["slot_layout_panels_of_4"] = phases
    res["slot_layout_same_expert_panel_frac_overall"] = round(
        sum(p["panels_all_same_expert"] for p in phases)
        / sum(p["panels_of_4"] for p in phases),
        4,
    )
    print("baseline first 16:", first)
    print("a1 identity:", identity_ok)
    print("panel stats:", phases)
    write_json("step1_diag_swizzle_order.json", res)


if __name__ == "__main__":
    main()
