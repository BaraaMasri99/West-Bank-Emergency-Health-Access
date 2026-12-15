"""Render presentation figures from saved SCRUM-11 GeoJSON results."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from mpl_toolkits.axes_grid1.inset_locator import inset_axes
from shapely.geometry import shape


ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs/scrum-11/figures"


def load(relative):
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


def lines(relative):
    result = []
    for feature in load(relative)["features"]:
        geom = shape(feature["geometry"])
        if geom.geom_type == "LineString":
            result.append(list(geom.coords))
        elif geom.geom_type == "MultiLineString":
            result.extend(list(line.coords) for line in geom.geoms)
    return result


def add_lines(ax, relative, color, width, alpha=1, zorder=1):
    collection = LineCollection(lines(relative), colors=color, linewidths=width, alpha=alpha, zorder=zorder)
    ax.add_collection(collection)


def save(ax, fig, name):
    ax.set_aspect("equal", adjustable="datalim")
    ax.set_xlabel("Longitude (WGS84)")
    ax.set_ylabel("Latitude (WGS84)")
    fig.savefig(OUT / name, dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def coverage():
    fig, ax = plt.subplots(figsize=(9, 12))
    add_lines(ax, "data/processed/scenario_3/service_area_30_min.geojson", "#b8dce7", 0.45, 0.9)
    add_lines(ax, "data/processed/scenario_3/service_area_20_min.geojson", "#4ca4b8", 0.56, 0.9, 2)
    add_lines(ax, "data/processed/scenario_3/service_area_10_min.geojson", "#12627a", 0.7, 0.9, 3)
    colours = {"within_10_min": "#12627a", "within_20_min": "#4ca4b8", "within_30_min": "#a7d4e0", "over_30_min": "#df8a32", "unreachable": "#c94750", "unassessed_snap_too_far": "#777777"}
    points = load("data/processed/scenario_3/community_coverage_points.geojson")["features"]
    for band, color in colours.items():
        selected = [p for p in points if p["properties"]["coverage_band"] == band]
        ax.scatter([p["geometry"]["coordinates"][0] for p in selected], [p["geometry"]["coordinates"][1] for p in selected], s=8 if band.startswith("within") else 20, color=color, zorder=5, label=f"{band.replace('_',' ')} ({len(selected)})", edgecolors="white", linewidths=0.2)
    centres = load("data/processed/scenario_3/provisional_centres.geojson")["features"]
    ax.scatter([p["geometry"]["coordinates"][0] for p in centres], [p["geometry"]["coordinates"][1] for p in centres], marker="+", s=14, color="#172b4d", linewidths=0.65, zorder=4, label=f"Provisional centres ({len(centres)})")
    ax.set_title("Estimated emergency access — baseline\nReachable road portions within 10 / 20 / 30 minutes", fontweight="bold")
    ax.legend(loc="lower left", bbox_to_anchor=(1.01, 0.02), fontsize=8, framealpha=0.95)
    ax.text(0.01, 0.01, "Provisional: unverified centre availability, speed and road direction.\nGrey points exceed 500 m. Red points have no route.", transform=ax.transAxes, fontsize=8, bbox={"facecolor":"white", "alpha":0.95, "edgecolor":"#cccccc"})
    save(ax, fig, "01_estimated_coverage.png")


def closure():
    summary = load("data/processed/scenario_4/closure_summary.json")
    sample = summary["example_route_same_facility"]
    fig, ax = plt.subplots(figsize=(11, 8))
    baseline = "data/processed/scenario_4/baseline_example_route.geojson"
    detour = "data/processed/scenario_4/detour_example_route.geojson"
    closed = "data/processed/scenario_4/selected_closed_segment.geojson"
    add_lines(ax, "data/processed/scenario_3/service_area_30_min.geojson", "#d9dddf", 0.35, 0.65)
    add_lines(ax, baseline, "#12708a", 3.2, 0.95, 3)
    add_lines(ax, detour, "#a7337f", 2.0, 0.95, 4)
    add_lines(ax, closed, "#d83939", 3.5, 1, 5)
    all_coords = [coord for path in lines(baseline) + lines(detour) for coord in path]
    xs, ys = [p[0] for p in all_coords], [p[1] for p in all_coords]
    pad_x = max(0.005, (max(xs)-min(xs))*0.12)
    pad_y = max(0.005, (max(ys)-min(ys))*0.12)
    ax.set_xlim(min(xs)-pad_x, max(xs)+pad_x)
    ax.set_ylim(min(ys)-pad_y, max(ys)+pad_y)
    segment_coords = [coord for path in lines(closed) for coord in path]
    cx = sum(point[0] for point in segment_coords) / len(segment_coords)
    cy = sum(point[1] for point in segment_coords) / len(segment_coords)
    inset = inset_axes(ax, width="38%", height="38%", loc="upper left", borderpad=1.3)
    add_lines(inset, "data/processed/scenario_3/service_area_30_min.geojson", "#dddddd", 0.5, 0.7)
    add_lines(inset, baseline, "#12708a", 3, 0.95, 3)
    add_lines(inset, detour, "#a7337f", 2.4, 0.95, 4)
    add_lines(inset, closed, "#d83939", 4, 1, 5)
    inset.set_xlim(cx - 0.003, cx + 0.003)
    inset.set_ylim(cy - 0.003, cy + 0.003)
    inset.set_aspect("equal")
    inset.set_xticks([])
    inset.set_yticks([])
    inset.set_title("Closed segment detail", fontsize=9)
    from matplotlib.lines import Line2D
    ax.legend(handles=[Line2D([0],[0],color="#12708a",lw=3,label="Baseline route"), Line2D([0],[0],color="#a7337f",lw=2,label="Hypothetical detour"), Line2D([0],[0],color="#d83939",lw=3,label="Hypothetical closed segment")], loc="upper right")
    ax.set_title(f"Hypothetical closure {summary['closure']['virtual_closure_id']} — route to the same provisional centre\n{sample['community_name']}  {sample['delta_length_m']:+.2f} m, {sample['delta_time_min']:+.3f} min", fontweight="bold")
    ax.text(0.01, 0.01, "Synthetic closure; not an observed current blockage.\nTravel times exclude access to the road node.", transform=ax.transAxes, fontsize=9, bbox={"facecolor":"white", "alpha":0.9, "edgecolor":"#cccccc"})
    save(ax, fig, "02_hypothetical_closure_detour.png")


def comparison():
    summary = load("data/processed/scenario_4/closure_summary.json")
    fig, ax = plt.subplots(figsize=(9, 5))
    thresholds = [10,20,30]
    before = [summary["baseline"][f"within_{x}_min_communities"] for x in thresholds]
    after = [summary["after_closure"][f"within_{x}_min_communities"] for x in thresholds]
    bars1 = ax.bar([x-1.6 for x in thresholds], before, width=3.2, color="#12627a", label="Baseline")
    bars2 = ax.bar([x+1.6 for x in thresholds], after, width=3.2, color="#b14386", label=summary["closure"]["virtual_closure_id"])
    ax.bar_label(bars1, padding=3)
    ax.bar_label(bars2, padding=3)
    ax.set_xticks(thresholds, [f"Within {x} min" for x in thresholds])
    ax.set_ylim(0, 850)
    ax.set_ylabel("Communities reached")
    ax.set_title("Coverage before and after closure\nCommunity counts by access time", fontweight="bold")
    ax.legend()
    fig.text(0.01, 0.01, "Estimated times; synthetic closure. Points beyond 500 m excluded.", fontsize=8)
    fig.savefig(OUT / "03_coverage_before_after.png", dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    coverage()
    closure()
    comparison()
    print(OUT)
