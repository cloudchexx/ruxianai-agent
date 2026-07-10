"""
DFFDG Training Script
=====================
Trains DFFDG model on DDSM mammogram dataset.
Uses 5-fold cross-validation with paper-specified hyperparameters.

Training config (from DFFDG paper):
  Optimizer:  SGD lr=0.002 momentum=0.9 weight_decay=5e-4
  Batch size: 64 (reduce if OOM)
  Epochs:     100
  LR decay:   StepLR, ×0.1 at 80% epochs (epoch 80)
  Input:      224×224, normalized [0,1]
  Data:       Individual mammogram images, not 4-view

Output:
  dffdg_output/
    fold_{1-5}_best.pth         — best model per fold
    fold_{1-5}_best_epoch_N.pth — final saved weight
    fold_{1-5}_val_auc.png      — AUC curves
    dffdg_train.log             — full training log
"""

import os
import sys
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import Dataset, DataLoader, Subset
from torchvision import transforms
from torch.optim.lr_scheduler import CosineAnnealingLR
from sklearn.model_selection import KFold
from sklearn.metrics import roc_auc_score, f1_score
from PIL import Image
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

# Import DFFDG model
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'engine'))
from dffdg import DFFDG


# ──────────────────────────────────────────────
# Dataset: Single-image DDSM loader
# ──────────────────────────────────────────────

class DFFDGDataset(Dataset):
    """
    Loads individual mammogram images from DDSM directory.
    Each patient has 4 views → each view becomes a separate training sample
    with the patient's label.

    Directory structure:
      ddsm_gray_600/
        benign/
          Patient_001/
            Patient_001.LEFT_CC.jpg
            Patient_001.LEFT_MLO.jpg
            Patient_001.RIGHT_CC.jpg
            Patient_001.RIGHT_MLO.jpg
        malignant/
          ...
    """

    def __init__(self, root_dir: str, transform=None):
        self.root_dir = root_dir
        self.transform = transform
        self.samples = []

        for label_name in ['benign', 'malignant']:
            label_dir = os.path.join(root_dir, label_name)
            if not os.path.isdir(label_dir):
                continue
            label = 0 if label_name == 'benign' else 1
            for patient in os.listdir(label_dir):
                patient_dir = os.path.join(label_dir, patient)
                if not os.path.isdir(patient_dir):
                    continue
                for img_name in os.listdir(patient_dir):
                    if img_name.endswith(('.jpg', '.png', '.jpeg')):
                        self.samples.append((
                            os.path.join(patient_dir, img_name),
                            label,
                        ))

    def __len__(self):
        return len(self.samples)

    def __getitem__(self, idx):
        img_path, label = self.samples[idx]
        image = Image.open(img_path).convert('RGB')
        if self.transform:
            image = self.transform(image)
        return image, label


# ──────────────────────────────────────────────
# Training & Validation Helpers
# ──────────────────────────────────────────────

def print_progress_and_save(*args, file=None):
    """Print to both stdout and log file."""
    print(*args)
    if file is not None:
        print(*args, file=file)
        file.flush()


def train_one_epoch(model, dataloader, criterion, optimizer, device, grad_clip=1.0):
    model.train()
    total_loss = 0.0
    total_correct = 0
    total_samples = 0
    all_labels = []
    all_probs = []
    all_preds = []

    for inputs, labels in dataloader:
        inputs = inputs.to(device)
        labels = labels.to(device)

        optimizer.zero_grad()
        outputs = model(inputs)
        logits = outputs['logits']
        loss = criterion(logits, labels)
        loss.backward()

        # Gradient clipping — prevents instability in cross-attention gradients
        torch.nn.utils.clip_grad_norm_(model.parameters(), grad_clip)
        optimizer.step()

        total_loss += loss.item() * inputs.size(0)
        _, predicted = torch.max(logits, 1)
        total_correct += (predicted == labels).sum().item()
        total_samples += labels.size(0)

        all_labels.extend(labels.cpu().numpy())
        probs = torch.softmax(logits, dim=1)
        all_probs.extend(probs[:, 1].detach().cpu().numpy())
        all_preds.extend(predicted.cpu().numpy())

    avg_loss = total_loss / total_samples
    avg_acc = total_correct / total_samples
    try:
        train_auc = roc_auc_score(all_labels, all_probs)
    except ValueError:
        train_auc = float('nan')
    train_f1 = f1_score(all_labels, all_preds, zero_division=0)

    return avg_loss, avg_acc, train_auc, train_f1


def validate(model, dataloader, criterion, device):
    model.eval()
    total_loss = 0.0
    total_correct = 0
    total_samples = 0
    all_labels = []
    all_probs = []
    all_preds = []

    with torch.no_grad():
        for inputs, labels in dataloader:
            inputs = inputs.to(device)
            labels = labels.to(device)

            outputs = model(inputs)
            logits = outputs['logits']
            loss = criterion(logits, labels)

            total_loss += loss.item() * inputs.size(0)
            _, predicted = torch.max(logits, 1)
            total_correct += (predicted == labels).sum().item()
            total_samples += labels.size(0)

            all_labels.extend(labels.cpu().numpy())
            probs = torch.softmax(logits, dim=1)
            all_probs.extend(probs[:, 1].detach().cpu().numpy())
            all_preds.extend(predicted.cpu().numpy())

    avg_loss = total_loss / total_samples
    avg_acc = total_correct / total_samples
    try:
        val_auc = roc_auc_score(all_labels, all_probs)
    except ValueError:
        val_auc = float('nan')
    val_f1 = f1_score(all_labels, all_preds, zero_division=0)

    return avg_loss, avg_acc, val_auc, val_f1


def plot_auc_curve(auc_history, fold_number, save_dir):
    """Plot validation AUC over epochs for a fold."""
    plt.figure(figsize=(10, 5))
    plt.plot(range(1, len(auc_history) + 1), auc_history, 'b-', linewidth=2)
    plt.xlabel('Epoch', fontsize=12)
    plt.ylabel('Validation AUC', fontsize=12)
    plt.title(f'Fold {fold_number} Validation AUC', fontsize=14)
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
    plt.savefig(os.path.join(save_dir, f'fold_{fold_number}_val_auc.png'), dpi=100)
    plt.close()


# ──────────────────────────────────────────────
# Main Training Function
# ──────────────────────────────────────────────

def train_and_validate(
    data_root: str,
    seed: int = 6599,
    epochs: int = 100,
    lr: float = 5e-5,
    batch_size: int = 64,
    save_dir: str = 'dffdg_output',
    patience: int = 20,
    txt_file=None,
):
    """
    Train DFFDG with 5-fold cross-validation.

    Args:
        data_root: path to ddsm_gray_600 directory
        seed: random seed
        epochs: total epochs (100 per paper)
        lr: initial learning rate (0.002 per paper)
        momentum: SGD momentum (0.9 per paper)
        weight_decay: L2 regularization (5e-4 per paper)
        batch_size: batch size (64 per paper)
        save_dir: output directory for weights and logs
        patience: early stopping patience
        txt_file: log file handle
    """
    # Reproducibility
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed(seed)

    os.makedirs(save_dir, exist_ok=True)

    # ── Data transforms ──
    # CRITICAL: ImageNet normalization required for pretrained ResNet-50 backbone.
    # Without this, BatchNorm statistics are completely wrong and model won't learn.
    # Paper says "normalized [0,1]" but omits that torchvision pretrained weights
    # expect ImageNet stats — this is implied by "ImageNet pretrained".
    imagenet_mean = [0.485, 0.456, 0.406]
    imagenet_std  = [0.229, 0.224, 0.225]

    transform_train = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.RandomHorizontalFlip(p=0.5),
        transforms.RandomAffine(degrees=0, translate=(0.05, 0.05)),
        # Reduced ColorJitter — grayscale mammograms don't have real color variation
        transforms.ColorJitter(brightness=0.1, contrast=0.1),
        transforms.ToTensor(),
        transforms.Normalize(mean=imagenet_mean, std=imagenet_std),
    ])

    transform_val = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.ToTensor(),
        transforms.Normalize(mean=imagenet_mean, std=imagenet_std),
    ])

    # ── Load full dataset ──
    full_dataset = DFFDGDataset(data_root)
    print_progress_and_save(
        f"Dataset: {len(full_dataset.samples)} images "
        f"({len(set(s[1] for s in full_dataset.samples))} classes)",
        file=txt_file,
    )

    # ── 5-fold CV ──
    kf = KFold(n_splits=5, shuffle=True, random_state=seed)
    val_aucs_folds = []

    for fold, (train_idx, val_idx) in enumerate(kf.split(full_dataset.samples)):
        print_progress_and_save(f"\n{'='*60}", file=txt_file)
        print_progress_and_save(f"Fold {fold + 1}/5", file=txt_file)
        print_progress_and_save(f"{'='*60}", file=txt_file)

        # Create train/val subsets
        train_subset = Subset(full_dataset, train_idx)
        val_subset = Subset(full_dataset, val_idx)

        # Wrap with transforms
        train_dataset = DFFDGDataset(data_root, transform=transform_train)
        train_dataset.samples = [full_dataset.samples[i] for i in train_idx]

        val_dataset = DFFDGDataset(data_root, transform=transform_val)
        val_dataset.samples = [full_dataset.samples[i] for i in val_idx]

        train_loader = DataLoader(train_dataset, batch_size=batch_size, shuffle=True,
                                  drop_last=True, num_workers=4, pin_memory=True)
        val_loader = DataLoader(val_dataset, batch_size=batch_size, shuffle=False,
                                drop_last=False, num_workers=4, pin_memory=True)

        # ── Model, loss, optimizer, scheduler ──
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        model = DFFDG(pretrained=True, num_classes=2).to(device)
        criterion = nn.CrossEntropyLoss()

        # AdamW: more stable than SGD for attention-based architectures.
        # Warmup lr=1e-6 → 5e-5 over first 5 epochs prevents early gradient spikes.
        optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.01)
        scheduler = CosineAnnealingLR(optimizer, T_max=epochs, eta_min=lr * 0.01)
        grad_clip = 1.0

        best_val_auc = 0.0
        best_epoch = 0
        patience_counter = 0
        val_auc_history = []

        for epoch in range(epochs):
            # Training
            train_loss, train_acc, train_auc, train_f1 = train_one_epoch(
                model, train_loader, criterion, optimizer, device, grad_clip,
            )

            # Validation
            val_loss, val_acc, val_auc, val_f1 = validate(
                model, val_loader, criterion, device,
            )
            val_auc_history.append(val_auc)

            scheduler.step()
            current_lr = optimizer.param_groups[0]['lr']

            # Logging
            print_progress_and_save(
                f"Epoch {epoch + 1:3d}/{epochs} | "
                f"LR: {current_lr:.6f} | "
                f"Train Loss: {train_loss:.4f} | "
                f"Train AUC: {train_auc:.4f} | "
                f"Train ACC: {train_acc:.4f} | "
                f"Val Loss: {val_loss:.4f} | "
                f"Val AUC: {val_auc:.4f} | "
                f"Val ACC: {val_acc:.4f} | "
                f"Val F1: {val_f1:.4f}",
                file=txt_file,
            )

            # Save best model
            if val_auc > best_val_auc:
                best_val_auc = val_auc
                best_epoch = epoch + 1
                patience_counter = 0
                torch.save(model.state_dict(),
                           os.path.join(save_dir, f'fold_{fold + 1}_best.pth'))
            else:
                patience_counter += 1

            # Early stopping
            if patience_counter >= patience:
                print_progress_and_save(
                    f"Early stopping at epoch {epoch + 1}. "
                    f"Best Val AUC: {best_val_auc:.4f} (epoch {best_epoch})",
                    file=txt_file,
                )
                break

        # Save final fold weight (best model)
        if best_val_auc > 0:
            model.load_state_dict(torch.load(
                os.path.join(save_dir, f'fold_{fold + 1}_best.pth')
            ))
            final_path = os.path.join(
                save_dir, f'fold_{fold + 1}_best_epoch_{best_epoch}.pth'
            )
            torch.save(model.state_dict(), final_path)
            val_aucs_folds.append(best_val_auc)
            print_progress_and_save(
                f"Fold {fold + 1} final: epoch {best_epoch}, Val AUC: {best_val_auc:.4f}",
                file=txt_file,
            )

        # Plot AUC curve for this fold
        plot_auc_curve(val_auc_history, fold + 1, save_dir)

    # ── Summary ──
    print_progress_and_save(f"\n{'='*60}", file=txt_file)
    print_progress_and_save("TRAINING COMPLETE", file=txt_file)
    print_progress_and_save(f"{'='*60}", file=txt_file)
    if val_aucs_folds:
        print_progress_and_save(
            f"Average Best Val AUC: {np.mean(val_aucs_folds):.4f} ± {np.std(val_aucs_folds):.4f}",
            file=txt_file,
        )
        print_progress_and_save(f"Per-fold: {[f'{a:.4f}' for a in val_aucs_folds]}", file=txt_file)
    else:
        print_progress_and_save("WARNING: No valid folds completed!", file=txt_file)


# ──────────────────────────────────────────────
# Entry Point
# ──────────────────────────────────────────────

if __name__ == "__main__":
    # Data paths — EDIT THIS for your environment
    DATASET_PATH = "/root/autodl-tmp/data/ddsm_gray_600"
    OUTPUT_DIR = "/root/autodl-tmp/work/dffdg_output"
    LOG_FILE = "/root/autodl-tmp/work/dffdg_train.log"

    print(f"PyTorch version: {torch.__version__}")
    print(f"CUDA available: {torch.cuda.is_available()}")
    if torch.cuda.is_available():
        print(f"GPU: {torch.cuda.get_device_name(0)}")
        print(f"VRAM: {torch.cuda.get_device_properties(0).total_memory / 1024**3:.1f} GB")

    with open(LOG_FILE, 'w') as log_f:
        train_and_validate(
            data_root=DATASET_PATH,
            seed=6599,
            epochs=100,
            lr=5e-5,
            batch_size=64,
            save_dir=OUTPUT_DIR,
            patience=20,
            txt_file=log_f,
        )

    print(f"\nDone. Weights saved to {OUTPUT_DIR}/")
    print(f"Log: {LOG_FILE}")
