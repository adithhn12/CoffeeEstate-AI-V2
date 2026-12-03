# Coffee Estate AI — Model Accuracy, Evaluation & Performance Audit Report

**Audit Date:** 2026-12-02  
**Evaluated Hardware:** NVIDIA GeForce RTX 4060 Laptop GPU (8 GB VRAM), 16-core CPU, 15.82 GB System RAM  
**Primary Model Audited:** Faster R-CNN (`ResNet50-FPN`) — `ml/weights/frcnn_best.pth` (Epoch 4)  
**Fallback Models Present:** YOLOv8 (`ml/weights/best.pt`), OpenCV HSV Heuristic (`_detect_cherries_heuristic`)

---

## 1. Project Architecture & Model Details

### 1.1 Detection & Ripeness Classification Pipeline
Coffee Estate AI uses a **unified single-stage object detection + classification** architecture (there is no separate downstream ripeness classifier). Both Faster R-CNN and YOLOv8 jointly localize individual coffee cherries and classify each detection into one of 5 maturity/visibility classes:

| Class ID (YOLO / FRCNN) | Class Name | Ripeness Category | Visual Color |
|---|---|---|---|
| `0` / `1` | `dark_brown_cherry` | Overripe / Dried | Dark Brown (`#78350F`) |
| `1` / `2` | `green_cherry` | Unripe | Green (`#10B981`) |
| `2` / `3` | `low_visibility_unsure` | Occluded / Uncertain | Cyan (`#06B6D4`) |
| `3` / `4` | `red_cherry` | Ripe | Red (`#EF4444`) |
| `4` / `5` | `yellow_cherry` | Semi-ripe / Turning | Yellow/Orange (`#F59E0B`) |

### 1.2 Primary Model Configuration (`ml/model_frcnn.py` & `backend/app/services/vision_service.py`)
- **Backbone:** ResNet-50 with Feature Pyramid Network (FPN), COCO-pretrained, `trainable_backbone_layers=3`.
- **Anchor Generator:** Custom small-object anchors `sizes=((16,), (32,), (64,), (128,), (256,))`, `aspect_ratios=((0.5, 1.0, 2.0),) * 5`.
- **Input Bounds:** `min_size=640`, `max_size=800`.
- **RPN / ROI Head:** `rpn_pre_nms_top_n_test=1000`, `rpn_post_nms_top_n_test=500`, `box_score_thresh=0.05`, `box_nms_thresh=0.55`, `box_detections_per_img=500`.
- **Inference Thresholds (`VisionService`):**
  - **Branch Mode (`mode="branch"`):** Single-pass inference, `confidence_threshold=0.25`. Guard rejects images with `total_detected < 8`, `evaluable_cherries == 0`, or `mean_confidence < 0.55`.
  - **Whole-Plant Mode (`mode="whole_plant"`):** Downscales max dimension to `2560px`, slices into overlapping `640×640` tiles (`stride=512`, `128px` overlap), runs inference at `confidence_threshold * 0.8` (`0.16` default), and merges via class-aware NMS (`iou_threshold=0.45`).

### 1.3 Configuration Discrepancy Found
In `backend/app/services/vision_service.py`, `self.model_version` (`"YOLOv8-Croppie-Finetuned-v1.1"`) and `get_model_status_info()["dataset_info"]` (`5836 train / 2497 val`) still report legacy YOLOv8 strings even when Faster R-CNN (`6666 train / 1667 val`) is the active model.

---

## 2. Dataset Details & Test-Set Size

- **Dataset:** Croppie Coffee Dataset (Uganda, Alliance Bioversity & CIAT / Producers Direct).
- **Total Annotated Images:** 8,333 images with YOLO normalized `[cx, cy, w, h]` labels converted to Faster R-CNN `[x1, y1, x2, y2]` pixel coordinates (`ml/dataset_frcnn.py`).
- **Train / Validation Split:** Deterministic 80:20 split (`seed=42`):
  - **Training Set (excluded from audit):** 6,666 images
  - **Held-out Validation Set (used for audit):** **1,667 images** containing **29,757 ground-truth cherries**.
- **Missing External Test Data Notice:** No ground-truth annotated Coorg (Kodagu) local estate test set exists in the repository (`datasets/`). To perform valid local Coorg validation, bounding-box annotations (`.txt` YOLO or COCO JSON) on Coorg harvest imagery are required.

---

## 3. Detection & Ripeness Classification Metrics

Evaluated on all **1,667 held-out validation images** at `conf_threshold=0.25`, `IoU=0.50` (and `0.50:0.95` for COCO mAP):

### 3.1 Overall Detection Metrics
| Metric | Value | Percentage |
|---|---|---|
| **mAP@0.50** | `0.5785` | **57.9%** |
| **mAP@0.75** | `0.4080` | **40.8%** |
| **mAP@0.50:0.95** | `0.3707` | **37.1%** |
| **Macro Precision** | `0.5424` | **54.2%** |
| **Macro Recall** | `0.5867` | **58.7%** |
| **Macro F1-Score** | `0.5586` | **55.9%** |

### 3.2 Per-Class & Ripeness Category Performance
| Ripeness Category | Class Name | GT Count | Pred Count | Precision | Recall | F1-Score | AP@0.50 | TP | FP | FN |
|---|---|---|---|---|---|---|---|---|---|---|
| **Ripe (Red)** | `red_cherry` | 14,380 | 17,711 | 73.8% | 90.9% | **81.5%** | **89.6%** | 13,076 | 4,635 | 1,304 |
| **Unripe (Green)** | `green_cherry` | 10,609 | 11,322 | 75.9% | 81.0% | **78.4%** | **82.1%** | 8,594 | 2,728 | 2,015 |
| **Semi-ripe (Yellow)** | `yellow_cherry` | 3,339 | 4,263 | 56.4% | 72.0% | **63.3%** | **63.9%** | 2,404 | 1,859 | 935 |
| **Overripe (Brown)** | `dark_brown_cherry` | 1,279 | 971 | 65.1% | 49.4% | **56.2%** | **53.4%** | 632 | 339 | 647 |
| **Occluded (Unsure)** | `low_visibility_unsure` | 150 | 0 | 0.0% | 0.0% | **0.0%** | **0.3%** | 0 | 0 | 150 |

![Per-Class Metrics](file:///c:/Users/ASUS/Documents/Coding/MCA/Sem%203/Mini%20Project/CoffeeEstateAI%20Model%202/evaluation/class_metrics.png)

---

## 4. Confusion Matrix (IoU = 0.50, conf = 0.25)

Using class-agnostic greedy IoU matching sorted by confidence descending (rows = Ground Truth, columns = Predicted):

| GT \ Pred | Overripe (Brown) | Unripe (Green) | Occluded (Unsure) | Ripe (Red) | Semi-ripe (Yellow) | Background (Missed FN) |
|---|---|---|---|---|---|---|
| **Overripe (Brown)** | **541** | 36 | 0 | **380** | 22 | 300 |
| **Unripe (Green)** | 22 | **8,276** | 0 | 139 | **557** | 1,615 |
| **Occluded (Unsure)** | 5 | 18 | **0** | 18 | 14 | 95 |
| **Ripe (Red)** | 57 | 23 | 0 | **12,918** | 143 | 1,239 |
| **Semi-ripe (Yellow)** | 10 | **326** | 0 | **728** | **1,899** | 376 |
| **Background (FP)** | 336 | 2,643 | 0 | 3,528 | 1,628 | — |

**Key Confusion Findings:**
1. **`yellow_cherry` (Semi-ripe) boundary confusion:** `728` GT yellow cherries were classified as `red_cherry` and `326` as `green_cherry`.
2. **`dark_brown_cherry` (Overripe) confusion:** `380` GT brown cherries (29.7%) were misclassified as `red_cherry`.
3. **`low_visibility_unsure` collapse:** Zero predictions (`0`) were emitted for this minority class (150 GT instances).
4. **Background False Positives:** `8,135` total background FPs at `conf=0.25` (especially `3,528` Red and `2,643` Green).

![Confusion Matrix](file:///c:/Users/ASUS/Documents/Coding/MCA/Sem%203/Mini%20Project/CoffeeEstateAI%20Model%202/evaluation/confusion_matrix.png)

---

## 5. Ripeness Percentage Estimation Error & Index Formula Audit

### 5.1 Per-Category Ripeness Percentage MAE (n = 1,667 images)
| Category | MAE (Total Denominator) | MAE (Evaluable Denominator) |
|---|---|---|
| **Ripe (Red)** | **7.86%** | **7.85%** |
| **Semi-ripe (Yellow)** | **5.87%** | **5.89%** |
| **Unripe (Green)** | **5.17%** | **5.18%** |
| **Overripe (Brown)** | **3.08%** | **3.08%** |
| **Occluded (Unsure)** | **0.44%** | *(excluded)* |
| **Overall Macro MAE** | **4.48%** | **5.50%** |
| **`plant_ripeness_score` MAE** | — | **7.16 pts** (0–100 scale) |

### 5.2 Whole-Plant Ripeness Index Formula Audit
In `vision_service.py` (lines 434 & 686):
```python
plant_ripeness_score = min(100, round((evaluable_red_pct * 1.0) + (evaluable_yellow_pct * 0.45)))
```
**Formula Issue Identified:** `evaluable_dark_brown_pct` (Overripe) has a weight of **`0.0`**. Consequently, a plant with 100% overripe (`dark_brown_cherry`) fruit receives a `plant_ripeness_score` of **`0`** — identical to a 100% immature green plant — even though biologically overripe cherries have passed peak ripeness.

---

## 6. Fruit Detection, Counting & Tiling Evaluation

### 6.1 Individual Fruit Counting Accuracy (n = 1,667 images)
- **Granularity:** Detects **individual cherries** (not whole clusters).
- **Total Ground-Truth Cherries:** `29,757`
- **Total Predicted Cherries:** `34,267` (**+15.16% over-counting** at `conf=0.25`)
- **Per-Image Count MAE:** `3.88` cherries/image
- **Per-Image Count RMSE:** `6.36` cherries/image
- **Per-Image Bias (Pred − GT):** `+2.71` cherries/image
- **Pearson Correlation ($r$):** **`0.9760`** (strong linear tracking of cluster density)
- **Branch Validation Guard Rejection Rate:** `551 / 1,667` (**33.05%**) of valid Croppie validation images would be rejected by `VisionService`'s branch guard (`540` had `< 8` detections, `38` had `mean_conf < 0.55`, `5` had `0` evaluable).

![Ripeness Error and Counting](file:///c:/Users/ASUS/Documents/Coding/MCA/Sem%203/Mini%20Project/CoffeeEstateAI%20Model%202/evaluation/ripeness_error_and_counting.png)

### 6.2 Whole-Plant Tiling & Duplicate Reconciliation (30 images @ 1280×960, 6 tiles)
- **Mean Single-Pass Count:** `31.70` cherries/image
- **Mean Tiled Raw Count (before NMS):** `87.93` cherries/image
- **Mean Tiled Post-NMS Count (`iou=0.45`):** `42.63` cherries/image (`45.30` duplicates suppressed/image)
- **Cross-Class Duplicate Bug Found:** Across the 30 tiled images, **`230` overlapping duplicate boxes (`IoU >= 0.45`) survived NMS** because `_reconcile_tile_duplicates` uses **class-aware** NMS (`shifted = b_t + c_t * max_coord`). When adjacent tiles classify the same boundary cherry as `red_cherry` in one tile and `yellow_cherry` in the overlapping tile, both boxes are kept and double-counted.

---

## 7. Inference Performance Benchmarks (RTX 4060 Laptop GPU)

| Configuration | Tiles | Preprocess + Tiling | GPU Inference | Avg / Tile | Postprocess + NMS | **Total E2E Time** | Throughput | Peak RAM | Peak VRAM |
|---|---|---|---|---|---|---|---|---|---|
| `640×480` (Branch) | 1 | `4.62 ms` | `70.43 ms` | `70.43 ms` | `4.30 ms` | **`79.35 ms`** | **756.1 img/min** | 1236 MB | 731.8 MB |
| `1280×720` (Branch HD) | 1 | `14.53 ms` | `64.63 ms` | `64.63 ms` | `0.30 ms` | **`79.47 ms`** | **755.0 img/min** | 1268 MB | 699.5 MB |
| `1920×1080` (Whole-Plant) | 8 | `0.05 ms` | `574.98 ms` | `71.87 ms` | `0.33 ms` | **`575.37 ms`** | **104.3 img/min** | 1259 MB | 728.6 MB |
| `2560×1920` (Whole-Plant Max) | 20 | `0.07 ms` | `1416.18 ms` | `70.81 ms` | `0.38 ms` | **`1416.64 ms`** | **42.4 img/min** | 1269 MB | 761.7 MB |

![Performance Benchmarks](file:///c:/Users/ASUS/Documents/Coding/MCA/Sem%203/Mini%20Project/CoffeeEstateAI%20Model%202/evaluation/performance_benchmarks.png)

---

## 8. Robustness Testing Across Stratified Scenarios

| Scenario Subset | Images (`n`) | mAP@0.50 | mAP@0.50:0.95 | Macro Precision | Macro Recall | Macro F1 | Count MAE |
|---|---|---|---|---|---|---|---|
| **Bright / High Exposure (`Luma > 150`)** | 217 | **63.2%** | **45.1%** | 51.4% | 66.0% | **57.4%** | 2.89 |
| **Sparse Clusters (`1–3` cherries)** | 354 | **62.7%** | **44.9%** | 42.6% | 66.4% | 51.6% | **1.26** |
| **Dense Clusters (`≥10` cherries)** | 859 | 57.4% | 36.2% | 55.6% | 57.7% | 55.9% | 5.76 |
| **Low Light / Shadowed (`Luma < 90`)** | 479 | 55.7% | 33.8% | 53.7% | 55.9% | 54.3% | 3.83 |
| **Predominantly Ripe (`≥70%` Red)** | 707 | 49.8% | 32.2% | 47.6% | 53.2% | 50.0% | 2.71 |
| **Mixed Maturity (`Red≥20% & Green≥20%`)** | 266 | 49.7% | 30.9% | 48.9% | 53.7% | 49.7% | 5.63 |
| **Contains Occluded (`low_visibility_unsure`)** | 110 | 49.4% | 28.8% | 52.1% | 48.3% | 48.7% | **6.87** |
| **Predominantly Unripe (`≥70%` Green)** | 414 | 49.1% | 32.3% | 40.9% | 57.9% | 44.7% | 4.00 |

![Robustness Analysis](file:///c:/Users/ASUS/Documents/Coding/MCA/Sem%203/Mini%20Project/CoffeeEstateAI%20Model%202/evaluation/robustness_analysis.png)

---

## 9. Identified Bottlenecks

1. **Sequential Tile Inference:** `_analyze_whole_plant` runs Faster R-CNN 1 tile at a time (`batch_size=1`), causing 20-tile `2560×1920` images to take `1.42s` despite GPU VRAM usage staying under `762 MB` (out of 8 GB available).
2. **Class-Aware Tile NMS:** `_reconcile_tile_duplicates` allows cross-class overlapping detections (`230` duplicates across 30 tiled images) to survive across tile boundaries.
3. **Low Confidence Threshold (`0.25`) Over-Counting:** Generates `8,135` background false positives and `+15.2%` total over-counting (`Count MAE = 3.88`).
4. **`low_visibility_unsure` Class Collapse:** Zero detections (`0/150`) due to severe class imbalance (~0.5% of dataset).
5. **Overripe Weight Omission in Ripeness Score:** `plant_ripeness_score` assigns `0.0` weight to `dark_brown_cherry`, conflating overripe and unripe canopies.
6. **Aggressive Branch Guard:** `total_detected < 8` rejects `33.05%` of valid Croppie validation images.

---

## 10. Recommendations for Improvement

1. **Raise Operational Confidence Threshold / Per-Class Thresholding:** Tune `confidence_threshold` from `0.25` to `0.40–0.45` (or apply class-specific thresholds) to cut the `8,135` background false positives and reduce the `+15.2%` counting bias.
2. **Switch Tile Merging to Class-Agnostic NMS:** In `_reconcile_tile_duplicates`, run `torchvision.ops.nms(b_t, s_t, iou_threshold=0.45)` without class-offset shifting so overlapping cross-class tile boundary duplicates are suppressed.
3. **Batch Faster R-CNN Tile Inference:** Process tiles in batches of `4` (`model(batch_tensors)`) in `_analyze_whole_plant` — with only ~760 MB VRAM currently used, batching 4 tiles fits comfortably in 8 GB VRAM and will cut whole-plant latency by 2–3×.
4. **Fix `plant_ripeness_score` & Status Metadata:** Account for `evaluable_dark_brown_pct` (e.g., `1.0` for ripe/overripe progression or report a separate overripe risk index) and update `model_version` / `dataset_info` to reflect Faster R-CNN's `80:20` split.
5. **Address Class Imbalance & Local Domain Gap:** Merge or oversample `low_visibility_unsure` and `dark_brown_cherry` (focal loss / copy-paste augmentation), train additional epochs (currently stopped at Epoch 4), and annotate a Coorg local test set for true regional validation.
