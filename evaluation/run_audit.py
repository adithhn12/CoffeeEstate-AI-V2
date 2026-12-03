"""
Comprehensive Model Accuracy, Evaluation & Performance Audit
============================================================
Read-only audit of Coffee Estate AI (Faster R-CNN ResNet50-FPN primary model)
using the held-out 20% validation split (1,667 images, seed=42).

Outputs saved to evaluation/:
  - audit_results.json
  - confusion_matrix.png
  - class_metrics.png
  - ripeness_error_and_counting.png
  - performance_benchmarks.png
  - robustness_analysis.png
"""

import os
import sys
import json
import time
import math
from pathlib import Path
from typing import Dict, List, Any, Tuple

import cv2
import numpy as np
import torch
import torchvision.ops
import torchvision.transforms.functional as TF
from torch.utils.data import DataLoader
from PIL import Image
import psutil
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ml.dataset_frcnn import build_datasets, collate_fn, NUM_CLASSES, CLASS_NAMES
from ml.model_frcnn import build_fasterrcnn, load_checkpoint
from ml.metrics import evaluate_detections, box_iou_numpy

EVAL_DIR = ROOT / "evaluation"
EVAL_DIR.mkdir(parents=True, exist_ok=True)

# 1-indexed class names for FRCNN (1..5), 0 = Background
FRCNN_CLASS_NAMES = {i + 1: name for i, name in CLASS_NAMES.items()}
SHORT_NAMES = {
    1: "Overripe\n(Brown)",
    2: "Unripe\n(Green)",
    3: "Occluded\n(Unsure)",
    4: "Ripe\n(Red)",
    5: "Semi-ripe\n(Yellow)",
}
SHORT_NAMES_FLAT = {
    1: "Overripe (Brown)",
    2: "Unripe (Green)",
    3: "Occluded (Unsure)",
    4: "Ripe (Red)",
    5: "Semi-ripe (Yellow)",
}


def compute_confusion_matrix(
    predictions: List[Dict[str, Any]],
    targets: List[Dict[str, Any]],
    num_fg_classes: int = 5,
    conf_thresh: float = 0.25,
    iou_thresh: float = 0.50,
) -> np.ndarray:
    """
    Compute (num_fg_classes + 1) x (num_fg_classes + 1) confusion matrix.
    Rows = Ground Truth (0..4 = classes 1..5, 5 = Background / False Positive)
    Cols = Predicted   (0..4 = classes 1..5, 5 = Background / Missed FN)
    Uses class-agnostic greedy IoU matching sorted by confidence descending
    so cross-class confusions (e.g., red vs yellow) are captured accurately.
    """
    cm = np.zeros((num_fg_classes + 1, num_fg_classes + 1), dtype=np.int64)
    bg_idx = num_fg_classes  # index 5

    for pred, tgt in zip(predictions, targets):
        p_boxes = pred["boxes"].numpy()
        p_scores = pred["scores"].numpy()
        p_labels = pred["labels"].numpy()

        keep = p_scores >= conf_thresh
        p_boxes = p_boxes[keep]
        p_scores = p_scores[keep]
        p_labels = p_labels[keep]

        t_boxes = tgt["boxes"].numpy()
        t_labels = tgt["labels"].numpy()

        # Sort predictions by confidence descending
        order = np.argsort(-p_scores)
        matched_gt = set()

        for idx in order:
            pb = p_boxes[idx]
            pl = int(p_labels[idx]) - 1  # 0..4
            best_iou = 0.0
            best_gt = -1
            for g_idx in range(len(t_boxes)):
                if g_idx in matched_gt:
                    continue
                iou = box_iou_numpy(pb, t_boxes[g_idx])
                if iou > best_iou:
                    best_iou = iou
                    best_gt = g_idx

            if best_iou >= iou_thresh and best_gt != -1:
                tl = int(t_labels[best_gt]) - 1  # 0..4
                cm[tl, pl] += 1
                matched_gt.add(best_gt)
            else:
                # False positive (GT is Background)
                cm[bg_idx, pl] += 1

        # Unmatched ground truths -> False Negative (Pred is Background)
        for g_idx in range(len(t_boxes)):
            if g_idx not in matched_gt:
                tl = int(t_labels[g_idx]) - 1
                cm[tl, bg_idx] += 1

    return cm


def analyze_ripeness_and_counting(
    predictions: List[Dict[str, Any]],
    targets: List[Dict[str, Any]],
    conf_thresh: float = 0.25,
) -> Dict[str, Any]:
    """
    Per-image ripeness percentage accuracy, MAE, and fruit counting accuracy.
    Also checks VisionService branch-mode validation guard rejection rate.
    """
    gt_counts_all = {1: [], 2: [], 3: [], 4: [], 5: []}
    pred_counts_all = {1: [], 2: [], 3: [], 4: [], 5: []}

    gt_totals, pred_totals = [], []
    guard_rejected = 0
    guard_reasons = {"total_lt_8": 0, "evaluable_0": 0, "mean_conf_lt_055": 0}

    # Ripeness percentages (total denominator & evaluable denominator)
    cat_pct_errors_total = {1: [], 2: [], 3: [], 4: [], 5: []}
    cat_pct_errors_eval = {1: [], 2: [], 4: [], 5: []}  # excludes class 3 (low_vis)
    score_errors = []

    for pred, tgt in zip(predictions, targets):
        p_scores = pred["scores"].numpy()
        p_labels = pred["labels"].numpy()
        keep = p_scores >= conf_thresh
        p_scores_k = p_scores[keep]
        p_labels_k = p_labels[keep]

        t_labels = tgt["labels"].numpy()

        g_c = {c: int(np.sum(t_labels == c)) for c in range(1, 6)}
        p_c = {c: int(np.sum(p_labels_k == c)) for c in range(1, 6)}

        for c in range(1, 6):
            gt_counts_all[c].append(g_c[c])
            pred_counts_all[c].append(p_c[c])

        g_tot = sum(g_c.values())
        p_tot = sum(p_c.values())
        gt_totals.append(g_tot)
        pred_totals.append(p_tot)

        # VisionService branch guard check
        p_eval = p_c[1] + p_c[2] + p_c[4] + p_c[5]
        mean_conf = float(np.mean(p_scores_k)) if len(p_scores_k) > 0 else 0.0
        if p_tot < 8 or p_eval == 0 or mean_conf < 0.55:
            guard_rejected += 1
            if p_tot < 8:
                guard_reasons["total_lt_8"] += 1
            if p_eval == 0:
                guard_reasons["evaluable_0"] += 1
            if mean_conf < 0.55:
                guard_reasons["mean_conf_lt_055"] += 1

        # Percentages (total denominator) only for images with >= 1 GT cherry
        if g_tot > 0:
            for c in range(1, 6):
                g_pct = (g_c[c] / g_tot) * 100.0
                p_pct = (p_c[c] / p_tot) * 100.0 if p_tot > 0 else 0.0
                cat_pct_errors_total[c].append(abs(p_pct - g_pct))

        # Evaluable percentages & plant_ripeness_score
        g_eval = g_c[1] + g_c[2] + g_c[4] + g_c[5]
        if g_eval > 0:
            for c in [1, 2, 4, 5]:
                g_epct = (g_c[c] / g_eval) * 100.0
                p_epct = (p_c[c] / p_eval) * 100.0 if p_eval > 0 else 0.0
                cat_pct_errors_eval[c].append(abs(p_epct - g_epct))

            g_red_epct = (g_c[4] / g_eval) * 100.0
            g_yel_epct = (g_c[5] / g_eval) * 100.0
            g_score = min(100, round(g_red_epct * 1.0 + g_yel_epct * 0.45))

            p_red_epct = (p_c[4] / p_eval) * 100.0 if p_eval > 0 else 0.0
            p_yel_epct = (p_c[5] / p_eval) * 100.0 if p_eval > 0 else 0.0
            p_score = min(100, round(p_red_epct * 1.0 + p_yel_epct * 0.45))
            score_errors.append(abs(p_score - g_score))

    gt_arr = np.array(gt_totals, dtype=np.float64)
    pred_arr = np.array(pred_totals, dtype=np.float64)
    count_diff = pred_arr - gt_arr
    count_mae = float(np.mean(np.abs(count_diff)))
    count_rmse = float(np.sqrt(np.mean(count_diff ** 2)))
    count_bias = float(np.mean(count_diff))
    pearson_r = float(np.corrcoef(gt_arr, pred_arr)[0, 1]) if np.std(gt_arr) > 0 and np.std(pred_arr) > 0 else 0.0

    return {
        "total_gt_cherries": int(np.sum(gt_arr)),
        "total_pred_cherries": int(np.sum(pred_arr)),
        "overall_count_ratio": round(float(np.sum(pred_arr) / max(1, np.sum(gt_arr))), 4),
        "per_image_count_mae": round(count_mae, 4),
        "per_image_count_rmse": round(count_rmse, 4),
        "per_image_count_bias": round(count_bias, 4),
        "count_pearson_r": round(pearson_r, 4),
        "gt_totals_list": gt_totals,
        "pred_totals_list": pred_totals,
        "gt_class_totals": {SHORT_NAMES_FLAT[c]: int(sum(gt_counts_all[c])) for c in range(1, 6)},
        "pred_class_totals": {SHORT_NAMES_FLAT[c]: int(sum(pred_counts_all[c])) for c in range(1, 6)},
        "category_pct_mae_total_denom": {
            SHORT_NAMES_FLAT[c]: round(float(np.mean(cat_pct_errors_total[c])), 2)
            for c in range(1, 6)
        },
        "overall_pct_mae_total_denom": round(
            float(np.mean([np.mean(cat_pct_errors_total[c]) for c in range(1, 6)])), 2
        ),
        "category_pct_mae_eval_denom": {
            SHORT_NAMES_FLAT[c]: round(float(np.mean(cat_pct_errors_eval[c])), 2)
            for c in [1, 2, 4, 5]
        },
        "overall_pct_mae_eval_denom": round(
            float(np.mean([np.mean(cat_pct_errors_eval[c]) for c in [1, 2, 4, 5]])), 2
        ),
        "plant_ripeness_score_mae": round(float(np.mean(score_errors)), 2),
        "branch_guard_rejected_count": guard_rejected,
        "branch_guard_rejected_pct": round((guard_rejected / len(targets)) * 100.0, 2),
        "branch_guard_reasons": guard_reasons,
    }


def test_tiling_and_duplicates(model, val_ds, device, num_samples: int = 30) -> Dict[str, Any]:
    """
    Tests VisionService._analyze_whole_plant tiling (640x640, stride=512) and
    _reconcile_tile_duplicates (class-aware NMS IoU=0.45) on upscaled validation images
    (simulating 1280x960 whole-plant canopy images requiring 6 tiles).
    """
    tile_size = 640
    stride = 512
    conf_thresh = 0.20 * 0.8  # whole_plant default: 0.20 * 0.8 = 0.16

    single_pass_counts = []
    tiled_raw_counts = []
    tiled_nms_counts = []
    cross_class_overlaps = 0
    same_class_suppressed = 0

    indices = np.linspace(0, len(val_ds) - 1, num_samples, dtype=int)

    for idx in indices:
        img_path = val_ds.image_paths[idx]
        img_bgr = cv2.imread(str(img_path))
        if img_bgr is None:
            continue
        # Upscale 2x to trigger multi-tile grid (typically 1280x960 -> 6 tiles)
        proc_img = cv2.resize(img_bgr, (1280, 960), interpolation=cv2.INTER_LINEAR)
        proc_h, proc_w = proc_img.shape[:2]

        # Single-pass Faster R-CNN on 1280x960
        img_rgb = cv2.cvtColor(proc_img, cv2.COLOR_BGR2RGB)
        t_in = TF.to_tensor(Image.fromarray(img_rgb)).unsqueeze(0).to(device)
        with torch.no_grad():
            out = model(t_in)[0]
        sp_keep = out["scores"].cpu() >= conf_thresh
        single_pass_counts.append(int(sp_keep.sum().item()))

        # Tiled pass
        xs = sorted(list(set(list(range(0, proc_w - tile_size + 1, stride)) + [proc_w - tile_size])))
        ys = sorted(list(set(list(range(0, proc_h - tile_size + 1, stride)) + [proc_h - tile_size])))

        all_boxes = []
        for y in ys:
            for x in xs:
                crop = proc_img[y:y + tile_size, x:x + tile_size]
                c_rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
                c_t = TF.to_tensor(Image.fromarray(c_rgb)).unsqueeze(0).to(device)
                with torch.no_grad():
                    tout = model(c_t)[0]
                b_t = tout["boxes"].cpu()
                s_t = tout["scores"].cpu()
                l_t = tout["labels"].cpu()
                for i in range(len(s_t)):
                    sc = float(s_t[i].item())
                    if sc < conf_thresh:
                        continue
                    x1, y1, x2, y2 = b_t[i].tolist()
                    all_boxes.append([x1 + x, y1 + y, x2 + x, y2 + y, sc, int(l_t[i].item()) - 1])

        tiled_raw_counts.append(len(all_boxes))

        # Exact _reconcile_tile_duplicates logic
        if all_boxes:
            b_t = torch.tensor([[b[0], b[1], b[2], b[3]] for b in all_boxes], dtype=torch.float32)
            s_t = torch.tensor([b[4] for b in all_boxes], dtype=torch.float32)
            c_t = torch.tensor([b[5] for b in all_boxes], dtype=torch.float32)
            max_coord = float(max(proc_w, proc_h) + 1000)
            shifted = b_t + c_t.unsqueeze(1) * max_coord
            keep_idx = torchvision.ops.nms(shifted, s_t, iou_threshold=0.45).tolist()
            reconciled = [all_boxes[i] for i in keep_idx]
        else:
            reconciled = []

        tiled_nms_counts.append(len(reconciled))
        same_class_suppressed += (len(all_boxes) - len(reconciled))

        # Check how many surviving boxes overlap with IoU >= 0.45 but different class_id
        for i in range(len(reconciled)):
            for j in range(i + 1, len(reconciled)):
                if reconciled[i][5] != reconciled[j][5]:
                    if box_iou_numpy(np.array(reconciled[i][:4]), np.array(reconciled[j][:4])) >= 0.45:
                        cross_class_overlaps += 1

    return {
        "samples_tested": len(single_pass_counts),
        "test_resolution": "1280x960 (6 tiles of 640x640, stride=512)",
        "mean_single_pass_count": round(float(np.mean(single_pass_counts)), 2),
        "mean_tiled_raw_count": round(float(np.mean(tiled_raw_counts)), 2),
        "mean_tiled_post_nms_count": round(float(np.mean(tiled_nms_counts)), 2),
        "mean_duplicates_suppressed_per_img": round(same_class_suppressed / max(1, len(single_pass_counts)), 2),
        "cross_class_overlapping_duplicates_surviving_nms": cross_class_overlaps,
    }


def run_benchmarks(model, sample_img_bgr: np.ndarray, device: torch.device) -> List[Dict[str, Any]]:
    """
    Benchmark preprocessing, tiling, model inference, postprocessing/NMS,
    total time, throughput, CPU%, Peak RAM, and Peak GPU VRAM across 4 resolutions.
    """
    configs = [
        {"name": "640x480 (Branch)", "w": 640, "h": 480, "tiled": False},
        {"name": "1280x720 (Branch HD)", "w": 1280, "h": 720, "tiled": False},
        {"name": "1920x1080 (Whole-Plant)", "w": 1920, "h": 1080, "tiled": True},
        {"name": "2560x1920 (Whole-Plant Max)", "w": 2560, "h": 1920, "tiled": True},
    ]

    proc = psutil.Process(os.getpid())
    results = []

    for cfg in configs:
        img = cv2.resize(sample_img_bgr, (cfg["w"], cfg["h"]), interpolation=cv2.INTER_LINEAR)

        # Warmup
        for _ in range(2):
            t_in = TF.to_tensor(Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))).unsqueeze(0).to(device)
            with torch.no_grad():
                _ = model(t_in)
            if device.type == "cuda":
                torch.cuda.synchronize()

        if device.type == "cuda":
            torch.cuda.reset_peak_memory_stats(device)

        prep_times, tile_times, inf_times, post_times, tot_times = [], [], [], [], []
        tile_counts = 1
        cpu_samples = []
        proc.cpu_percent(interval=None)  # reset

        iters = 8
        for _ in range(iters):
            t_start = time.perf_counter()

            # Preprocessing
            t0 = time.perf_counter()
            if not cfg["tiled"]:
                img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
                pil_img = Image.fromarray(img_rgb)
                img_tensor = TF.to_tensor(pil_img).unsqueeze(0).to(device)
                t1 = time.perf_counter()
                prep_times.append((t1 - t0) * 1000)
                tile_times.append(0.0)

                # Inference
                t2 = time.perf_counter()
                with torch.no_grad():
                    out = model(img_tensor)[0]
                if device.type == "cuda":
                    torch.cuda.synchronize()
                t3 = time.perf_counter()
                inf_times.append((t3 - t2) * 1000)

                # Postprocessing
                t4 = time.perf_counter()
                boxes = out["boxes"].cpu()
                scores = out["scores"].cpu()
                labels = out["labels"].cpu()
                keep = scores >= 0.25
                _ = boxes[keep], labels[keep]
                t5 = time.perf_counter()
                post_times.append((t5 - t4) * 1000)
            else:
                # Whole-plant tiling
                t1 = time.perf_counter()
                prep_times.append((t1 - t0) * 1000)

                tt0 = time.perf_counter()
                tile_size, stride = 640, 512
                proc_w, proc_h = cfg["w"], cfg["h"]
                xs = sorted(list(set(list(range(0, proc_w - tile_size + 1, stride)) + [proc_w - tile_size])))
                ys = sorted(list(set(list(range(0, proc_h - tile_size + 1, stride)) + [proc_h - tile_size])))
                tiles = []
                for y in ys:
                    for x in xs:
                        crop = img[y:min(proc_h, y + tile_size), x:min(proc_w, x + tile_size)]
                        if crop.shape[0] < tile_size or crop.shape[1] < tile_size:
                            padded = np.zeros((tile_size, tile_size, 3), dtype=np.uint8)
                            padded[:crop.shape[0], :crop.shape[1]] = crop
                            crop = padded
                        tiles.append((x, y, crop))
                tile_counts = len(tiles)
                tt1 = time.perf_counter()
                tile_times.append((tt1 - tt0) * 1000)

                # Sequential tile inference (exact VisionService behavior)
                ti0 = time.perf_counter()
                all_boxes = []
                for x_off, y_off, t_img in tiles:
                    c_rgb = cv2.cvtColor(t_img, cv2.COLOR_BGR2RGB)
                    c_t = TF.to_tensor(Image.fromarray(c_rgb)).unsqueeze(0).to(device)
                    with torch.no_grad():
                        out = model(c_t)[0]
                    b_t = out["boxes"].cpu()
                    s_t = out["scores"].cpu()
                    l_t = out["labels"].cpu()
                    keep = s_t >= 0.16
                    for b, s, l in zip(b_t[keep].tolist(), s_t[keep].tolist(), l_t[keep].tolist()):
                        all_boxes.append([b[0] + x_off, b[1] + y_off, b[2] + x_off, b[3] + y_off, s, l - 1])
                if device.type == "cuda":
                    torch.cuda.synchronize()
                ti1 = time.perf_counter()
                inf_times.append((ti1 - ti0) * 1000)

                # Postprocessing (NMS across tiles)
                tp0 = time.perf_counter()
                if all_boxes:
                    b_t = torch.tensor([[b[0], b[1], b[2], b[3]] for b in all_boxes], dtype=torch.float32)
                    s_t = torch.tensor([b[4] for b in all_boxes], dtype=torch.float32)
                    c_t = torch.tensor([b[5] for b in all_boxes], dtype=torch.float32)
                    max_coord = float(max(proc_w, proc_h) + 1000)
                    shifted = b_t + c_t.unsqueeze(1) * max_coord
                    _ = torchvision.ops.nms(shifted, s_t, iou_threshold=0.45)
                tp1 = time.perf_counter()
                post_times.append((tp1 - tp0) * 1000)

            t_end = time.perf_counter()
            tot_times.append((t_end - t_start) * 1000)
            cpu_samples.append(proc.cpu_percent(interval=None))

        peak_vram_mb = (torch.cuda.max_memory_allocated(device) / (1024 ** 2)) if device.type == "cuda" else 0.0
        ram_mb = proc.memory_info().rss / (1024 ** 2)
        mean_tot = float(np.mean(tot_times))
        mean_inf = float(np.mean(inf_times))

        results.append({
            "config": cfg["name"],
            "resolution": f"{cfg['w']}x{cfg['h']}",
            "tiled": cfg["tiled"],
            "tiles": tile_counts,
            "preprocess_ms": round(float(np.mean(prep_times)), 2),
            "tiling_ms": round(float(np.mean(tile_times)), 2),
            "inference_ms": round(mean_inf, 2),
            "avg_inference_per_tile_ms": round(mean_inf / tile_counts, 2),
            "postprocess_ms": round(float(np.mean(post_times)), 2),
            "total_ms": round(mean_tot, 2),
            "images_per_minute": round(60000.0 / mean_tot, 1) if mean_tot > 0 else 0.0,
            "cpu_percent": round(float(np.mean(cpu_samples)), 1),
            "ram_mb": round(ram_mb, 1),
            "peak_vram_mb": round(peak_vram_mb, 1),
        })

    return results


def run_robustness_tests(
    predictions: List[Dict[str, Any]],
    targets: List[Dict[str, Any]],
    image_paths: List[Path],
    conf_thresh: float = 0.25,
) -> Dict[str, Any]:
    """
    Stratify validation set into 8 challenging real-world scenarios and evaluate each.
    """
    subsets: Dict[str, List[int]] = {
        "Dense Clusters (>=10 cherries)": [],
        "Sparse Clusters (1-3 cherries)": [],
        "Low Light / Shadowed (Luma < 90)": [],
        "Bright / High Exposure (Luma > 150)": [],
        "Predominantly Ripe (>=70% Red)": [],
        "Predominantly Unripe (>=70% Green)": [],
        "Mixed Maturity (Red>=20% & Green>=20%)": [],
        "Contains Occluded (low_visibility_unsure)": [],
    }

    for idx, (tgt, img_p) in enumerate(zip(targets, image_paths)):
        labels = tgt["labels"].numpy()
        tot = len(labels)
        if tot == 0:
            continue

        c1 = int(np.sum(labels == 1))
        c2 = int(np.sum(labels == 2))
        c3 = int(np.sum(labels == 3))
        c4 = int(np.sum(labels == 4))
        c5 = int(np.sum(labels == 5))

        if tot >= 10:
            subsets["Dense Clusters (>=10 cherries)"].append(idx)
        elif 1 <= tot <= 3:
            subsets["Sparse Clusters (1-3 cherries)"].append(idx)

        if (c4 / tot) >= 0.70:
            subsets["Predominantly Ripe (>=70% Red)"].append(idx)
        if (c2 / tot) >= 0.70:
            subsets["Predominantly Unripe (>=70% Green)"].append(idx)
        if (c4 / tot) >= 0.20 and (c2 / tot) >= 0.20:
            subsets["Mixed Maturity (Red>=20% & Green>=20%)"].append(idx)
        if c3 > 0:
            subsets["Contains Occluded (low_visibility_unsure)"].append(idx)

        # Compute mean luminance (fast downsampled read)
        img = cv2.imread(str(img_p), cv2.IMREAD_GRAYSCALE)
        if img is not None:
            luma = float(np.mean(img[::4, ::4]))
            if luma < 90.0:
                subsets["Low Light / Shadowed (Luma < 90)"].append(idx)
            elif luma > 150.0:
                subsets["Bright / High Exposure (Luma > 150)"].append(idx)

    out = {}
    for name, idxs in subsets.items():
        if not idxs:
            out[name] = {"num_images": 0}
            continue
        sub_preds = [predictions[i] for i in idxs]
        sub_tgts = [targets[i] for i in idxs]
        m = evaluate_detections(sub_preds, sub_tgts, num_classes=NUM_CLASSES, conf_thresh=conf_thresh)
        # Count MAE on subset
        diffs = []
        for p, t in zip(sub_preds, sub_tgts):
            pc = int((p["scores"] >= conf_thresh).sum().item())
            tc = len(t["labels"])
            diffs.append(abs(pc - tc))
        out[name] = {
            "num_images": len(idxs),
            "map_50": round(m["map_50"], 4),
            "map_5095": round(m["map"], 4),
            "macro_precision": round(m["macro_precision"], 4),
            "macro_recall": round(m["macro_recall"], 4),
            "macro_f1": round(m["macro_f1"], 4),
            "count_mae": round(float(np.mean(diffs)), 2),
        }
    return out


# ─────────────────────────────────────────────────────────────────────────────
# Plotting helpers
# ─────────────────────────────────────────────────────────────────────────────

def plot_confusion_matrix(cm: np.ndarray, out_path: Path):
    labels = [SHORT_NAMES[i] for i in range(1, 6)] + ["Background\n(FP / FN)"]
    cm_norm = cm.astype(np.float64)
    row_sums = cm_norm.sum(axis=1, keepdims=True)
    cm_pct = np.divide(cm_norm, row_sums, out=np.zeros_like(cm_norm), where=row_sums > 0) * 100.0

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 6.5))

    for ax, data, title, fmt in [
        (ax1, cm, "Confusion Matrix (Raw Counts, IoU=0.50, conf=0.25)", "d"),
        (ax2, cm_pct, "Confusion Matrix (Row-Normalized %)", ".1f"),
    ]:
        im = ax.imshow(data, cmap="Blues", aspect="auto")
        ax.set_xticks(range(6))
        ax.set_yticks(range(6))
        ax.set_xticklabels(labels, fontsize=9)
        ax.set_yticklabels(labels, fontsize=9)
        ax.set_xlabel("Predicted Class", fontsize=11, fontweight="bold")
        ax.set_ylabel("Ground Truth Class", fontsize=11, fontweight="bold")
        ax.set_title(title, fontsize=12, fontweight="bold")

        thresh = data.max() / 2.0
        for i in range(6):
            for j in range(6):
                val = data[i, j]
                txt = f"{int(val)}" if fmt == "d" else f"{val:.1f}%"
                ax.text(j, i, txt, ha="center", va="center",
                        color="white" if val > thresh else "black", fontsize=9)
        fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)

    plt.tight_layout()
    plt.savefig(str(out_path), dpi=200)
    plt.close()


def plot_class_metrics(per_class: Dict[int, Dict[str, Any]], out_path: Path):
    names = [SHORT_NAMES_FLAT[c] for c in range(1, 6)]
    p_vals = [per_class[c]["precision"] * 100 for c in range(1, 6)]
    r_vals = [per_class[c]["recall"] * 100 for c in range(1, 6)]
    f1_vals = [per_class[c]["f1"] * 100 for c in range(1, 6)]
    ap_vals = [per_class[c]["ap50"] * 100 for c in range(1, 6)]

    x = np.arange(len(names))
    w = 0.2

    fig, ax = plt.subplots(figsize=(12, 5.5))
    ax.bar(x - 1.5 * w, p_vals, w, label="Precision (%)", color="#3B82F6")
    ax.bar(x - 0.5 * w, r_vals, w, label="Recall (%)", color="#10B981")
    ax.bar(x + 0.5 * w, f1_vals, w, label="F1-Score (%)", color="#F59E0B")
    ax.bar(x + 1.5 * w, ap_vals, w, label="AP@50 (%)", color="#8B5CF6")

    ax.set_xticks(x)
    ax.set_xticklabels(names, fontsize=10)
    ax.set_ylabel("Score (%)", fontsize=11, fontweight="bold")
    ax.set_ylim(0, 105)
    ax.set_title("Per-Class Detection & Ripeness Classification Metrics (Val n=1,667)", fontsize=13, fontweight="bold")
    ax.grid(axis="y", linestyle="--", alpha=0.5)
    ax.legend(fontsize=10)

    for bars in ax.containers:
        ax.bar_label(bars, fmt="%.1f", fontsize=7.5, padding=2)

    plt.tight_layout()
    plt.savefig(str(out_path), dpi=200)
    plt.close()


def plot_ripeness_and_counting(rc_res: Dict[str, Any], out_path: Path):
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5.5))

    # Left: GT vs Pred count scatter
    gt = np.array(rc_res["gt_totals_list"])
    pr = np.array(rc_res["pred_totals_list"])
    ax1.scatter(gt, pr, alpha=0.35, s=18, color="#059669", edgecolors="none")
    lim = max(gt.max(), pr.max(), 10) + 2
    ax1.plot([0, lim], [0, lim], "r--", linewidth=1.5, label="Ideal (Pred = GT)")
    ax1.set_xlabel("Ground-Truth Cherry Count", fontsize=11, fontweight="bold")
    ax1.set_ylabel("Predicted Cherry Count", fontsize=11, fontweight="bold")
    ax1.set_title(f"Fruit Counting: Pred vs GT (r={rc_res['count_pearson_r']:.3f}, MAE={rc_res['per_image_count_mae']:.2f})",
                  fontsize=12, fontweight="bold")
    ax1.grid(True, linestyle="--", alpha=0.5)
    ax1.legend()

    # Right: Category Percentage MAE
    cats = list(rc_res["category_pct_mae_total_denom"].keys())
    maes = list(rc_res["category_pct_mae_total_denom"].values())
    colors = ["#78350F", "#10B981", "#06B6D4", "#EF4444", "#F59E0B"]
    bars = ax2.bar(range(len(cats)), maes, color=colors)
    ax2.set_xticks(range(len(cats)))
    ax2.set_xticklabels([c.replace(" ", "\n") for c in cats], fontsize=9.5)
    ax2.set_ylabel("Mean Absolute Error (% points)", fontsize=11, fontweight="bold")
    ax2.set_title(f"Ripeness Percentage MAE by Category (Overall MAE={rc_res['overall_pct_mae_total_denom']:.2f}%)",
                  fontsize=12, fontweight="bold")
    ax2.grid(axis="y", linestyle="--", alpha=0.5)
    ax2.bar_label(bars, fmt="%.2f%%", fontsize=9, padding=3)

    plt.tight_layout()
    plt.savefig(str(out_path), dpi=200)
    plt.close()


def plot_benchmarks(bench_res: List[Dict[str, Any]], out_path: Path):
    names = [b["config"].replace(" (", "\n(") for b in bench_res]
    prep = [b["preprocess_ms"] + b["tiling_ms"] for b in bench_res]
    inf = [b["inference_ms"] for b in bench_res]
    post = [b["postprocess_ms"] for b in bench_res]
    ipm = [b["images_per_minute"] for b in bench_res]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5.5))

    x = np.arange(len(names))
    ax1.bar(x, prep, label="Preprocess + Tiling", color="#64748B")
    ax1.bar(x, inf, bottom=prep, label="Model Inference (GPU)", color="#2563EB")
    bot2 = [p + i for p, i in zip(prep, inf)]
    ax1.bar(x, post, bottom=bot2, label="Postprocess + NMS", color="#F59E0B")
    ax1.set_xticks(x)
    ax1.set_xticklabels(names, fontsize=9.5)
    ax1.set_ylabel("Latency (ms)", fontsize=11, fontweight="bold")
    ax1.set_title("End-to-End Processing Latency Breakdown", fontsize=12, fontweight="bold")
    ax1.grid(axis="y", linestyle="--", alpha=0.5)
    ax1.legend()

    bars = ax2.bar(x, ipm, color="#10B981")
    ax2.set_xticks(x)
    ax2.set_xticklabels(names, fontsize=9.5)
    ax2.set_ylabel("Throughput (Images / Minute)", fontsize=11, fontweight="bold")
    ax2.set_title("Inference Throughput by Resolution & Mode", fontsize=12, fontweight="bold")
    ax2.grid(axis="y", linestyle="--", alpha=0.5)
    ax2.bar_label(bars, fmt="%.1f", fontsize=9.5, padding=3)

    plt.tight_layout()
    plt.savefig(str(out_path), dpi=200)
    plt.close()


def plot_robustness(rob_res: Dict[str, Any], out_path: Path):
    names = [k for k, v in rob_res.items() if v.get("num_images", 0) > 0]
    map50s = [rob_res[k]["map_50"] * 100 for k in names]
    f1s = [rob_res[k]["macro_f1"] * 100 for k in names]
    counts = [rob_res[k]["num_images"] for k in names]

    y = np.arange(len(names))
    h = 0.35

    fig, ax = plt.subplots(figsize=(12, 6))
    ax.barh(y - h / 2, map50s, h, label="mAP@50 (%)", color="#8B5CF6")
    ax.barh(y + h / 2, f1s, h, label="Macro F1 (%)", color="#10B981")

    ax.set_yticks(y)
    ax.set_yticklabels([f"{n} (n={c})" for n, c in zip(names, counts)], fontsize=9.5)
    ax.set_xlabel("Score (%)", fontsize=11, fontweight="bold")
    ax.set_xlim(0, 105)
    ax.set_title("Robustness Evaluation Across Challenging Subsets", fontsize=13, fontweight="bold")
    ax.grid(axis="x", linestyle="--", alpha=0.5)
    ax.legend()
    ax.invert_yaxis()

    plt.tight_layout()
    plt.savefig(str(out_path), dpi=200)
    plt.close()


def main():
    print("=" * 72)
    print("  COFFEE ESTATE AI — COMPREHENSIVE MODEL AUDIT & BENCHMARK")
    print("=" * 72)

    device = torch.device("cuda:0" if torch.cuda.is_available() else "cpu")
    print(f"[Audit] Device: {device} ({torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU'})")

    # 1. Load held-out validation dataset (seed=42, 80:20 split -> 1,667 images)
    train_ds, val_ds = build_datasets(seed=42, augment_train=False)
    print(f"[Audit] Train split size: {len(train_ds)} | Held-out Val split size: {len(val_ds)}")

    val_loader = DataLoader(val_ds, batch_size=4, shuffle=False, num_workers=0, collate_fn=collate_fn)

    # 2. Load Faster R-CNN checkpoint (read-only, no modifications)
    weights_path = ROOT / "ml" / "weights" / "frcnn_best.pth"
    model = build_fasterrcnn(num_classes=NUM_CLASSES, pretrained=False)
    ckpt = load_checkpoint(model, str(weights_path), device)
    model.to(device)
    model.eval()

    # 3. Run inference on all 1,667 validation images
    print("[Audit] Running Faster R-CNN inference on 1,667 validation images...")
    t0 = time.time()
    all_preds = []
    all_targets = []
    with torch.no_grad():
        for images, targets in val_loader:
            images_gpu = [img.to(device) for img in images]
            outputs = model(images_gpu)
            for out, tgt in zip(outputs, targets):
                all_preds.append({
                    "boxes": out["boxes"].cpu(),
                    "scores": out["scores"].cpu(),
                    "labels": out["labels"].cpu(),
                })
                all_targets.append({
                    "boxes": tgt["boxes"].cpu(),
                    "labels": tgt["labels"].cpu(),
                })
    eval_elapsed = time.time() - t0
    print(f"[Audit] Inference on 1,667 images finished in {eval_elapsed:.1f}s")

    # 4. Detection metrics (conf=0.25)
    print("[Audit] Computing mAP@50, mAP@50:95, Precision, Recall, F1...")
    det_metrics = evaluate_detections(all_preds, all_targets, num_classes=NUM_CLASSES, conf_thresh=0.25)

    # 5. Confusion Matrix (IoU=0.50, conf=0.25)
    print("[Audit] Computing 6x6 Confusion Matrix...")
    cm = compute_confusion_matrix(all_preds, all_targets, num_fg_classes=5, conf_thresh=0.25, iou_thresh=0.50)

    # 6. Ripeness percentage accuracy & fruit counting
    print("[Audit] Evaluating ripeness percentage MAE & fruit counting accuracy...")
    rc_res = analyze_ripeness_and_counting(all_preds, all_targets, conf_thresh=0.25)

    # 7. Tiling & duplicate reconciliation test
    print("[Audit] Testing whole-plant tiling & NMS duplicate reconciliation (30 samples)...")
    tiling_res = test_tiling_and_duplicates(model, val_ds, device, num_samples=30)

    # 8. Performance benchmarks
    print("[Audit] Running hardware performance benchmarks across 4 resolutions...")
    sample_img = cv2.imread(str(val_ds.image_paths[0]))
    bench_res = run_benchmarks(model, sample_img, device)

    # 9. Robustness testing
    print("[Audit] Running robustness evaluation across 8 stratified subsets...")
    rob_res = run_robustness_tests(all_preds, all_targets, val_ds.image_paths, conf_thresh=0.25)

    # 10. Generate visualizations
    print("[Audit] Generating plots in evaluation/...")
    plot_confusion_matrix(cm, EVAL_DIR / "confusion_matrix.png")
    plot_class_metrics(det_metrics["per_class"], EVAL_DIR / "class_metrics.png")
    plot_ripeness_and_counting(rc_res, EVAL_DIR / "ripeness_error_and_counting.png")
    plot_benchmarks(bench_res, EVAL_DIR / "performance_benchmarks.png")
    plot_robustness(rob_res, EVAL_DIR / "robustness_analysis.png")

    # Strip large per-image lists before saving JSON summary
    rc_summary = {k: v for k, v in rc_res.items() if k not in ("gt_totals_list", "pred_totals_list")}

    report_data = {
        "hardware": {
            "device": str(device),
            "gpu_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU",
            "cpu_count": os.cpu_count(),
            "total_ram_gb": round(psutil.virtual_memory().total / (1024 ** 3), 2),
        },
        "dataset": {
            "name": "Croppie Coffee Uganda (YOLO -> FRCNN 80:20 split, seed=42)",
            "train_images": len(train_ds),
            "val_images": len(val_ds),
            "classes": 5,
        },
        "checkpoint": {
            "path": str(weights_path),
            "epoch_1_indexed": int(ckpt.get("epoch", -1)) + 1,
            "conf_threshold": 0.25,
            "nms_iou_threshold_roi": 0.55,
            "eval_iou_threshold": 0.50,
            "eval_wall_time_s": round(eval_elapsed, 2),
        },
        "detection_metrics": {
            "map_50": round(det_metrics["map_50"], 4),
            "map_75": round(det_metrics["map_75"], 4),
            "map_5095": round(det_metrics["map"], 4),
            "macro_precision": round(det_metrics["macro_precision"], 4),
            "macro_recall": round(det_metrics["macro_recall"], 4),
            "macro_f1": round(det_metrics["macro_f1"], 4),
            "per_class": {
                SHORT_NAMES_FLAT[cid]: {
                    "ap50": round(m["ap50"], 4),
                    "precision": round(m["precision"], 4),
                    "recall": round(m["recall"], 4),
                    "f1": round(m["f1"], 4),
                    "tp": m["tp"],
                    "fp": m["fp"],
                    "fn": m["fn"],
                }
                for cid, m in det_metrics["per_class"].items()
            },
        },
        "confusion_matrix_6x6": {
            "labels": [SHORT_NAMES_FLAT[c] for c in range(1, 6)] + ["Background (FP/FN)"],
            "matrix": cm.tolist(),
        },
        "ripeness_and_counting": rc_summary,
        "tiling_and_duplicates": tiling_res,
        "performance_benchmarks": bench_res,
        "robustness": rob_res,
    }

    with open(EVAL_DIR / "audit_results.json", "w") as f:
        json.dump(report_data, f, indent=2)

    print("\n" + "=" * 72)
    print("  AUDIT COMPLETE — Results saved to evaluation/audit_results.json")
    print("=" * 72)
    print(f"  mAP@50: {det_metrics['map_50']:.4f} | mAP@50:95: {det_metrics['map']:.4f}")
    print(f"  Macro P/R/F1: {det_metrics['macro_precision']:.4f} / {det_metrics['macro_recall']:.4f} / {det_metrics['macro_f1']:.4f}")
    print(f"  Count MAE: {rc_summary['per_image_count_mae']} | Ripeness % MAE (Total): {rc_summary['overall_pct_mae_total_denom']}%")
    print("=" * 72)


if __name__ == "__main__":
    main()
