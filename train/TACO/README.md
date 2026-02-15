# One-Click Training (Windows)

This folder is ready to train a YOLO model in one click.

## For your friend
1. Install Python 3.10+ (64-bit) and make sure Python is added to `PATH`.
2. Download this repo/folder.
3. Double-click `run_train.bat`.
4. Wait for training to finish.

The script will:
- create `.venv`
- install dependencies
- train the model
- copy the final model to `model/best.pt`

## Output files
- Main run logs/checkpoints: `runs/taco_yolov8n`
- Final model for use: `model/best.pt`
