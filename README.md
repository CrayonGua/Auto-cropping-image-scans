# Auto Cropping of Image Scans (Project 17)

A small local tool that takes a photo or a scan containing several photos/postcards, automatically locates the photo regions, performs **rectangular cropping + perspective correction**, and exports them in batch. When automatic detection is not accurate, you can drag the four corners manually as a fallback.

Tech stack: `HTML + CSS + vanilla JS` frontend / `FastAPI` API layer / `OpenCV + NumPy + Pillow` image processing.

> Note: this project performs **rectangular region cropping**, not matting. The output keeps a rectangular boundary and does not produce a transparent background.

---

## 1. Feature list

| Feature | Status | Implementation |
| --- | --- | --- |
| Import multiple images (drag and drop supported) | Required | `app/static/app.js` `uploadFiles()` / `app/main.py` `POST /api/upload` |
| Automatic detection of regions of interest | Required | `app/detector.py` `detect()` |
| Automatic rectangular crop + perspective correction | Required | `app/detector.py` `crop_region()` |
| Clear feedback when detection fails | Required | `detect()` returns `reason`; the frontend status bar displays it |
| Manual fallback editing (drag four corners / move whole quad / rotate 90° / switch candidates) | Bonus | Drag logic in `app/static/app.js` |
| Result comparison and browsing | Bonus | `app/static/app.js` `renderResults()` |
| Batch export | Bonus | `app/main.py` `POST /api/export` |
| Downsampling (optional long-edge cap, shrink only) | Spec requirement | `app/exporter.py` `downsample()` |
| Watermark (text, 3×3 position grid, opacity, size ratio) | Spec requirement | `app/exporter.py` `add_watermark()` |
| Custom label + filename template | Spec requirement | `app/exporter.py` `build_stem()` |
| Sidecar JSON on export (source and four-corner coordinates) | Bonus | `app/exporter.py` `export_item()` |
| Quantitative detection accuracy (IoU) | Bonus | `tools/eval.py` + `sample_data/` |
| End-to-end smoke test | Bonus | `tools/smoke_test.py` |

---

## 2. Project structure

```
Project17/
├── config.json              # All tunable parameters (detection thresholds, upload limits, export defaults)
├── requirements.txt
├── start.bat                # One-click start (install deps + start server + open browser)
├── README.md
├── WORKLOG.md               # Team collaboration log (roles, milestones, reviews)
├── app/
│   ├── config.py            # Loads config.json (falls back to defaults for missing fields)
│   ├── storage.py           # Upload record persistence (data/manifest.json)
│   ├── detector.py          # Detection + perspective crop (core algorithm)
│   ├── exporter.py          # Downsample / watermark / naming / write to disk
│   ├── main.py              # FastAPI routes and static mounts
│   └── static/              # index.html / style.css / app.js
├── tools/
│   ├── make_demo_data.py    # Generates synthetic scan samples + ground truth
│   ├── eval.py              # Evaluates detection accuracy with IoU, writes eval_report.csv
│   └── smoke_test.py        # End-to-end self-test over HTTP
├── sample_data/
│   ├── images/              # 6 synthetic samples
│   └── labels/              # 5 ground-truth files (scan_03 is a two-region sample without ground truth)
└── data/                    # Created at runtime: uploads / previews / crops / exports / manifest.json
```

---

## 3. Quick start

### Option 1: double-click `start.bat`

It will, in order: switch the code page to UTF-8 → install dependencies → open `http://127.0.0.1:8000` after a 3-second delay → start the server.

### Option 2: manual

```bash
cd Project17
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Then open <http://127.0.0.1:8000> in a browser.

Requirements: Python 3.10+ (developed and verified on 3.13); Windows / macOS / Linux are all supported. The first install of `opencv-python` downloads several tens of MB.

---

## 4. Workflow

1. Click "Import images" or drag files into the window (jpg/jpeg/png/webp/bmp, ≤ 60MB per file, ≤ 30 files per batch).
2. Each image is detected automatically; the list on the left shows its status: green = detected, orange = low confidence / not found, grey = discarded.
3. The center canvas shows the detected quad (cyan outline + four corner handles):
   - drag a corner to fine-tune; drag inside the quad to move the whole region;
   - for images with multiple regions, switch between candidates in the chip bar at the top right;
   - click "Rotate 90°" to correct the orientation.
4. Click "Accept" to generate the cropped result; the "Results" panel on the right shows it and supports full-screen comparison with the original.
5. Set export parameters at the bottom: format (jpg/png), quality, downsample long edge, watermark text/position/opacity, label, filename template, output directory.
6. Click "Export all accepted" to write files in batch (by default to `data/exports/<timestamp>/`).

The filename template supports four placeholders: `{name}` original file name, `{index}` sequence number, `{label}` custom label, `{date}` export date (e.g. `20261102`).

---

## 5. Algorithm

Detection runs on a grayscale image scaled so that the long edge is ≤ `detect_max_side` (default 1600), and coordinates are mapped back to the original image afterwards. Cropping is always performed at **full resolution**.

Three candidate strategies run side by side; results are merged and de-duplicated by bounding-box overlap (IoU > 0.6 keeps only the higher-confidence one):

| Strategy | Method | Best for |
| --- | --- | --- |
| A Background difference | Estimate background as the median colour of the 5% border band on all four sides; compute the maximum per-pixel channel difference; threshold at `max(8, median + 2.5 × 1.4826 × MAD)` (adaptive noise); close/open; find external contours | Card clearly differs from background |
| B Canny edges | Adaptive lower/upper thresholds from the grayscale median; dilate + close to join edges into a loop; find external contours | Low-contrast cases such as a white card on a white background |
| C Gradient fallback | Used only when A and B find nothing: take strong gradients with Sobel magnitude > `max(18, p90)`, re-close into loops | Background estimation completely fails |

Rules for turning a contour into a quad:

- area ratio must be within `[min_area_ratio, max_area_ratio]` = `[1.5%, 92%]`;
- convex-hull solidity (contour area / hull area) ≥ `min_solidity` = 0.85, which rejects tree-like or hollow contours;
- `cv2.approxPolyDP` increases eps from 0.015 to 0.16 to find a convex quad with exactly 4 points; if none is found it falls back to `minAreaRect`;
- confidence = `0.45 × fill ratio + 0.55 × edge gradient support` (sample the Sobel magnitude along the four edges and normalise by p99);
- below `min_confidence` = 0.45 the candidate is still returned but flagged `low_confidence` so the frontend can warn the user.

Cropping: `order_quad` sorts the four corners into TL→TR→BR→BL using sum/diff, then `getPerspectiveTransform` + `warpPerspective` produces an upright rectangle. Output width/height use the larger of the two opposite sides; an additional inward `inset_px` (default 2px) avoids pulling in background residue.

Images are read with Pillow (`ImageOps.exif_transpose` fixes phone orientation) and written with `cv2.imencode` + `tofile`, which avoids OpenCV's inability to read non-ASCII (e.g. Chinese) paths on Windows.

---

## 6. config.json parameters

| Parameter | Default | Meaning |
| --- | --- | --- |
| `detector.detect_max_side` | 1600 | Long edge used for detection; larger is more accurate but slower |
| `detector.border_ratio` | 0.05 | Width of the border band used to estimate the background (fraction of the short side) |
| `detector.min_area_ratio` | 0.015 | Minimum area ratio of a candidate region |
| `detector.max_area_ratio` | 0.92 | Maximum area ratio of a candidate region (prevents treating the whole image as the target) |
| `detector.min_solidity` | 0.85 | Minimum solidity, filters out irregular contours |
| `detector.close_kernel` | 9 | Closing kernel size for strategy A |
| `detector.max_regions` | 4 | Maximum number of candidate regions returned per image |
| `detector.min_confidence` | 0.45 | Below this value the result is treated as "low confidence" |
| `detector.inset_px` | 2 | Pixels to shrink each side inward when cropping |
| `upload.max_files` | 30 | Maximum number of files per upload |
| `upload.max_file_mb` | 60 | Maximum size per file |
| `upload.preview_max_side` | 1600 | Long edge of the frontend preview image |
| `upload.allowed_ext` | jpg/jpeg/png/webp/bmp | Allowed extensions |
| `export.default_format` | jpg | Default export format |
| `export.default_quality` | 92 | Default JPEG quality |
| `export.write_sidecar` | true | Whether to write a same-named .json by default |

Changes to `config.json` take effect after restarting the server.

---

## 7. API

| Method + path | Request | Response |
| --- | --- | --- |
| `GET /api/health` | — | `{ok, time}` |
| `GET /api/config` | — | Upload limits and export defaults (used for frontend initialisation) |
| `POST /api/upload` | multipart, field name `files` (multiple allowed) | `{items: [{id, name, url, width, height}]}`; a failed item contains `error` |
| `POST /api/detect` | `{image_id}` | `{status: ok/failed, reason: null/no_region/low_confidence, regions: [{quad, confidence, area_ratio}], width, height, detect_ms}` |
| `POST /api/crop` | `{image_id, quad: [[x,y]×4], rotate: 0/90/180/270}` | `{url, width, height}` |
| `POST /api/export` | `{items: [{image_id, quad, rotate}], options: {...}}` | `{output_dir, files: [{name, path, width, height}], errors, count}` |

`quad` uses **original-image pixel coordinates**; the TL→TR→BR→BL order is the safest (the server normalises the order and clips to the image bounds). The `options` fields are defined by `ExportOptions` in `app/main.py`.

Static assets: `/media/*` maps to `data/` (previews, cropped results), and `/` maps to the frontend page.

---

## 8. Evaluation method and results

How `tools/eval.py` evaluates:

- ground-truth format: a `.json` with the same name as the image, containing `{"quad": [[x,y]×4]}` (original-image pixel coordinates);
- prediction: the candidate with the highest confidence/area;
- both predicted and ground-truth polygons are scaled onto a mask with long edge ≤ 1200, and the **polygon IoU** is computed with `cv2.fillPoly`;
- verdict: IoU ≥ 0.85 is a success, 0.70–0.85 partial success, anything else a failure.

Results of this project on `sample_data/` (**6 synthetic scans, 5 with ground truth**):

| Image | IoU | Status |
| --- | --- | --- |
| scan_01_white_card | 0.9954 | ok |
| scan_02_postcard_dark | 0.9775 | ok |
| scan_04_white_on_white | 0.9834 | ok |
| scan_05_perspective | 0.9979 | ok |
| scan_06_small_print | 0.9854 | ok |
| **Summary** | **average 0.9879** | **ok=5, partial=0, fail=0** |

`scan_03_two_photos` is a two-region sample (detection correctly returns 2 regions) and has no ground truth, so it is excluded from the IoU statistics.

Reproduce:

```bash
python tools/make_demo_data.py    # regenerate synthetic samples and ground truth
python tools/eval.py              # print the table and write eval_report.csv
python tools/smoke_test.py        # end-to-end HTTP self-test, expected 11/11 PASS
```

> **Important disclaimer**: the numbers above come from **synthetic samples** whose backgrounds/cards are generated procedurally with gradients and noise; they do not represent the difficulty of real scans. For credible conclusions in the report, build a real annotated set in the same format: put real scans into `sample_data/images/` (or another directory), annotate them with any tool (LabelMe, CVAT, or by dragging corners in this tool and saving the quad as JSON) to produce a same-named `.json`, then point `tools/eval.py` at that input directory. Real data is expected to expose failures such as white card on white background, overlapping cards, and non-rectangular targets.

---

## 9. Known limitations

- **No support** for TIFF / HEIC / RAW; 60MB per file limit.
- White card on white background, extremely low contrast, or strong reflections may cause missed detections or offset boxes; manual corner dragging is the fallback.
- When several cards overlap, only the outermost contour may be detected.
- Non-rectangular targets (round plates, irregular photos) degrade to the minimum rotated bounding rectangle.
- If the card itself has a thick white border, the boundary may fall inside or outside that border depending on contrast; you can expand it manually before accepting.
- No content-level restoration (descreening, dust removal, automatic colour correction).
- The service is a **single-machine local tool**: no user system, no concurrency control; `manifest.json` is simple JSON persistence and is not suitable for multiple simultaneous users.
- The output directory must be an absolute path (a safety check against accidental overwrites).

---

## 10. Possible extensions

1. Integrate OCR/content recognition to classify card types automatically and tag them.
2. Train a lightweight segmentation model (e.g. U-Net / MobileNet segmentation head) on a real annotated set to replace the purely geometric detector.
3. Batch task queue + progress bar + resumable runs (processing is currently synchronous, one image at a time).
4. Drag in a folder and preserve the sub-directory structure in the output.
5. Export PDF contact sheets / collages.
6. Package as a single-file desktop app (PyInstaller + auto-start on a local port).

---

## 11. Handover notes

- All tunable parameters live in `config.json`; adapting to different scanner backgrounds requires no code changes.
- The algorithm entry point is `app/detector.py::detect`: it takes a BGR array + a config dict and returns `(regions, reason)`, decoupled from the web layer and callable/replaceable on its own.
- The API contract is in section 7; the frontend talks to the backend only through these four endpoints, so frontend changes do not affect the algorithm.
- All runtime data lives under `data/`; deleting that directory clears all upload and export records (files manually written to a custom `exports/` directory are not deleted).
- Verification commands: `tools/eval.py` (accuracy) and `tools/smoke_test.py` (pipeline); both should be re-run after algorithm changes.
