# Dynamic Frequency-Band Filtering Domain Generalization for Mammogram Classification

**论文信息：**
- 期刊：Multimedia Systems (2026) 32:224
- DOI: 10.1007/s00530-026-02286-x
- 作者：Shenxiao Li, Yunqi Huang, Wenzong Jiang, Chao Li, Zhiyong Yu, Weifeng Liu, Xiongbin Wang, Baodi Liu

---

## Abstract

Breast cancer remains the leading malignancy affecting women globally, rendering early and reliable screening essential for improving prognosis. While deep learning-based Computer-Aided Diagnosis (CAD) has shown potential in mammographic analysis, its clinical deployment is severely hampered by data distribution shifts arising from varying imaging protocols and equipment vendors. Furthermore, the privacy-sensitive nature of medical data restricts the feasibility of large-scale centralized multi-source training. Existing methods often struggle to distinguish between domain-invariant structural cues and domain-specific noise, such as scanner artifacts, which significantly degrades model generalizability on unseen data domains.

To address these challenges, this paper proposes a **Dynamic Frequency-Band Filtering Domain Generalization (DFFDG)** framework. The architecture is founded on the insight that mid-frequency components encode robust structural commonalities, while high and low frequencies often contain domain-specific noise. It comprises:
1. **Dynamic Frequency-Band Filtering Module (DFFM)**: performs spectral decoupling to adaptively suppress equipment-related artifacts in high and low bands while retaining semantic mid-frequency features
2. **Frequency-Band Fusion Module (FFM)**: utilizes a cross-attention mechanism to selectively integrate residual invariant cues, ensuring comprehensive and robust feature representation

Rigorous leave-one-domain-out experiments on the public INbreast dataset and two internal multi-center datasets (InH1 and InH2) consistently demonstrate that DFFDG outperforms state-of-the-art domain generalization methods in cross-domain classification tasks.

**Keywords:** Mammography · Computer-aided diagnosis · Classification · Multi-source domain generalization

---

## 1 Introduction

Breast cancer has surpassed lung cancer to become the most incident malignant tumor among women worldwide. According to 2022 global cancer statistics, breast cancer accounts for approximately 25.0% of new malignant tumor cases and 15.5% of cancer-related deaths.

Mammography has become the core method for early breast cancer screening. However, constrained by subjective factors such as differences in the experience of radiologists and work fatigue, mammographic diagnosis has problems including a high false positive rate and poor diagnostic consistency.

### Domain Generalization Problem

Although deep learning-based CAD systems have brought technological innovations, the generalization ability is severely restricted due to data distribution shift:
- Differences in imaging equipment parameters and acquisition protocols
- Variations in imaging resolution and radiation dose settings among devices from different manufacturers
- Strong privacy attributes and ethical norms of medical imaging data make large-scale multi-source data collection difficult

### Frequency Domain Insight

Different frequency bands in an image carry distinct types of information:
- **High-frequency components**: emphasize edges and fine details, prone to equipment noise
- **Low-frequency components**: capture smooth energy distributions, sensitive to domain-specific variations
- **Mid-frequency components**: capture structural and morphological commonalities (glandular patterns, lesion contours, diagnostic structures) — stable domain-invariant representation

### Figure 1: Frequency Filtering Comparison (Text Representation)

```
                    Original          Low-pass         Medium-pass        High-pass
                 +-------------+  +-------------+  +-------------+  +-------------+
INbreast         |  完整乳腺   |  |  模糊整体   |  |  纹理轮廓   |  |  边缘细节   |
(Top row)        |  X线图像    |  |  低频信息   |  |  中频结构   |  |  高频噪声   |
                 +-------------+  +-------------+  +-------------+  +-------------+

                 +-------------+  +-------------+  +-------------+  +-------------+
InH1             |  不同设备   |  |  整体亮度   |  |  腺体纹理   |  |  边缘+噪声  |
(Middle row)     |  乳腺图像   |  |  差异明显   |  |  相对稳定   |  |  设备伪影   |
                 +-------------+  +-------------+  +-------------+  +-------------+

                 +-------------+  +-------------+  +-------------+  +-------------+
InH2             |  第三设备   |  |  灰度偏移   |  |  病变形态   |  |  量子噪声   |
(Bottom row)     |  乳腺图像   |  |  域相关特征  |  |  跨域一致   |  |  设备特异   |
                 +-------------+  +-------------+  +-------------+  +-------------+
```

**说明：** 中频成分包含最稳定的跨域诊断特征，高频和低频包含更多设备相关的域特异噪声。

### Main Contributions

1. Proposes DFFDG method for multi-source distribution differences in mammographic images
2. Designs DFFM (Dynamic Frequency-Band Filtering Module) with spectral division and channel weighting
3. Develops FFM (Frequency-Band Fusion Module) with cross-attention mechanism
4. Validates on INbreast + two internal datasets, outperforms SOTA methods

---

## 2 Related Work

### 2.1 Mammogram Classification

- **Manigrasso et al.**: Multi-view deep learning architecture, fuses four-view image information
- **Sun et al.**: Multi-scale Region Selection Network (MRSN), screens tumor features through background cropping
- **Wang et al.**: InterNRL framework, interpretable prototype network + global classifier with bidirectional reciprocal learning
- **Han et al.**: Deep Location Soft-Embedding Network (DLSEN-RS), position embedding + aggregation pooling
- **Wimmer et al.**: Multi-task fusion pipeline, patient-level classification

**Limitation:** Most focus on improving classification on known datasets, prone to overfitting on specific data distributions.

### 2.2 Domain Generalization in Medical Imaging

Three main categories:

#### Data Augmentation Methods
- **Xu et al. (AmpMix)**: Fourier transform-based augmentation, linear interpolation of amplitude spectra
- **Lyu et al. (AADG)**: Deep reinforcement learning for optimal augmentation strategies, Sinkhorn distance

#### Learning Strategy Optimization
- **Su et al. (M²DC)**: Meta-learning initialization + meta batch normalization + distance constraints
- **Fan et al.**: Meta-learning + adaptive channel grouping attention + random masking + domain adversarial training

#### Domain-Invariant Feature Learning
- **Li et al. (MSVCL+)**: Multi-style multi-view contrastive learning, GAN for style diversification
- **Wang et al. (DarMo)**: VAE-based, domain-agnostic encoder + GCN for clinical attributes
- **Nam et al. (MADGNet)**: Multi-frequency multi-scale attention (MFMSA) module

**Research Gap:** Most frequency-domain methods only do simple high/low frequency division. This paper proposes DFFDG with three-band (high/mid/low) decoupling + learnable filtering mechanism.

---

## 3 Methodology

### 3.1 Problem Formulation

Let the feature space of mammographic X-ray images be input space $\mathcal{X}$, and diagnostic labels be output space $\mathcal{Y}$.

Define:
- Source domain dataset: $D_{tr}^i = \{(x_j^i, y_j^i)\}_{j=1}^{n_i}$ where $x_j^i \in \mathcal{X}$, $y_j^i \in \mathcal{Y}$
- All source domains: $D_{tr} = \{D_{tr}^1, D_{tr}^2, ..., D_{tr}^N\}$
- Domain shift: $P_{XY}^i \neq P_{XY}^j \quad (1 \leq i \neq j \leq N)$

**Goal:** Learn prediction function $F: \mathcal{X} \to \mathcal{Y}$ using $N$ source domains, achieving robust generalization on unseen target domain $D_{te}$ (with $P_{XY}^{te} \neq P_{XY}^i, \forall i$).

Minimize generalization error on target domain:

$$
\mathbb{E}_{(x,y) \in \mathcal{D}_{te}}[\mathcal{L}(F(x), y)] \tag{1}
$$

where $\mathcal{L}(\cdot, \cdot)$ is the classification loss function.

### 3.2 Overall Architecture

### Figure 2: DFFDG Overall Framework (ASCII Architecture Diagram)

```
输入图像 X
    |
    v
+-----------+
|  Otsu预处理 |  → 去除黑色背景，裁剪ROI
+-----------+
    |
    v
+-----------+
| ResNet-50 |  → 特征提取骨干网络
+-----------+
    |
    v  特征图 F_c (C×H×W)
    |
+---------------------------------------+
|  Dynamic Frequency-Band Filtering     |
|          Module (DFFM)                |
|                                       |
|  +----FFT----+                        |
|  | 频域分解  |                        |
|  +-----+-----+                        |
|        |                              |
|  +-----+-----+-----+                  |
|  |           |           |            |
|  v           v           v            |
| 低频        中频        高频           |
| 掩膜        掩膜        掩膜           |
| M_low      M_mid      M_high          |
|  |           |           |            |
|  v           v           v            |
| 动态滤波    直接通过    动态滤波        |
| (通道注意力)  IFFT     (通道注意力)     |
|  |           |           |            |
|  v           v           v            |
| IFFT        f_mid      IFFT           |
|  |                       |            |
|  v                       v            |
| f_low_tilde           f_high_tilde    |
+---------------------------------------+
    |           |           |
    v           v           v
+---------------------------------------+
|  Frequency-Band Fusion Module (FFM)   |
|                                       |
|  f_mid → Q (Query)                    |
|  f_low_tilde → K, V (Key, Value)      |
|  f_high_tilde → K, V (Key, Value)     |
|                                       |
|  Cross-Attention (低频) + Cross-Attention (高频) |
|                                       |
|  f_low' + f_mid + f_high' → 逐元素相加 |
|            |                          |
|            v ReLU                     |
|         z_f (融合特征)                 |
+---------------------------------------+
    |
    v
+-----------+
|  AvgPool  |  → 全局平均池化
+-----------+
    |
    v
+-----------+
|    FC     |  → 全连接层分类
+-----------+
    |
    v
  输出 y (良恶性分类)
```

**Key Steps:**
1. Otsu image segmentation → remove black background, crop ROI
2. ResNet-50 (ImageNet pretrained) → feature extraction
3. DFFM → high/mid/low frequency decoupling + dynamic filtering
4. FFM → cross-attention fusion guided by mid-frequency
5. Fully connected layer → benign/malignant classification

### 3.3 Dynamic Frequency-Band Filtering Module (DFFM)

#### 3.3.1 Frequency Disentanglement

Input feature map: $G(z_c) \in \mathbb{R}^{C \times H \times W}$

**2D-FFT mapping to frequency domain:**

$$
F(z_c)(u, v) = \sum_{h=0}^{H-1} \sum_{w=0}^{W-1} z_c(h, w) e^{-j2\pi\left(\frac{h}{H}u + \frac{w}{W}v\right)} \tag{2}
$$

where:
- $z_c$ = c-th channel feature map
- $(u, v)$ = frequency-domain coordinates
- $(h, w)$ = spatial-domain coordinates
- $j$ = imaginary unit

**Spectrum center shift:** Move zero-frequency to center, so low frequency is concentrated at center, high frequency at periphery, mid frequency forms an annular band.

**Normalized distance ratio from center:**

Spectrum center: $(u_0, v_0) = (H/2, W/2)$

$$
r(u, v) = \frac{\sqrt{(u-u_0)^2 + (v-v_0)^2}}{\sqrt{(u_0)^2 + (v_0)^2}} \tag{3}
$$

**Three frequency band masks** (with cutoff thresholds $r_1, r_2$, $0 < r_1 < r_2 < 1$):

$$
M_{low}(u, v) = 
\begin{cases} 
1, & r(u, v) \leq r_1 \\
0, & \text{otherwise}
\end{cases} \tag{4}
$$

$$
M_{mid}(u, v) = 
\begin{cases} 
1, & r_1 < r(u, v) \leq r_2 \\
0, & \text{otherwise}
\end{cases} \tag{5}
$$

$$
M_{high}(u, v) = 
\begin{cases} 
1, & r(u, v) > r_2 \\
0, & \text{otherwise}
\end{cases} \tag{6}
$$

**Point-wise multiplication to get three bands:**

$$
F_{low} = F \cdot M_{low} \tag{7}
$$

$$
F_{mid} = F \cdot M_{mid} \tag{8}
$$

$$
F_{high} = F \cdot M_{high} \tag{9}
$$

### Figure 3a: Frequency Disentanglement Process

```
频域特征 F         掩膜 M             结果 F_band
+--------+      +--------+        +--------+
|        |  ⊗   |  中心  |   →    |  低频  |
|  频谱  |      |  圆形  |        |  成分  |
|        |      |  (粉色)|        |        |
+--------+      +--------+        +--------+
  F             M_low             F_low

+--------+      +--------+        +--------+
|        |  ⊗   |  环形  |   →    |  中频  |
|  频谱  |      |  (粉色)|        |  成分  |
|        |      |        |        |        |
+--------+      +--------+        +--------+
  F             M_mid             F_mid

+--------+      +--------+        +--------+
|        |  ⊗   | 外围圆 |   →    |  高频  |
|  频谱  |      |  (粉色)|        |  成分  |
|        |      |        |        |        |
+--------+      +--------+        +--------+
  F             M_high            F_high

⊗ = Element-Wise Product (逐元素相乘)
```

#### 3.3.2 Dynamic Filtering

**Mid frequency:** Directly mapped back to spatial domain via IFFT as main features.

$$
\begin{aligned}
f_{mid}(h, w) & = \mathcal{F}^{-1}(F_{mid}) \\
& = \frac{1}{HW} \sum_{u=0}^{H-1} \sum_{v=0}^{W-1} F_{mid}(u, v) e^{j2\pi\left(\frac{u}{H}h + \frac{v}{W}w\right)}
\end{aligned} \tag{10}
$$

**Low and High frequency:** Input to dynamic filtering sub-module.

**Decompose complex features into amplitude and phase spectra:**

$$
\mathcal{A}(z) = \sqrt{\mathcal{R}^2(z) + \mathcal{I}^2(z)} \tag{11}
$$

$$
\mathcal{P}(z) = \arctan\left(\frac{\mathcal{I}(z)}{\mathcal{R}(z)}\right) \tag{12}
$$

where $\mathcal{R}$ = real part, $\mathcal{I}$ = imaginary part.

**Channel modulation (1×1 Conv + LeakyReLU):**

$$
\mathcal{S}^*(z) = \sigma\left(C_{1}^{1}(\mathcal{S}(z))\right) \tag{13}
$$

where:
- $\mathcal{S}(z) \in \{\mathcal{A}(z), \mathcal{P}(z)\}$ (amplitude or phase spectrum)
- $C_{1}^{1}$ = 1×1 convolution
- $\sigma$ = LeakyReLU activation

### Figure 3b: Dynamic Filtering Mechanism (Channel Attention)

```
输入 S(z) ∈ R^(C×H×W)
    (振幅谱A 或 相位谱P)
        |
        v
    +-------+
    | 1×1 Conv |
    +-------+
        |
        v LeakyReLU
    S*(z)
        |
        +----+----+
        |         |
        v         |
    +-------+     |
    | Pooling|    |  (全局平均池化)
    +-------+     |
        |         |
        v         |
    +-------+     |
    | Linear |    |
    +-------+     |
        |         |
        v ReLU    |
    +-------+     |
    | Linear |    |
    +-------+     |
        |         |
        v Sigmoid |
    W(z) ∈ R^(1×1×C)  (通道注意力权重)
        |         |
        v         |
        ⊗---------+  (逐元素相乘)
        |
        v
    +-------+
    | 1×1 Conv |
    +-------+
        |
        v  S_dot(z)
        |
        ⊕---------+  (残差连接: 逐元素相加)
        |         |
        v         S(z) (原始输入)
    S_tilde(z) ∈ R^(C×H×W)
        |
        v
    输出 (处理后的振幅/相位谱)

⊗ = Element-Wise Product
⊕ = Element-Wise Summation (残差连接)
```

**Channel attention weight generation:**

$$
\mathcal{W}(z) = \delta\left(C_{1}^{1}\left(\sigma\left(C_{1}^{1}\left(\varpi(\mathcal{S}^*(z))\right)\right)\right)\right) \tag{14}
$$

where:
- $\delta$ = Sigmoid function
- $\sigma$ = ReLU function
- $\varpi(\cdot)$ = global average pooling
- $\mathcal{W}(z) \in \mathbb{R}^{1 \times 1 \times C}$

**Weighted aggregation + residual connection:**

$$
\dot{\mathcal{S}}(z) = C_{1}^{1}\left(\mathcal{W}(z) \cdot \mathcal{S}^*(z)\right) \tag{15}
$$

$$
\tilde{\mathcal{S}}(z) = \dot{\mathcal{S}}(z) + \mathcal{S}(z) \tag{16}
$$

**Reconstruct complex features and IFFT back to spatial domain:**

$$
\tilde{\mathcal{R}}(z) = \tilde{\mathcal{A}}(z) \cdot \cos\tilde{\mathcal{P}}(z) \tag{17}
$$

$$
\tilde{\mathcal{I}}(z) = \tilde{\mathcal{A}}(z) \cdot \sin\tilde{\mathcal{P}}(z) \tag{18}
$$

$$
\tilde{f} = \mathcal{F}^{-1}(\tilde{\mathcal{R}}(z), \tilde{\mathcal{I}}(z)) \tag{19}
$$

where $\tilde{f}$ = processed spatial domain feature maps for high/low frequency components.

### 3.4 Frequency-Band Fusion Module (FFM)

**Core idea:** Use mid-frequency features as Query (Q), perform cross-attention with high/low frequency features (as Key K and Value V) to selectively extract domain-invariant information.

### Figure 4: Cross-Attention Mechanism in FFM

```
中频特征 f_mid_tilde
  (C×H×W)
      |
      v
   +--------+
   | Linear | → Q (Query)
   +--------+
      |
      |-------------------+
      |                   |
低频/高频特征               |  Affinity
f_low_tilde / f_high_tilde  |  计算
  (C×H×W)                  |
      |                   |
      +----+----+         |
      |         |         |
      v         v         |
   +--------+ +--------+  |
   | Linear | | Linear |  |
   +--------+ +--------+  |
      |         |         |
      K         V         |
      |         |         |
      +----+----+         |
           |              |
           v              |
        Softmax ←----------+
           |
           v  注意力权重 Weights
           |
           v
       Aggregation (聚合)
           |
           v
    f_low' / f_high'
     (C×H×W)
  精炼后的融合特征
```

**Cross-attention formula:**

$$
f_{CA}(Q, K, V) = \text{softmax}\left(\frac{QK^T}{\sqrt{d}}\right)V \tag{20}
$$

where $d$ = scaling factor of channel dimension.

**Refined low and high frequency features:**

$$
\tilde{f}_{low}' = f_{CA}(\tilde{f}_{mid}, \tilde{f}_{low}, \tilde{f}_{low}) \tag{21}
$$

$$
\tilde{f}_{high}' = f_{CA}(\tilde{f}_{mid}, \tilde{f}_{high}, \tilde{f}_{high}) \tag{22}
$$

**Final fusion (element-wise addition + ReLU):**

$$
z_f = \sigma\left(\tilde{f}_{low}' + \tilde{f}_{mid} + \tilde{f}_{high}'\right) \in \mathbb{R}^{C \times N} \tag{23}
$$

where:
- $z_f$ = fused feature map output of FFM
- $\sigma$ = ReLU activation function

---

## 4 Experiments

### 4.1 Datasets

Three datasets from different mammographic imaging devices:

| Dataset | Device | Images | Source |
|---------|--------|--------|--------|
| **INbreast** | Siemens MammoNovation full-field digital mammography | 410 | Hospital de S. João, Porto, Portugal (public) |
| **InH1** | Siemens MAMMOMAT Inspiration / GE Senographe Essential | 513 | Shandong First Medical University Affiliated Tumor Hospital (internal) |
| **InH2** | HOLOGIC Selenia Dimensions | 956 | Shandong First Medical University Affiliated Tumor Hospital (internal) |

**Common characteristics:**
- All samples: bilateral dual-view mammograms (CC and MLO views)
- Benign:Malignant ratio ≈ 3:1
- Split: 90% training / 10% validation per source domain; entire target domain as test set
- Pathologies: invasive ductal carcinoma, ductal carcinoma in situ, etc.

### 4.2 Training Details

**Preprocessing:**
- Otsu segmentation → locate breast region, crop background
- Resize to 224×224
- Global min-max normalization to [0, 1]

**Data Augmentation (training only):**
- Random cropping
- Horizontal flipping
- Random brightness/contrast/saturation/hue adjustments
- Grayscale transformations

**Training Configuration:**
| Parameter | Value |
|-----------|-------|
| Framework | PyTorch |
| Backbone | ResNet-50 (ImageNet pretrained, torchvision) |
| Optimizer | SGD |
| Momentum | 0.9 |
| Weight decay | 0.0005 |
| Batch size | 64 |
| Initial learning rate | 0.002 |
| Total epochs | 100 |
| LR decay | Step decay: ×0.1 at 80% epochs |
| GPU | Tesla V100 |

### 4.3 Evaluation Metrics

- **Primary metric: Accuracy (ACC)** — proportion of correctly classified mammograms on unseen target domains
- **Evaluation strategy: Leave-one-domain-out** — train on 2 domains, test on the 3rd; 3 groups cyclically
- **Reporting:** Best model on source domain validation sets; average of 5 independent runs

### 4.4 Results and Analysis

#### 4.4.1 Hyperparameters

Two key hyperparameters: $r_1$ (low-frequency cutoff) and $r_2$ (high-frequency cutoff).

**Table 1: Average Accuracy (%) under different r1, r2 values**

```
r1\r2 |  0.1   0.2   0.3   0.4   0.5   0.6   0.7   0.8   0.9   1.0
------+-------------------------------------------------------------
0     | 74.30 74.30 75.22 73.39 76.29 75.99 75.65 72.80 75.04 75.04
0.1   |  --   74.30 75.22 73.39 76.29 75.99 75.65 72.80 75.04 75.04
0.2   |  --    --   75.22 73.39 76.29 75.99 75.65 72.80 75.04 75.04
0.3   |  --    --    --   75.88 77.02 74.05 77.69 75.54 75.85 75.85
0.4   |  --    --    --    --   76.19 76.05 76.02 72.82 75.10 75.10
0.5   |  --    --    --    --    --   75.55 75.61 73.58 76.47 76.47
0.6   |  --    --    --    --    --    --   75.05 75.68 75.01 75.01
0.7   |  --    --    --    --    --    --    --   73.73 74.90 74.90
0.8   |  --    --    --    --    --    --    --    --   74.71 74.71
0.9   |  --    --    --    --    --    --    --    --    --   74.77
```

**Optimal: r₁ = 0.3, r₂ = 0.7 → Avg ACC = 77.69%**

**Interpretation:**
- Low frequency (r ≤ 0.3): coarse-grained variations (global tissue density, illumination biases) → domain-dependent "style" information
- Mid frequency (0.3 < r ≤ 0.7): anatomical characterization frequencies (lesion morphology, spiculated margins, glandular textures) → biologically intrinsic, domain-robust
- High frequency (r > 0.7): fine-grained details but corrupted by quantum noise and detector artifacts

#### 4.4.2 Comparative Experiments

**Table 2: Comparison with SOTA Domain Generalization Methods**

```
Method        Backbone   | InH1(○) | InH2(○) | INbreast(○) |  Avg
                          InH2(●)  INbreast(●)  InH1(●)
-----------------------------------------------------------------------
MixStyle      ResNet-50  |  73.34  |  76.80  |    71.14    | 73.76
FACT          ResNet-50  |  73.65  |  75.27  |    77.07    | 75.33
I2-ADR        ResNet-50  |  74.02  |  74.98  |    68.02    | 72.34
EFDMix        ResNet-50  |  71.82  |  76.46  |    70.06    | 72.78
MODE          ResNet-50  |  73.80  |  75.39  |    76.97    | 75.39
CSU           ResNet-50  |  71.73  |  73.74  |    75.61    | 73.69
XdomainMix    ResNet-50  |  74.00  |  76.40  |    76.40    | 75.60
CausEB        ResNet-50  |  75.30  |  76.40  |    75.20    | 75.63
GGA           ResNet-50  |  69.04  |  71.90  |    78.04    | 72.99
DCCL          ResNet-50  |  74.69  |  72.42  |    76.52    | 74.54
-----------------------------------------------------------------------
DFFDG         ResNet-50  |  75.39  |  77.20  |    80.49    | 77.69
```

○ = target domain; ● = source domain; **Bold = best performance**

**Key Results:**
- DFFDG achieves best performance under all target domain settings
- INbreast: +2.45% over second-best (DCCL)
- InH1: +0.09% over second-best (CausEB)
- InH2: +0.4% over second-best (MixStyle)
- Average: +2.06% over second-best (CausEB)

#### 4.4.3 Learning with Limited Source Data

**Setup:** INbreast + InH1 as source domains, InH2 as target domain. Sample source data at 20%/40%/60%/80%/100%.

**Table 3: Classification Accuracy under Different Training Data Ratios**

```
Training Data Ratio |  20%   |  40%   |  60%   |  80%   |  100%
--------------------+--------+--------+--------+--------+-------
EFDMix              | 49.10  | 71.50  | 74.50  | 75.20  | 76.46
MODE                | 67.15  | 72.38  | 74.16  | 74.90  | 75.39
DFFDG               | 71.65  | 74.69  | 75.63  | 76.31  | 77.20
```

**Finding:** DFFDG outperforms baselines at all data ratios, even with only 20% training data. The frequency-domain filtering mechanism forces the model to focus on domain-invariant morphological features rather than domain-specific background noise.

#### 4.4.4 Visual Explanation (Grad-CAM)

### Figure 5: Grad-CAM Visualization Comparison

```
          Cropped Image      ResNet-50         DFFDG          Ground Truth
         +-------------+  +-------------+  +-------------+  +-------------+
INbreast |             |  |  热图分散   |  |  聚焦病变   |  |             |
(Top)    |  乳腺X线    |  |  定位偏移   |  |  精准匹配   |  |  病变区域   |
         |             |  |  误判正常区 |  |  边界清晰   |  |  (白色标注) |
         +-------------+  +-------------+  +-------------+  +-------------+

         +-------------+  +-------------+  +-------------+  +-------------+
InH1     |             |  |  边缘模糊   |  |  范围扩大   |  |             |
(Middle) |  钙化病变   |  |  分布散乱   |  |  集中钙化点 |  |  钙化区域   |
         |             |  |  难以锁定   |  |  高度集中   |  |  (白色标注) |
         +-------------+  +-------------+  +-------------+  +-------------+

         +-------------+  +-------------+  +-------------+  +-------------+
InH2     |             |  |  背景误判   |  |  信号减弱   |  |             |
(Bottom) |  肿块病变   |  |  部分覆盖   |  |  准确拟合   |  |  肿块区域   |
         |             |  |  真实病变   |  |  病变全貌   |  |  (白色标注) |
         +-------------+  +-------------+  +-------------+  +-------------+
```

**Observations:**
- ResNet-50: localization shifts, focuses on normal tissue, partial coverage, scattered heat for calcifications
- DFFDG: corrects misjudgments, expands heat range to fit real lesions, highly concentrated at calcification positions

#### 4.4.5 Robustness Analysis

### Figure 6: Noise Robustness Analysis

```
Gaussian Noise Robustness              Salt-and-Pepper Noise Robustness

0.78 +-------+                    0.780 +-------+
     |  ●    |                          |  ●    |
0.77 +  ●    |                    0.775 +       |
     |   ●   |                          |       |
0.76 +    ●  |                    0.770 +       |
     |     ● |                    0.765 +       |
0.75 +      ●|                    0.760 +   ■---■---■
     |■■     |                          |   |       |
0.74 + ■ ■   |                    0.755 +   |       |
     |  ■  ■ |                    0.750 +   ■       |
0.73 +    ■ ■|                    0.745 +           |
     |     ■ |                    0.740 + ■         |
0.72 +      ■|                    0.735 +           |
     +-------+                          +-------+
     0  .05 σ                           0  .05 σ

● DFFDG (Ours) — 性能下降更平缓          ● DFFDG (Ours)
■ ResNet     — 性能下降更快              ■ ResNet
```

**Quantitative Results:**
- Gaussian noise (σ=0.05): DFFDG = 74.57%, ResNet = 71.33%
- Salt-and-pepper noise (σ=0.05): DFFDG = 75.12%
- DFFDG maintains more stable degradation curve under pixel-level interference

#### 4.4.6 Ablation Experiments

**Configurations:**
- **Default**: Remove both DFFM and FFM (baseline ResNet-50)
- **DFFM only**: Keep DFFM, remove FFM
- **FFM only**: Keep FFM, remove filtering function in DFFM
- **DFFDG (Full)**: Both modules

**Table 4: Ablation Experiment Results**

```
          | InH1(○) | InH2(○) | INbreast(○) |  Avg
          | InH2(●) |INbreast(●)| InH1(●)  |
----------+---------+---------+-------------+-------
Default   |  73.23  |  73.43  |    76.10    | 74.25
DFFM      |  74.41  |  77.09  |    76.83    | 76.11
FFM       |  74.61  |  75.73  |    77.56    | 75.97
DFFDG     |  75.39  |  77.20  |    80.49    | 77.69
```

**Findings:**
- DFFM alone: +1.86% over baseline → frequency disentanglement + dynamic filtering effectively enhances mid-frequency invariant features
- FFM alone: +1.72% over baseline → cross-attention extracts residual domain-invariant info from high/low frequencies
- Combined (DFFDG): +3.44% over baseline → synergistic gain effect between DFFM and FFM

**Table 5: Efficiency Metrics Comparison**

```
Metrics                    | Default |  DFFM  |  FFM   |  DFFDG
---------------------------+---------+--------+--------+--------
Total parameters           | 23.520M | 41.354M| 48.698M| 66.532M
Total FLOPs                | 4.087G  | 5.733G | 4.112G | 5.759G
Inference time per image   | 16.327ms| 20.657ms|18.494ms|21.733ms
  (GPU)                    |         |        |        |
```

**Efficiency conclusion:** Despite parameter increase, frequency-domain operations are parallelizable. Inference time only increases from 16.3ms to 21.7ms per image — satisfies real-time CAD requirements.

---

## 5 Discussion

### Theoretical Foundation

The robust performance stems from disentanglement of frequency components with varying degrees of domain invariance:
- Low-frequency: scanner-specific attributes (illumination, contrast distributions)
- High-frequency: non-robust fine details and noise
- Mid-frequency: reliable carrier of structural and morphological lesion patterns

**MMD (Maximum Mean Discrepancy) Analysis:**

### Figure 7: MMD Domain Shift Analysis

```
Maximum Mean Discrepancy (MMD)

0.35 +-----------------------------------+
     |                                   |
0.30 +      0.3018                       |
     |     ███████                       |
0.25 +     ███████        0.2506         |
     |     ███████       ███████         |
0.20 + 0.1978███████    ███████          |
     | ███████████████  ███████          |
0.15 + ███████████████0.1717█████        |
     | █████████████████████████         |
0.10 + █████████████████████████         |
     | █████████████████████████         |
0.05 + █████████████████████████  0.0883 |
     | █████████████████████████  ███████|
0.00 + █████████████████████████0.0305███|
     +-----------------------------------+
       Inbreast      Inbreast      INH1
       vs INH1      vs INH2       vs INH2

       ■ DFFDF (处理后)    ■ Original (原始图像)
```

**MMD Results:**
- Inbreast vs INH1: Original=0.3018 → DFFDF=0.1978 (34.5% reduction)
- Inbreast vs INH2: Original=0.2506 → DFFDF=0.1717 (31.5% reduction)
- INH1 vs INH2: Original=0.0883 → DFFDF=0.0305 (65.4% reduction)

DFFDG significantly reduces distribution divergence between source and target domains in latent feature space.

### Comparison with Prior Methods

- **Fourier-based augmentation / frequency normalization**: rely on fixed amplitude mixing or global statistical alignment → lack adaptability
- **DFFDG**: learnable dynamic filtering paradigm, adaptively reweights spectral components → granular preservation of diagnostic semantics

### Limitations and Future Work

**Limitations:**
1. Currently validated only on mammogram classification; extending to MRI/CT may require recalibration
2. Increased model capacity and computational overhead vs. lightweight baselines
3. Challenge for deployment on resource-constrained edge devices

**Future Directions:**
1. Lightweight model design (knowledge distillation, network pruning)
2. Adaptive mechanisms that automatically learn optimal frequency bands for diverse organ structures
3. Integration with meta-learning algorithms and advanced data augmentation techniques

---

## 6 Conclusions

This paper proposes **DFFDG (Dynamic Frequency-Band Filtering Domain Generalization)** for mammogram classification across multi-source domains:

1. **DFFM (Dynamic Frequency-Band Filtering Module)**: Decouples high/mid/low frequencies, suppresses domain-specific information in high and low frequency bands
2. **FFM (Frequency-Band Fusion Module)**: Guided by mid-frequency features, extracts domain-invariant parts from high/low frequency residuals via cross-attention

Experiments on INbreast, InH1, and InH2 datasets demonstrate that DFFDG significantly outperforms mainstream domain generalization methods, verifying cross-domain robustness and generalization capability in real multi-source clinical scenarios.

---

## 关键代码复现要点总结

### 核心模块清单

#### 1. DFFM (Dynamic Frequency-Band Filtering Module)
```
输入: feature_map (B, C, H, W)
步骤:
  a. FFT → 频域复数特征
  b. fftshift → 中心对齐
  c. 计算径向距离 r(u,v)
  d. 生成三个掩膜 M_low, M_mid, M_high (r1=0.3, r2=0.7)
  e. 逐元素相乘得到 F_low, F_mid, F_high
  f. F_mid → IFFT → f_mid (直接通过)
  g. F_low, F_high → 分解为振幅A和相位P
  h. 对A和P分别执行:
     - 1×1 Conv + LeakyReLU
     - Global Average Pooling
     - Linear + ReLU + Linear + Sigmoid → 通道权重W
     - W * 特征 → 1×1 Conv → 残差连接 (+原始输入)
  i. 重建复数特征 (A*cos(P), A*sin(P))
  j. IFFT → f_low_tilde, f_high_tilde
输出: f_low_tilde, f_mid, f_high_tilde
```

#### 2. FFM (Frequency-Band Fusion Module)
```
输入: f_mid, f_low_tilde, f_high_tilde (均为 B,C,H,W)
步骤:
  a. f_mid → Linear → Q (Query)
  b. f_low_tilde → Linear → K_low, V_low
  c. Cross-Attention(Q, K_low, V_low) → f_low'
  d. f_high_tilde → Linear → K_high, V_high
  e. Cross-Attention(Q, K_high, V_high) → f_high'
  f. f_low' + f_mid + f_high' → 逐元素相加
  g. ReLU → z_f
输出: z_f (B, C, H, W)
```

#### 3. 完整模型流程
```
图像 → Otsu预处理 → ResNet-50(stage3输出) → DFFM → FFM → AvgPool → FC → 分类
```

### 超参数
- r₁ = 0.3 (低频截止阈值)
- r₂ = 0.7 (高频起始阈值)
- 骨干网络: ResNet-50
- 输入尺寸: 224×224
- 优化器: SGD (lr=0.002, momentum=0.9, weight_decay=5e-4)
- Batch size: 64
- Epochs: 100 (80%处学习率衰减×0.1)

---

## References

1. Ginsburg et al.: Breast cancer early detection: a phased approach to implementation. Cancer 126, 2379–2393 (2020)
2. Bray et al.: Global Cancer Statistics 2022. CA Cancer J. Clin. 74(3), 229–263 (2024)
3. Kim et al.: Global patterns and trends in breast cancer incidence and mortality. Nat. Med. (2025)
4. Siegel et al.: Cancer Statistics, 2025. Ca 75(1), 10 (2025)
5. Bruno et al.: SIFT descriptors + deep learning for suspicious region detection. J. Med. Signals Sens. 10(3), 158–173 (2020)
6. Debelee et al.: Survey of deep learning in breast cancer image analysis. Evol. Syst. 11(1), 143–163 (2020)
7. Bakkouri & Afdel: Multi-scale CNN based on region proposals. Multim. Tools Appl. 78(10), 12939–12960 (2019)
8. Hupse & Karssemeijer: Normal tissue context in CAD of masses. IEEE Trans. Med. Imaging 28(12), 2033–2041 (2009)
9. Kooi et al.: Large scale deep learning for CAD of mammographic lesions. Med. Image Anal. 35, 303–312 (2017)
10. Bai et al.: Deep learning in digital breast tomosynthesis: a review. Med. Image Anal. 71, 102049 (2021)
11. Bakkouri & Afdel: CAD system based on multi-layer feature fusion. Multim. Tools Appl. 79(29), 20483–20518 (2020)
12. Wang et al.: Inconsistent performance of deep learning on mammogram classification. J. Am. Coll. Radiol. 17(6), 796–803 (2020)
13. Sendra-Balcells et al.: Domain generalization in deep learning for contrast-enhanced imaging. Comput. Biol. Med. 149, 106052 (2022)
14. Bakkouri et al.: BG-3DM2F: Bidirectional gated 3D multi-scale feature fusion. Multimedia Tools Appl. 81(8), 10743–10776 (2022)
15. Garrucho et al.: Domain generalization in mass detection in mammography. Artif. Intell. Med. 132, 102386 (2022)
16. Monnin et al.: Comparison of digital mammography systems performance. Med. Phys. 34(3), 906–914 (2007)
17. Kaissis et al.: Secure, privacy-preserving and federated ML in medical imaging. Nat. Mach. Intell. 2(6), 305–311 (2020)
18. Bakkouri & Afdel: MLCA2F: multi-level context attentional feature fusion for COVID-19. SIViP 17(4), 1181–1188 (2023)
19. Zhou et al.: Domain generalization: a survey. IEEE TPAMI 45(4), 4396–4415 (2022)
20. He et al.: Latent representation generalizing network for domain generalization. IEEE TNNLS (2023)
21. Li et al.: Simple feature augmentation for domain generalization. ICCV, pp. 8886–8895 (2021)
22. Wang et al.: Domain generalization via frequency-domain feature disentanglement. ACM MM, pp. 4821–4829 (2022)
23. Guo et al.: Aloft: A lightweight MLP-like architecture with dynamic low-frequency transform. CVPR, pp. 24132–24141 (2023)
24. Huang et al.: FSDR: Frequency space domain randomization. CVPR, pp. 6891–6902 (2021)
25. Bo et al.: FamNet: frequency-aware matching network for cross-domain few-shot medical image segmentation. AAAI 39, 1889–1897 (2025)
26. Manigrasso et al.: Mammography classification with multi-view deep learning. Med. Image Anal. 99, 103320 (2025)
27. Sun et al.: Multi-scale region selection network for mammogram classification. Med. Image Anal. 100, 103399 (2025)
28. Wang et al.: Interpretable and accurate deep-learning diagnosis framework. IEEE TMI 43(1), 392–404 (2023)
29. Han et al.: Deep location soft-embedding-based network. IEEE TMI 43(9), 3137–3148 (2024)
30. Wimmer et al.: Multi-task fusion for mammography screening. IEEE TMI 41(4), 937–950 (2021)
31. Xu et al.: Fourier-based augmentation with applications to domain generalization. Pattern Recogn. 139, 109474 (2023)
32. Lyu et al.: AADG: Automatic augmentation for domain generalization on retinal image segmentation. IEEE TMI 41(12), 3699–3711 (2022)
33. Su et al.: M²DC: A meta-learning framework for generalizable diagnostic classification. IEEE TMI (2024)
34. Fan et al.: Multi-source domain generalization for CSI-based human activity recognition. IEEE TMC (2025)
35. Li et al.: Domain generalization for mammographic image analysis with contrastive learning. Comput. Biol. Med. 185, 109455 (2025)
36. Wang et al.: Learning domain-agnostic representation for disease diagnosis. ICLR (2022)
37. Nam et al.: Modality-agnostic domain generalizable medical image segmentation by MFMSA. CVPR, pp. 11480–11491 (2024)
38. Lee et al.: Decompose, adjust, compose: Effective normalization by playing with frequency. CVPR, pp. 11776–11785 (2023)
39. Lin et al.: Deep frequency filtering for domain generalization. CVPR, pp. 11797–11807 (2023)
40. Yoon et al.: Domain generalization for medical image analysis: a review. Proc. IEEE (2024)
41. Otsu: A threshold selection method from gray-level histograms. Automatica 11(285–296), 23–27 (1975)
42. Hu et al.: Squeeze-and-excitation networks. CVPR, pp. 7132–7141 (2018)
43. Cong et al.: Semi-supervised nighttime dehazing baseline with spatial-frequency aware. CVPR, pp. 2631–2640 (2024)
44. Vaswani et al.: Attention is all you need. NeurIPS 30 (2017)
45. Moreira et al.: INbreast: toward a full-field digital mammographic database. Acad. Radiol. 19(2), 236–248 (2012)
46. Castro et al.: Symmetry-based regularization in deep breast cancer screening. Med. Image Anal. 83, 102690 (2023)
47. Gulrajani & Lopez-Paz: In search of lost domain generalization. ICLR (2021)
48. Zhou et al.: Domain generalization with mixstyle. arXiv:2104.02008 (2021)
49. Xu et al.: A Fourier-based framework for domain generalization. CVPR, pp. 14383–14392 (2021)
50. Meng et al.: Attention diversification for domain generalization. ECCV, pp. 322–340 (2022)
51. Zhang et al.: Exact feature distribution matching for arbitrary style transfer and domain generalization. CVPR, pp. 8035–8045 (2022)
52. Dai et al.: Moderately distributional exploration for domain generalization. arXiv:2304.13976 (2023)
53. Zhang et al.: Domain generalization with correlated style uncertainty. WACV, pp. 2000–2009 (2024)
54. Liu et al.: Cross-domain feature augmentation for domain generalization. arXiv:2405.08586 (2024)
55. Chen et al.: A causal inspired early-branching structure for domain generalization. IJCV 132(9), 4052–4072 (2024)
56. Ballas & Diou: Gradient-guided annealing for domain generalization. CVPR, pp. 20558–20568 (2025)
57. Wei et al.: Connecting domains and contrasting samples: A ladder for domain generalization. KDD, pp. 1563–1574 (2025)
58. Selvaraju et al.: Grad-CAM: Visual explanations from deep networks via gradient-based localization. ICCV, pp. 618–626 (2017)
