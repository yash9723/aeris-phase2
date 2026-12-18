"""R2.1: count MAE / RMSE of the AERIS DM-Count model on the ShanghaiTech test splits.

Usage:  python eval/shanghaitech_mae.py [--root datasets/shtech] [--parts A B] [--device cuda]
Writes evidence/mae.json and evidence/mae_per_image.csv. Every test image is used (A: 182, B: 316).
"""
import argparse, csv, json, math, os, sys, time
from pathlib import Path

import cv2
import numpy as np
import torch
from scipy.io import loadmat

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dm_count.models import vgg19  # noqa: E402

MEAN = torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1)
STD = torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1)


def load_model(weights, device):
    model = vgg19(pretrained=False)
    sd = torch.load(weights, map_location="cpu", weights_only=True)
    model.load_state_dict({k.replace("module.", ""): v for k, v in sd.items()})
    return model.to(device).eval()


def gt_count(mat_path):
    return len(loadmat(mat_path)["image_info"][0][0][0][0][0])


def predict(model, img_path, device, max_side):
    bgr = cv2.imread(str(img_path))
    h, w = bgr.shape[:2]
    s = min(1.0, max_side / max(h, w))  # cap huge images to fit 8 GB VRAM; counts are scale-free
    if s < 1.0:
        bgr = cv2.resize(bgr, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    x = torch.from_numpy(rgb).permute(2, 0, 1).float().unsqueeze(0) / 255.0
    x = ((x - MEAN) / STD).to(device)
    with torch.inference_mode():
        mu, _ = model(x)
    return float(mu.sum())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(ROOT / "datasets" / "shtech"))
    ap.add_argument("--weights", default=str(ROOT / "dm_count" / "pretrained_models" / "model_nwpu.pth"))
    ap.add_argument("--parts", nargs="+", default=["A", "B"])
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    ap.add_argument("--max-side", type=int, default=2048)
    ap.add_argument("--limit", type=int, default=0, help="debug: only first N images")
    a = ap.parse_args()

    device = torch.device(a.device)
    model = load_model(a.weights, device)
    out_dir = ROOT / "evidence"
    out_dir.mkdir(exist_ok=True)
    rows, summary = [], {"model": "DM-Count VGG19, NWPU-Crowd weights (not fine-tuned on ShanghaiTech)",
                         "device": str(device), "torch": torch.__version__, "max_side": a.max_side, "parts": {}}
    for part in a.parts:
        img_dir = Path(a.root) / f"part_{part}_final" / "test_data" / "images"
        gt_dir = img_dir.parent / "ground_truth"
        imgs = sorted(img_dir.glob("*.jpg"))[: a.limit or None]
        errs, t0 = [], time.time()
        for p in imgs:
            gt = gt_count(gt_dir / f"GT_{p.stem}.mat")
            pred = predict(model, p, device, a.max_side)
            errs.append(pred - gt)
            rows.append({"part": part, "image": p.name, "gt": gt, "pred": round(pred, 2), "err": round(pred - gt, 2)})
        e = np.array(errs)
        summary["parts"][part] = {
            "images": len(imgs),
            "mae": round(float(np.abs(e).mean()), 2),
            "rmse": round(float(math.sqrt((e ** 2).mean())), 2),
            "mean_signed_error": round(float(e.mean()), 2),
            "seconds": round(time.time() - t0, 1),
        }
        print(part, summary["parts"][part])
    summary["generated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    (out_dir / "mae.json").write_text(json.dumps(summary, indent=2))
    with open(out_dir / "mae_per_image.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)


if __name__ == "__main__":
    main()
