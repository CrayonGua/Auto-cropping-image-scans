# Auto Cropping of Image Scans (Project 17)

A small local tool: given a scan of one or more photos or postcards laid on a single sheet, it finds the photo regions automatically, performs **rectangular cropping with perspective correction**, and exports the crops in batch. When automatic detection is uncertain, the four corners can be adjusted by hand.

Stack: `HTML + CSS + vanilla JS` frontend / `FastAPI` service layer / `OpenCV + NumPy + Pillow` image processing.

> Scope note: this project performs **rectangular region cropping**, not image matting. The output keeps a rectangular boundary and never produces a transparent background.

---

## 1. Feature list

| Feature | Status | Implementation |
| --- | --- | --- |
| Multi-image import (drag and drop supported) | Required | `app/static/app.js` `uploadFiles()` / `app/main.py` `POST /api/upload` |
| Automatic region detection | Required | `app/detector.py` `detect()` |
| Automatic rectangular crop with perspective correction | Required | `app/detector.py` `crop_region()` |
| Explicit feedback when detection fails | Required | `detect()` returns `reason`; the frontend shows it in the status bar |
| Manual fallback editing (drag corners / move the whole quad / rotate 90° / switch candidates) | Extension | Canvas drag logic in `app/static/app.js` |
| Side-by-side result review | Extension | `app/static/app.js` `renderResults()` |
| Batch export | Extension | `app/main.py` `POST /api/export` |
| Downsampling (optional long-edge cap, shrink only) | Required by brief | `app/exporter.py` `downsample()` |
| Watermark (text, nine-grid position, opacity, font scale) | Required by brief | `app/exporter.py` `add_watermark()` |
| Custom labels and filename template | Required by brief | `app/exporter.py` `build_stem()` |
| Sidecar JSON with source and corner coordinates | Extension | `app/exporter.py` `export_item()` |
| Quantitative accuracy evaluation (IoU) | Extension | `tools/eval.py` + `sample_data/` |
| End-to-end smoke test | Extension | `tools/smoke_test.py` |
| Output size and aspect-ratio lock (presets 1:1, 4:3, A-series, or explicit pixels) | Extension | `app/detector.py` `crop_region()` / frontend `optRatio` `optWidth` `optHeight` |
| Scan filters (original, text-sharpen grayscale, colour boost) with live preview | Extension | `app/filters.py` / frontend `optFilter` |

---

## 2. Repository layout

```
project-root/
├── config.json              # every tunable parameter (detection thresholds, upload limits, export defaults)
├── requirements.txt
├── start.bat                # one-click start (install deps + start service + open browser)
├── README.md
├── app/
│   ├── config.py            # loads config.json (falls back to defaults for missing keys)
│   ├── storage.py           # upload ledger persistence (data/manifest.json)
│   ├── detector.py          # detection + perspective crop (core algorithm)
│   ├── exporter.py          # downsampling / watermark / naming / writing to disk
│   ├── filters.py           # image post-processing presets
│   ├── main.py              # FastAPI routes and static mounts
│   └── static/              # index.html / style.css / app.js
├── tools/
│   ├── make_demo_data.py    # generates synthetic scan samples and ground truth
│   ├── eval.py              # IoU accuracy evaluation, writes eval_report.csv
│   └── smoke_test.py        # end-to-end self-test through the HTTP layer
├── sample_data/
│   ├── images/              # 6 synthetic samples
│   └── labels/              # 6 ground-truth files, 7 annotated regions in total
└── data/                    # generated at runtime: uploads / previews / crops / exports / manifest.json
```

---

## 3. Quick start

### Option 1: double-click `start.bat`

It switches to the UTF-8 code page, installs the dependencies, waits three seconds, opens `http://127.0.0.1:8000`, and starts the service.

### Option 2: manual

```bash
cd project-root
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Then open <http://127.0.0.1:8000> in a browser.

Requirements: Python 3.10+ (developed and verified on 3.13); Windows, macOS or Linux. The first `opencv-python` install downloads a few tens of megabytes.

---

## 4. Usage flow

1. Click "Import images" or drag files into the window (jpg/jpeg/png/webp/bmp, up to 60 MB per file, up to 30 files per batch).
2. Every image is detected automatically and the list on the left shows its status: green = detected, amber = low confidence or nothing found, grey = discarded.
3. The centre canvas shows the detected quadrilateral (cyan outline with corner handles):
   - drag a corner to fine-tune it; drag inside the quad to move the whole region;
   - for images with several regions, switch between candidates in the top-right strip;
   - click "Rotate 90°" to correct orientation.
4. Click "Accept" to produce a crop; the "Results" panel on the right shows it and can be viewed full-screen against the original.
5. Set the export options at the bottom: format (jpg/png), quality, long-edge downsample limit, watermark text/position/opacity, label, filename template, output directory.
6. Click "Export all accepted" to write the files in batch (by default to `data/exports/<timestamp>/`).

The filename template supports four placeholders: `{name}` original filename, `{index}` sequence number, `{label}` custom label, `{date}` export date (for example `20261102`).

---

## 5. Algorithm

Detection runs on a grayscale copy scaled so that its long edge is at most `detect_max_side` (1600 by default). Coordinates are scaled back to the original image afterwards, and cropping always happens at **original resolution**.

Three candidate strategies run and their results are merged, then de-duplicated by bounding-box overlap (above IoU 0.6 only the higher-confidence candidate is kept):

| Strategy | Method | Works when |
| --- | --- | --- |
| A Background contrast | Estimate the background from the median colour of a 5% border band, compute the maximum per-pixel channel difference, threshold at `max(8, median + 2.5 × 1.4826 × MAD)` (noise-adaptive), then close/open and find outer contours | Card differs in colour from the background |
| B Canny edges | Adaptive hysteresis thresholds derived from the grayscale median, dilate and close to join edges into rings, find outer contours | Low-contrast cases such as a white card on white |
| C Gradient fallback | When A and B both fail, take strong gradients above `max(18, p90)`, re-close into rings | Background estimation fails completely |

Contour-to-quadrilateral rules:

- area ratio must fall inside `[min_area_ratio, max_area_ratio]` = `[1.5%, 92%]`;
- convex-hull solidity (contour area / hull area) must be at least `min_solidity` = 0.85, which rejects tree-like or hollow contours;
- `cv2.approxPolyDP` is tried with epsilon from 0.015 up to 0.16 to find a convex quadrilateral with exactly four points; if none is found the result degrades to `minAreaRect`;
- confidence = `0.45 × fill ratio + 0.55 × edge support` (Sobel magnitude sampled along the four sides, normalised by p99);
- a candidate below `min_confidence` = 0.45 is still returned but flagged `low_confidence` so the frontend can warn.

Cropping: `order_quad` sorts the corners into TL→TR→BR→BL using sum/difference, then `getPerspectiveTransform` + `warpPerspective` produce an upright rectangle. The output width and height take the longer of each pair of opposite sides. The region is inset by `inset_px` (2 px by default) so background residue is trimmed away.

Images are read with Pillow (`ImageOps.exif_transpose` corrects phone orientation) and written with `cv2.imencode` + `tofile`, which avoids OpenCV failing on non-ASCII paths on Windows.

---

## 6. config.json parameters

| Parameter | Default | Meaning |
| --- | --- | --- |
| `detector.detect_max_side` | 1600 | Long edge of the image used for detection; larger is more accurate but slower |
| `detector.border_ratio` | 0.05 | Width of the border band used to estimate the background (fraction of the short edge) |
| `detector.min_area_ratio` | 0.015 | Minimum area ratio of a candidate region |
| `detector.max_area_ratio` | 0.92 | Maximum area ratio of a candidate (stops the whole sheet being treated as a target) |
| `detector.min_solidity` | 0.85 | Minimum solidity; filters out irregular contours |
| `detector.close_kernel` | 9 | Closing kernel size used by strategy A |
| `detector.max_regions` | 4 | Maximum number of candidate regions returned per image |
| `detector.min_confidence` | 0.45 | Below this value the result is treated as low confidence |
| `detector.inset_px` | 2 | Number of pixels each side is inset during cropping |
| `upload.max_files` | 30 | Maximum number of files per upload |
| `upload.max_file_mb` | 60 | Maximum file size |
| `upload.preview_max_side` | 1600 | Long edge of the preview image served to the frontend |
| `upload.allowed_ext` | jpg/jpeg/png/webp/bmp | Accepted extensions |
| `export.default_format` | jpg | Default export format |
| `export.default_quality` | 92 | Default JPEG quality |
| `export.write_sidecar` | true | Whether a same-named .json sidecar is written by default |

`config.json` changes take effect after restarting the service.

---

## 7. API

| Method and path | Request | Response |
| --- | --- | --- |
| `GET /api/health` | — | `{ok, time}` |
| `GET /api/config` | — | Upload limits and export defaults (used by the frontend on start-up) |
| `POST /api/upload` | multipart, field name `files` (may repeat) | `{items: [{id, name, url, width, height}]}`; a failed item carries `error` |
| `POST /api/detect` | `{image_id}` | `{status: ok/failed, reason: null/no_region/low_confidence, regions: [{quad, confidence, area_ratio}], width, height, detect_ms}` |
| `POST /api/crop` | `{image_id, quad: [[x,y]×4], rotate: 0/90/180/270, target_width?, target_height?, aspect_ratio?, filter_mode?}` | `{url, width, height}` |
| `POST /api/export` | `{items: [{image_id, quad, rotate}], options: {...}}` | `{output_dir, files: [{name, path, width, height}], errors, count}` |

`quad` uses **original-image pixel coordinates** and is most reliable in TL→TR→BR→BL order (the server re-orders and clamps it anyway). See `ExportOptions` in `app/main.py` for the `options` fields.

Static resources: `/media/*` maps to `data/` (previews and crops), `/` maps to the frontend page.

---

## 8. Evaluation method and results

How `tools/eval.py` measures accuracy:

- ground truth is a `.json` file named after the image, containing `{"quad": [[x,y]×4]}` in original-image pixel coordinates;
- the prediction is the candidate with the highest confidence or largest area;
- prediction and ground-truth polygons are scaled onto a mask whose long edge is at most 1200, and **polygon IoU** is computed with `cv2.fillPoly`;
- IoU ≥ 0.85 counts as success, 0.70–0.85 as partial, anything lower as failure.

Results for this project on `sample_data/` (**6 synthetic scans, 7 annotated regions**):

| Image | IoU | Status |
| --- | --- | --- |
| scan_01_white_card | 0.9954 | ok |
| scan_02_postcard_dark | 0.9775 | ok |
| scan_03_two_photos | 0.9957 | ok |
| scan_04_white_on_white | 0.9834 | ok |
| scan_05_perspective | 0.9979 | ok |
| scan_06_small_print | 0.9854 | ok |
| **Summary** | **mean 0.9901** | **ok=7, partial=0, fail=0** |

`scan_03_two_photos` is a two-region sample with 2 annotated regions; both candidates matched correctly. The worst single-region IoU is 0.9775.

Reproduce:

```bash
python tools/make_demo_data.py    # regenerate the synthetic samples and ground truth
python tools/eval.py              # print the table and write eval_report.csv
python tools/smoke_test.py        # end-to-end HTTP self-test, should report 13/13 PASS
```

> **Important caveat**: these numbers come from **synthetic samples** whose backgrounds and cards are generated with gradients and noise, so they do not represent the difficulty of a real scan. To make a credible claim in a report, build a real annotated set in the same format: put real scans in `sample_data/images/` (or a separate directory), annotate them with any tool (LabelMe, CVAT, or this tool's manual corner drag saved as a quad json), point `tools/eval.py` at that directory, and rerun. Expect failures on white-on-white cards, overlapping cards and non-rectangular targets.

---

## 9. Known limitations

- **Not supported**: TIFF / HEIC / RAW; the per-file limit is 60 MB.
- White-on-white cards, very low contrast and strong glare can cause missed detections or offset boxes; adjust the corners by hand.
- When several cards overlap, only the outermost contour may be found.
- Non-rectangular targets (round discs, irregular photos) degrade to a minimum-area rotated rectangle.
- If a card has a thick white border, the boundary may land inside or outside it depending on contrast; expand it manually before accepting.
- No content-level restoration (descreening, dust removal, automatic colour correction).
- The service is a **single-machine local tool**: no user accounts and no concurrency control; `manifest.json` is simple JSON persistence, so it is not designed for several users at once.
- The output directory must be an absolute path (a safety check that prevents accidental overwrites).

---

## 10. Possible extensions

1. Add OCR or content recognition to classify cards automatically and apply labels.
2. Replace pure geometric detection with a lightweight segmentation model trained on a real annotated set (for example a U-Net or a MobileNet segmentation head).
3. Batch job queue with a progress bar and resume-after-interruption (processing is synchronous, one image at a time, today).
4. Accept a dropped folder and mirror its subdirectory structure in the output.
5. Export PDF contact sheets or print layouts.
6. Package as a single-file desktop application (PyInstaller plus an auto-started local port).

---

## 11. Handover notes

- Every tunable parameter lives in `config.json`, so a different scanner background can be accommodated without touching code.
- The algorithm entry point is `app/detector.py::detect`: it takes a BGR array plus the config dictionary and returns `(regions, reason)`. It is decoupled from the web layer and can be called or replaced on its own.
- The interface contract is section 7; the frontend talks to the backend only through those endpoints, so changing the frontend cannot affect the algorithm.
- All runtime data lands in `data/`; deleting that directory clears every upload and export record (files written to a manually specified output directory under `exports/` are not removed).
- Verification commands: `tools/eval.py` for accuracy and `tools/smoke_test.py` for the pipeline. Both should be rerun after any algorithm change.
