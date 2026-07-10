#!/bin/bash
# Server startup script for MammoCoPilot
cd /root/autodl-tmp/work

# Set Python path so backend module can be imported
export PYTHONPATH=/root/autodl-tmp/work:$PYTHONPATH

# Set environment
export DATABASE_URL=sqlite+aiosqlite:///test.db
export MINIO_ENDPOINT=localhost:9000
export MINIO_ACCESS_KEY=minioadmin
export MINIO_SECRET_KEY=minioadmin
export MINIO_BUCKET=dicom-images
export MODEL_CHECKPOINT_DIR=/root/autodl-tmp/work/checkpoints
export LASGAM_CHECKPOINT=/root/autodl-tmp/work/checkpoints/lasgam_best.pth
export DFFDG_CHECKPOINT=/root/autodl-tmp/work/checkpoints/dffdg_best.pth
export SECRET_KEY=test-secret-key
export DEBUG=true

# Test import
/root/miniconda3/bin/python -c "from backend.main import app; print('FastAPI app loaded OK')"
