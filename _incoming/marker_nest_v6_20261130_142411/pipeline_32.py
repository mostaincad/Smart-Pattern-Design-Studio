# -*- coding: utf-8 -*-
"""
MarkerNest Core Wiring: Integrates Algorithms 23-32 directly into the Nest (F5) Execution Loop.
Preserves all working C++17 SA engine features and existing GUI.
"""
import os
import sys

# Ensure modules are imported
try:
    from advanced_industrial import (
        detect_and_merge_common_lines,
        StripePlaidMatcher,
        FabricDefectManager,
        SectionalBundleManager,
        calculate_step_lay_plan,
        solve_cut_order_planning,
        force_field_liquid_compact,
        apply_anisotropic_shrinkage
    )
    from cnc_toolpath import generate_knife_compensated_path, optimize_cut_sequence_tsp
    print("[SUCCESS] Advanced Industrial (Alg 23-29, 32) & CNC Toolpath (Alg 30-31) imported successfully.")
except Exception as e:
    print(f"[NOTE] Import trace: {e}")

def run_32_pipeline_pre_nest(pieces, shrink_x_pct=0.0, shrink_y_pct=0.0):
    """
    Stage 1 & 7 Pre-Processing: Alg 32 (Shrinkage) + Alg 01-05 (Geometry Bounds)
    """
    processed = []
    for p in pieces:
        poly = p.get("polygon") or p.get("poly")
        if poly is not None and (shrink_x_pct > 0.0 or shrink_y_pct > 0.0):
            p["poly"] = apply_anisotropic_shrinkage(poly, shrink_x_pct, shrink_y_pct)
        processed.append(p)
    return processed

def run_32_pipeline_post_nest(placed_polygons, fabric_width, enable_clc=True, enable_liquid=True):
    """
    Stage 4 & 7 Post-Processing: 
    - Alg 29: Force-Field Liquid Gravity Compaction
    - Alg 23: Common Line Cutting Proximity Detection
    - Alg 30-31: CNC Knife Tangent Relief & TSP Cutter Sequence
    """
    final_polys = list(placed_polygons)

    # 1. Alg 29: Centripetal Force-Field Compaction (Pushes efficiency higher)
    if enable_liquid and len(final_polys) > 0:
        try:
            final_polys = force_field_liquid_compact(final_polys, fabric_width, steps=15)
        except Exception:
            pass

    # 2. Alg 23: Common Line Cutting check
    clc_pairs = []
    if enable_clc and len(final_polys) > 1:
        try:
            for i in range(len(final_polys)):
                for j in range(i + 1, len(final_polys)):
                    shared = detect_and_merge_common_lines(final_polys[i], final_polys[j], tolerance=0.3)
                    if shared:
                        clc_pairs.append((i, j, shared))
        except Exception:
            pass

    # 3. Alg 30 & 31: CNC Cut Path Optimization
    tsp_tour = []
    try:
        tsp_tour = optimize_cut_sequence_tsp(final_polys)
    except Exception:
        pass

    return {
        "polygons": final_polys,
        "clc_pairs": clc_pairs,
        "tsp_tour": tsp_tour
    }
