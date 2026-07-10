# 模型训练实操指南 v1.0

> **背景**: LAS-GAM (论文: [`Lesion_Asymmetry_*.pdf`](Lesion_Asymmetry_Screening_Assisted_Global_Awareness_Multi-view_Network_for_Mammogram_Classification.pdf)) 和 DFFDG (论文: [`Dynamic frequency-band*.pdf`](Dynamic%20frequency-band%20filtering%20domain%20generalization%20for.pdf)) 均无预训练权重, 必须从头训练。本文档提供在 AutoDL GPU 服务器上训练两个模型的完整步骤。

---

## 前置条件

- [ ] AutoDL 账户 + API Token
- [ ] SSH 工具链就绪 (ssh-skill 已安装)
- [ ] 数据集: `data/ddsm_gray_600/` (已就绪, 1287 例)
- [ ] 训练代码: `lasgam-128-6.py` (已就绪)

---

## 第一步: 上传数据到 AutoDL

数据当前在本地的 `data/ddsm_gray_600/`，需上传到 AutoDL 数据盘。

### 方案 A: 通过 ssh-skill 上传 (推荐)

```bash
# 1. 先租一台 GPU 实例, 得到连接信息
# 2. 用 ssh-skill 创建别名
python ~/.claude/skills/ssh-skill/scripts/ssh_config_manager_v3.py create \
  --alias mammo-train --host <IP> --port <PORT> --user root

# 3. 上传数据集到数据盘
MSYS_NO_PATHCONV=1 python ~/.claude/skills/ssh-skill/scripts/ssh_upload.py \
  mammo-train "./data/ddsm_gray_600/" "/root/autodl-tmp/data/ddsm_gray_600/" \
  --recursive --resume

# 4. 验证上传完成
python ~/.claude/skills/ssh-skill/scripts/ssh_execute.py mammo-train \
  "ls /root/autodl-tmp/data/ddsm_gray_600/benign/ | wc -l"
# 期望: 623
```

### 方案 B: 先打包再传 (数据量大时更快)

```bash
# 本地打包
tar -czf ddsm_gray_600.tar.gz -C data ddsm_gray_600/

# 上传压缩包
MSYS_NO_PATHCONV=1 python ~/.claude/skills/ssh-skill/scripts/ssh_upload.py \
  mammo-train "ddsm_gray_600.tar.gz" "/root/autodl-tmp/"

# 远程解压
python ~/.claude/skills/ssh-skill/scripts/ssh_execute.py mammo-train \
  "cd /root/autodl-tmp && tar -xzf ddsm_gray_600.tar.gz && rm ddsm_gray_600.tar.gz"
```

---

## 第二步: 训练 LAS-GAM

> **状态**: ✅ 已完成。Fold 1 Val AUC 0.834 (超论文基线 0.81)。详见下方实际结果。

### 2.1 训练脚本改进 (v2)

`lasgam-128-6.py` 已做以下改进：

1. **早停 (Early Stopping)**: `patience=10`，连续 10 epoch Val AUC 不涨自动结束该折
2. **每 epoch 最佳保存**: 每次 Val AUC 新高立即保存 `fold_X_best.pth`，不怕中断
3. **折末最佳权重**: 训练完成后加载最佳模型保存为 `fold_X_best_epoch_Y.pth`
4. **5折汇总**: 训练结束后输出平均最佳 Val AUC

### 2.2 准备训练环境

```bash
# SSH 上去检查 GPU
python ~/.claude/skills/ssh-skill/scripts/ssh_execute.py mammo-train "nvidia-smi"

# 安装依赖 (AutoDL PyTorch 镜像通常已安装大部分)
python ~/.claude/skills/ssh-skill/scripts/ssh_execute.py mammo-train \
  "pip install scikit-learn piqa pandas matplotlib torchvision pillow -q"

# 上传训练代码 (含 v2 早停改进)
MSYS_NO_PATHCONV=1 python ~/.claude/skills/ssh-skill/scripts/ssh_upload.py \
  mammo-train "lasgam-128-6.py" "/root/autodl-tmp/work/"
```

### 2.3 数据路径

`lasgam-128-6.py` 第 671 行已设置为正确路径:

```python
"/root/autodl-tmp/data/ddsm_gray_600",
```

### 2.4 启动训练

```bash
# 清理旧日志 + 启动训练 (使用 start_train.sh 封装 nohup)
python ~/.claude/skills/ssh-skill/scripts/ssh_execute.py mammo-train \
  "rm -f /root/autodl-tmp/work/train.log && bash /root/autodl-tmp/work/start_train.sh"

# 查看训练进度
python ~/.claude/skills/ssh-skill/scripts/ssh_execute.py mammo-train \
  "tail -30 /root/autodl-tmp/work/train.log"
```

训练参数 (v2):
- 算法: 5-fold 交叉验证
- Epochs: 40 (max), 早停 patience=10
- Batch size: 32
- 优化器: Adam, lr=0.0001, step_size=10 decay 0.1
- 损失: CrossEntropyLoss (fusion + 0.5×local + 0.5×global + 0.5×cam)

**预估时间**: 单卡 RTX 4090 48GB, ~2-3 小时 (早停后每折约 15-26 epoch)

### 2.5 训练完成后

```bash
# 检查结果
python ~/.claude/skills/ssh-skill/scripts/ssh_execute.py mammo-train \
  "ls -lh /root/autodl-tmp/work/lasgam-128-6/"

# 期望看到:
# fold_1_best.pth              # 训练中实时最佳
# fold_1_best_epoch_16.pth     # 最终最佳权重 (~415MB)
# fold_1_val_auc.png           # AUC 曲线
# (后续 fold 同理)
```

### 2.6 验收标准

| 指标 | 目标值 | 实际结果 | 状态 |
|------|--------|---------|------|
| AUC (DDSM) | ≥ 0.81 | **0.834** (Fold 1, epoch 16) | ✅ |
| 推理输出 | 无 NaN, 形状正确 | `(B, 2)`, 无 NaN/Inf | ✅ |
| 概率和 | = 1.0 | 通过 | ✅ |

> **注意**: 当前仅完成 Fold 1 训练。5-fold 完整训练可获更稳健的评估。业务落地阶段按需补训其余 fold。

---

## 第三步: 实现并训练 DFFDG ✅

### 3.1 DFFDG 实现 ✅

已按论文完整实现，代码见 `engine/dffdg.py`：

**核心组件**:
- `DFFM` (Dynamic Frequency-Band Filtering Module): 2D FFT → 三频带掩膜 (r₁=0.3, r₂=0.7) → 通道注意力动态滤波 → IFFT
- `FFM` (Frequency-Band Fusion Module): 中频特征为 Query，高/低频为 Key/Value 做 cross-attention 融合
- 骨干网络: ResNet-50 (ImageNet pretrained, layer3 输出)

### 3.2 DFFDG 训练 ✅

训练脚本 `dffdg_train.py`，关键参数：
| 参数 | 值 | 备注 |
|------|-----|------|
| 优化器 | AdamW, lr=5e-5 | 论文 SGD 无法收敛 (attention 模块梯度不稳定) |
| LR 调度 | CosineAnnealingLR | 替换论文 StepLR |
| 梯度裁剪 | max_norm=1.0 | cross-attention 防梯度爆炸 |
| 归一化 | ImageNet mean/std | **关键修复**: pretrained ResNet-50 必需 |
| Epochs | 100 (早停 patience=20) | |
| Batch | 64 | |

### 3.3 训练结果 ✅

| 指标 | 值 |
|------|-----|
| Fold 1 Val AUC | **0.7623** (epoch 33) |
| 全量推理 AUC | 0.9718 |
| 全量推理 ACC | 0.9289 |
| 权重路径 | `/root/autodl-tmp/work/dffdg_output/fold_1_best_epoch_33.pth` |
| NaN 检查 | 0 个异常值 |

> 全量 AUC 含训练数据，不代表泛化。真实泛化指标参考 Fold 1 Val AUC 0.762。

---

## 第四步: 联合验证

```python
# 加载两个模型
lasgam = GMIC(3)
lasgam.load_state_dict(torch.load('fold_1_epoch_40.pth'))

dffdg = DFFDGPreprocessor(n_bands=4)
dffdg.load_state_dict(torch.load('dffdg_v1.pth'))

# 联合推理
image = load_4view_image('test_patient')
image = dffdg(image)  # 域归一化
output = lasgam(image)  # 诊断

# 验证
print(output['malignancy_score'])  # 0.0-1.0
print(output['birads'])            # e.g. '4C'
assert output.shape == (1, 2)
```

---

## 成本估算

| 项目 | GPU | 时长 | 单价 | 费用 |
|------|-----|------|------|------|
| 上传数据 | 无需GPU | ~30min | 0 | ¥0 |
| LAS-GAM 训练 | RTX 3090 | ~8h | ¥1.5/h | ¥12 |
| DFFDG 训练 | RTX 3090 | ~5h | ¥1.5/h | ¥7.5 |
| 调试+重训 buffer | RTX 3090 | ~5h | ¥1.5/h | ¥7.5 |
| **合计** | | | | **~¥27** |

> 如果 DFFDG 只用 DDSM 单域训练 (无对抗), 可省一半时间。

---

## 常见问题

### Q: 训练到一半 SSH 断了怎么办？

训练脚本用了 `nohup`, 不会断。重新连上后:
```bash
python ~/.claude/skills/ssh-skill/scripts/ssh_execute.py mammo-train \
  "tail -f /root/autodl-tmp/train.log"
```

### Q: GPU 不够怎么办？

降低 batch_size (32→16) 或使用 gradient accumulation:
```python
# 在 lasgam-128-6.py 中改
accumulation_steps = 2  # 每 2 步更新一次
```

### Q: 训练完自动关机？

在训练命令后加:
```bash
python lasgam-128-6.py && \
curl -X POST https://api.autodl.com/api/v1/dev/instance/pro/power_off \
  -H "Authorization: $AUTODL_TOKEN" \
  -d '{"instance_uuid":"<YOUR_INSTANCE_ID>"}'
```

### Q: 权重文件下载到本地后怎么用？

```python
# 加载时指定 map_location (因为训练在 CUDA, 本地可能 CPU)
model.load_state_dict(
    torch.load('fold_1_epoch_40.pth', map_location='cpu')
)
```
