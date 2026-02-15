from pathlib import Path
import shutil
import sys

from ultralytics import YOLO


ROOT = Path(__file__).resolve().parent
DATA_YAML = ROOT / "data.yaml"
RUNS_DIR = ROOT / "runs"
OUTPUT_DIR = ROOT / "model"


def main() -> int:
    if not DATA_YAML.exists():
        print(f"ERROR: Missing dataset config at {DATA_YAML}")
        return 1

    # GPU-safe defaults for a 6 GB VRAM + 8 GB RAM laptop.
    train_args = {
        "data": str(DATA_YAML),
        "epochs": 80,
        "imgsz": 416,
        "batch": 8,
        "workers": 2,
        "project": str(RUNS_DIR),
        "name": "taco_yolov8n",
        "exist_ok": True,
        "patience": 20,
        "cache": False,
        "amp": True,
    }

    model = YOLO("yolov8n.pt")
    results = model.train(**train_args)

    if not results.save_dir:
        print("ERROR: Training finished but save directory was not returned.")
        return 1

    save_dir = Path(results.save_dir)
    best = save_dir / "weights" / "best.pt"
    last = save_dir / "weights" / "last.pt"

    OUTPUT_DIR.mkdir(exist_ok=True)

    if best.exists():
        out_best = OUTPUT_DIR / "best.pt"
        shutil.copy2(best, out_best)
        print(f"Saved best model to: {out_best}")
    elif last.exists():
        out_last = OUTPUT_DIR / "last.pt"
        shutil.copy2(last, out_last)
        print(f"'best.pt' not found; saved last checkpoint to: {out_last}")
    else:
        print(f"ERROR: No weights found in {save_dir / 'weights'}")
        return 1

    print(f"Training outputs: {save_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
