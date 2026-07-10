# 模型集成规范: DFFDG + LAS-GAM v2.0

> **⚠️ 状态**: Phase 0–2 完成。两个模型均已训练，联合推理流水线验证通过，诊断引擎 API 已部署。
> 推理封装代码: `backend/engine/lasgam.py`, `backend/engine/dffdg.py`, `backend/engine/diagnosis.py`
> 训练步骤见 [`10-model-training-guide.md`](10-model-training-guide.md)。

## 概述

本文档描述 DFFDG + LAS-GAM 2-stage cascade 诊断引擎的完整集成方案。

## 模型资产状态

| 模型 | 代码 | 论文 | 权重 | API 封装 | 状态 |
|------|------|------|------|---------|------|
| LAS-GAM | ✅ `engine/lasgam/lasgam-128-6.py` | ✅ | ✅ `lasgam_best.pth`, AUC 0.834 | ✅ `backend/engine/lasgam.py` | ✅ 完成 |
| DFFDG | ✅ `engine/dffdg/dffdg.py` | ✅ | ✅ `dffdg_best.pth`, Val AUC 0.762 | ✅ `backend/engine/dffdg.py` | ✅ 完成 |
| 联合推理 | ✅ `scripts/joint_inference.py` | — | 100 患者 AUC 0.999/0.928 | ✅ `backend/engine/diagnosis.py` | ✅ 完成 |

### 推理 API 快速参考

```python
from backend.engine.dffdg import DFFDGInference
from backend.engine.lasgam import LASGAMInference
from backend.engine.diagnosis import DiagnosisPipeline

# Stage 1: DFFDG per-view screening (ImageNet normalization)
dffdg = DFFDGInference()  # lazy-loads dffdg_best.pth
screen_result = dffdg.predict_views(images)  # → risk_level: normal|suspicious|urgent

# Stage 2: LAS-GAM 4-view diagnosis (mammogram-specific normalization!)
lasgam = LASGAMInference()  # lazy-loads lasgam_best.pth
result = lasgam.predict(images)  # → fusion_score + CAM heatmaps + ROI coords + asymmetry

# Full 2-stage pipeline
pipeline = DiagnosisPipeline()
output = await pipeline.run(images)  # → stage1 + stage2 + lesions + contralateral
```

---

## 1. 现有 LAS-GAM 架构分析

来源: `lasgam-128-6.py`

```
GMIC (主模型)
│
├── FourViewResNet (backbone)
│   ├── cc  = ResNet34 ([:-2] → [B,512,19,19])  ← L-CC 和 R-CC 共享
│   └── mlo = ResNet34 ([:-2] → [B,512,19,19])  ← L-MLO 和 R-MLO 共享
│
├── CrossViewAttention (跨视图)
│   └── L-MLO ↔ L-CC, R-MLO ↔ R-CC 注意力交换
│
├── CAM + ROI (病灶筛选)
│   ├── caml/camr: Conv2d(512→1) → sigmoid → 显著性图
│   ├── retrieve_roi(): 基于 CAM 裁剪候选 patches
│   ├── select_patches_based_on_ssim(): 双侧 SSIM 不对称筛选
│   └── local (ResNet18 [:-1]): 提取 patch 特征
│
├── 三路分类头
│   ├── global_head:  [2048→512→2]
│   ├── local_head:   [2048→512→2]
│   └── fusion_head:  [4096→2048→512→2]
│
└── AllViewsAvgPool: 4-view GAP → concat → [2048]
```

**输入**: `x [B, 4, 3, H, W]` (L-CC, L-MLO, R-CC, R-MLO)
**输出**: `output_fusion, output_local, output_global, cam_final, concat_fusion`

---

## 2. DFFDG 集成方案

### 2.1 MVP 方案: 前置频带归一化 (推荐)

DFFDG 作为输入预处理层，放置在 LAS-GAM 之前:

```
原始图像 → DFFDG 频带归一化 → 域归一化图像 → LAS-GAM
```

**优点**: 解耦，DFFDG 可独立训练/验证；不改动 LAS-GAM 内部
**缺点**: 可能丢失少量信息

### 2.2 实现伪代码

```python
class DFFDGPreprocessor(nn.Module):
    """
    动态频带滤波域泛化预处理

    原理: 不同设备/医院的乳腺摄影在频域上的差异主要集中在
    特定频带的幅度谱上。通过可学习的频带滤波，抑制域相关的
    频带分量，保留域不变的诊断相关信息。

    Args:
        n_bands: 频带数量 (默认 4: 极低/低/中/高)
        input_channels: 输入通道数 (默认 3, RGB)
    """
    def __init__(self, n_bands=4, input_channels=3):
        super().__init__()
        self.n_bands = n_bands
        self.input_channels = input_channels

        # 每个频带一个可学习的增益参数
        # 形状: [n_bands, 1, 1] → 广播到全图
        self.band_gains = nn.Parameter(torch.ones(n_bands))
        self.band_biases = nn.Parameter(torch.zeros(n_bands))

        # 频带分割 (在频率域中的半径阈值)
        # 归一化频率: 0~1 (0=DC, 1=Nyquist)
        h_band_edges = torch.linspace(0, 1, n_bands + 1)[1:]  # [0.25, 0.5, 0.75, 1.0]
        self.register_buffer('band_edges', h_band_edges)

    def _create_band_masks(self, H, W):
        """为每个频带创建频率域 mask"""
        center_h, center_w = H // 2, W // 2
        y = torch.arange(H).float() - center_h
        x = torch.arange(W).float() - center_w
        y, x = y.view(-1, 1), x.view(1, -1)
        dist = torch.sqrt(y**2 + x**2)
        dist = dist / max(H, W) * 2  # 归一化到 [0, 1]

        masks = []
        prev_edge = 0.0
        for edge in self.band_edges:
            mask = (dist >= prev_edge) & (dist < edge)
            masks.append(mask.float())
            prev_edge = edge
        # masks: list of [H, W] tensors
        return torch.stack(masks, dim=0)  # [n_bands, H, W]

    def forward(self, x):
        """
        x: [B, C, H, W] 单张图像
        return: [B, C, H, W] 域归一化后的图像
        """
        B, C, H, W = x.shape

        # FFT
        X_freq = torch.fft.fft2(x, dim=(-2, -1))
        amp = torch.abs(X_freq)
        phase = torch.angle(X_freq)

        # 创建频带 mask
        band_masks = self._create_band_masks(H, W).to(x.device)  # [n_bands, H, W]

        # 逐通道处理
        amp_filtered_list = []
        for c in range(C):
            amp_c = amp[:, c, :, :]  # [B, H, W]

            amp_band_filtered = torch.zeros_like(amp_c)
            for b_idx in range(self.n_bands):
                band_energy = amp_c * band_masks[b_idx]  # [B, H, W]
                # 应用可学习增益和偏置
                band_adjusted = band_energy * self.band_gains[b_idx] + self.band_biases[b_idx]
                amp_band_filtered = amp_band_filtered + band_adjusted

            amp_filtered_list.append(amp_band_filtered)

        amp_filtered = torch.stack(amp_filtered_list, dim=1)  # [B, C, H, W]

        # 重建
        X_filtered = amp_filtered * torch.exp(1j * phase)
        x_filtered = torch.fft.ifft2(X_filtered, dim=(-2, -1)).real

        return x_filtered


class MammoCoPilotModel(nn.Module):
    """
    MammoCoPilot 完整诊断模型
    = DFFDG 前置归一化 + 筛查头 + LAS-GAM
    """
    def __init__(self, use_dffdg=True):
        super().__init__()

        # DFFDG: 域泛化前置层
        self.use_dffdg = use_dffdg
        if use_dffdg:
            self.dffdg = DFFDGPreprocessor(n_bands=4)

        # LAS-GAM: 从 lasgam-128-6.py 移植
        self.lasgam = GMIC(input_channels=3)

        # Stage 1 筛查头: 使用 LAS-GAM backbone 的浅层特征
        self.screen_feature_dim = 256  # 假设浅层特征维度
        self.screen_head = nn.Sequential(
            nn.Linear(self.screen_feature_dim, 128),
            nn.ReLU(inplace=True),
            nn.Dropout(0.3),
            nn.Linear(128, 3)  # normal / suspicious / urgent
        )

    def extract_shallow_features(self, x):
        """
        从 LAS-GAM backbone 提取浅层特征用于筛查
        使用 FourViewResNet 的中间层输出
        """
        image_dict = {
            "L-CC":  x[:, 0],
            "L-MLO": x[:, 1],
            "R-CC":  x[:, 2],
            "R-MLO": x[:, 3]
        }

        # 直接使用 backbone (跳过注意力 + CAM + 分类头)
        feature_dict = self.lasgam.four_view_resnet(image_dict)
        # feature_dict: { view: [B, 512, 19, 19] }

        # GAP → 拼接四视图
        pooled = []
        for view in ['L-CC', 'L-MLO', 'R-CC', 'R-MLO']:
            feat = feature_dict[view]  # [B, 512, 19, 19]
            pooled.append(feat.mean(dim=[-2, -1]))  # [B, 512]

        concat = torch.cat(pooled, dim=1)  # [B, 2048]

        # 降维 → 筛查特征
        return concat[:, :self.screen_feature_dim]  # [B, 256]

    def forward_screen(self, x):
        """Stage 1: 快速筛查"""
        features = self.extract_shallow_features(x)
        logits = self.screen_head(features)  # [B, 3]

        # MC Dropout 估计不确定性
        # (训练时多次 forward, 取方差)
        return logits

    def forward_full(self, x):
        """Stage 2: 完整 LAS-GAM 诊断"""
        return self.lasgam(x)

    def forward(self, x, mode='screen'):
        """
        Args:
            x: [B, 4, 3, H, W]
            mode: 'screen' | 'full'

        Returns:
            screen mode: logits [B, 3]
            full mode: (output_fusion, output_local, output_global, cam_final, concat_fusion)
        """
        # DFFDG 前置归一化 (每个视图独立处理)
        if self.use_dffdg:
            x_views = []
            for i in range(4):
                x_views.append(self.dffdg(x[:, i]))
            x = torch.stack(x_views, dim=1)  # [B, 4, 3, H, W]

        if mode == 'screen':
            return self.forward_screen(x)
        else:
            return self.forward_full(x)
```

---

## 3. 筛查输出到诊断输入的数据流

```python
class DiagnosisPipeline:
    """诊断流水线控制器"""

    ESCALATION_THRESHOLDS = {
        'suspicious_min': 0.05,    # malignancy_risk > 0.05 → suspicious
        'urgent_min': 0.30,        # malignancy_risk > 0.30 → urgent
        'uncertainty_min': 0.30,   # 不确定性 > 0.3 → 升级 (即使风险低)
    }

    def __init__(self, model: MammoCoPilotModel, device='cuda'):
        self.model = model.to(device)
        self.device = device

    def stage1_screen(self, image_tensor):
        """
        一级筛查
        返回: { risk, confidence, uncertainty, escalated }
        """
        self.model.eval()
        with torch.no_grad():
            # MC Dropout: 多次前向估计不确定性
            logits_list = []
            for _ in range(10):
                self.model.train()  # 启用 dropout
                logits = self.model(image_tensor, mode='screen')
                logits_list.append(F.softmax(logits, dim=-1))

            probs = torch.stack(logits_list)  # [10, B, 3]
            mean_prob = probs.mean(dim=0)     # [B, 3]
            std_prob = probs.std(dim=0)        # [B, 3]

            self.model.eval()

        # 恶性风险 = P(suspicious) + P(urgent)
        malignancy_risk = mean_prob[:, 1:].sum(dim=1)  # [B]
        uncertainty = std_prob[:, 1:].sum(dim=1)        # [B]

        results = []
        for i in range(len(malignancy_risk)):
            risk = malignancy_risk[i].item()
            unc = uncertainty[i].item()

            if risk < self.ESCALATION_THRESHOLDS['suspicious_min'] and \
               unc < self.ESCALATION_THRESHOLDS['uncertainty_min']:
                level = 'normal'
                escalated = False
            elif risk >= self.ESCALATION_THRESHOLDS['urgent_min']:
                level = 'urgent'
                escalated = True
            else:
                level = 'suspicious'
                escalated = True

            results.append({
                'risk': level,
                'confidence': float(mean_prob[i].max()),
                'uncertainty': float(unc),
                'escalated': escalated
            })

        return results

    def stage2_diagnose(self, image_tensor):
        """
        二级诊断
        返回: LAS-GAM 完整输出
        """
        self.model.eval()
        with torch.no_grad():
            output_fusion, output_local, output_global, cam_final, concat_fusion = \
                self.model(image_tensor, mode='full')
        return {
            'output_fusion': output_fusion,
            'output_local': output_local,
            'output_global': output_global,
            'cam_final': cam_final,
            'concat_fusion': concat_fusion
        }
```

---

## 4. 模型权重管理

### 4.1 检查点结构

```
models/checkpoints/
├── dffdg/
│   └── dffdg_v1_20260101.pth       # DFFDG 预训练权重
├── lasgam/
│   └── fold_1_epoch_40.pth         # LAS-GAM 训练权重 (从 lasgam-128-6.py 产出)
├── screen/
│   └── screen_head_v1.pth          # 筛查头权重 (单独训练)
└── combined/
    └── mammocopilot_v1.pth          # 完整模型组合权重
```

### 4.2 加载与推理

```python
def load_model(dffdg_ckpt=None, lasgam_ckpt=None, screen_ckpt=None, device='cuda'):
    model = MammoCoPilotModel(use_dffdg=(dffdg_ckpt is not None))

    if dffdg_ckpt:
        model.dffdg.load_state_dict(torch.load(dffdg_ckpt, map_location=device))

    if lasgam_ckpt:
        # LAS-GAM 训练时保存的是完整 GMIC 的 state_dict
        # 我们只加载 lasgam 子模块
        full_state = torch.load(lasgam_ckpt, map_location=device)
        lasgam_state = {k: v for k, v in full_state.items() if not k.startswith('dffdg')}
        model.lasgam.load_state_dict(lasgam_state, strict=False)

    if screen_ckpt:
        model.screen_head.load_state_dict(torch.load(screen_ckpt, map_location=device))

    return model.to(device)
```

---

## 5. 训练策略

### 5.1 DFFDG 训练 (独立)
- 数据集: 多源乳腺摄影 (DDSM + in-house + ...)
- 目标: 域分类对抗 + 频带重建损失
- 输出: `dffdg_v1.pth`

### 5.2 筛查头训练 (依赖 DFFDG)
- 冻结 DFFDG + LAS-GAM backbone
- 只训练 screen_head
- 目标: 3分类交叉熵 + 不确定性校准

### 5.3 联合微调 (可选)
- 全部解冻, 小学习率
- 目标: 筛查头损失 + LAS-GAM 诊断损失 (来自原论文的多任务 loss)
