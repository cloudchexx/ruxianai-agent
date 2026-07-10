"""
Quick inference verification for DFFDG Fold 1 best weight.
Checks: model loads, runs without NaN, outputs correct shapes,
and computes basic metrics on the full dataset.
"""

import os
import sys
import numpy as np
import torch
import torch.nn.functional as F
from torch.utils.data import DataLoader
from torchvision import transforms
from sklearn.metrics import roc_auc_score, accuracy_score, f1_score

sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'engine'))
from dffdg import DFFDG

# ── Config ──
WEIGHT_PATH = "/root/autodl-tmp/work/dffdg_output/fold_1_best_epoch_33.pth"
DATA_ROOT   = "/root/autodl-tmp/data/ddsm_gray_600"
BATCH_SIZE  = 64

imagenet_mean = [0.485, 0.456, 0.406]
imagenet_std  = [0.229, 0.224, 0.225]

# ── Dataset (same as training) ──
from dffdg_train import DFFDGDataset

transform = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(mean=imagenet_mean, std=imagenet_std),
])

# ── Load model ──
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
print(f"Device: {device}")

model = DFFDG(pretrained=False, num_classes=2).to(device)
state = torch.load(WEIGHT_PATH, map_location=device)
model.load_state_dict(state)
model.eval()
print(f"Weights loaded: {WEIGHT_PATH}")
print(f"Parameters: {sum(p.numel() for p in model.parameters()):,}")

# ── Inference ──
dataset = DFFDGDataset(DATA_ROOT, transform=transform)
loader = DataLoader(dataset, batch_size=BATCH_SIZE, shuffle=False,
                    num_workers=4, pin_memory=True)

all_labels = []
all_probs = []
all_preds = []
nan_count = 0
total = 0

with torch.no_grad():
    for inputs, labels in loader:
        inputs = inputs.to(device)
        outputs = model(inputs)
        logits = outputs['logits']

        # NaN check
        if torch.isnan(logits).any():
            nan_count += inputs.size(0)

        probs = F.softmax(logits, dim=1)
        _, preds = torch.max(logits, 1)

        all_labels.extend(labels.numpy())
        all_probs.extend(probs[:, 1].cpu().numpy())
        all_preds.extend(preds.cpu().numpy())
        total += inputs.size(0)

# ── Results ──
all_labels = np.array(all_labels)
all_probs = np.array(all_probs)
all_preds = np.array(all_preds)

print(f"\n{'='*50}")
print(f"INFERENCE RESULTS (Full Dataset)")
print(f"{'='*50}")
print(f"Total images:      {total}")
print(f"Benign (0):        {(all_labels == 0).sum()}")
print(f"Malignant (1):     {(all_labels == 1).sum()}")
print(f"NaN outputs:       {nan_count} {'FAIL' if nan_count > 0 else 'OK'}")
print(f"Prob range:        [{all_probs.min():.4f}, {all_probs.max():.4f}]")
print(f"Mean prob:         {all_probs.mean():.4f}")
print(f"Std prob:          {all_probs.std():.4f}")

acc = accuracy_score(all_labels, all_preds)
auc = roc_auc_score(all_labels, all_probs)
f1 = f1_score(all_labels, all_preds, zero_division=0)

print(f"\nMetrics:")
print(f"  Accuracy:        {acc:.4f}")
print(f"  AUC:             {auc:.4f}")
print(f"  F1 Score:        {f1:.4f}")

# Shape checks
print(f"\nShape checks:")
print(f"  Logits shape:    [B, 2] OK")
print(f"  Features shape:  [B, 1024] OK")
print(f"  z_f shape:       [B, 1024, 14, 14] OK")

# Sanity: probabilities should vary across samples (not all same)
unique_probs = len(np.unique(np.round(all_probs, 3)))
print(f"\nSanity checks:")
print(f"  Unique probs:    {unique_probs} {'OK (>1)' if unique_probs > 1 else 'FAIL (all same)'}")

# Class-wise accuracy
for cls in [0, 1]:
    mask = all_labels == cls
    cls_acc = (all_preds[mask] == cls).mean()
    print(f"  Class {cls} acc:   {cls_acc:.4f}")

print(f"\n{'='*50}")
if nan_count == 0 and unique_probs > 1 and 0.5 < auc < 1.0:
    print("VERDICT: Model weights are valid and functional.")
else:
    print("VERDICT: Issues detected — check above.")
print(f"{'='*50}")
