# AutoDL 操作手册 — MammoCoPilot

> Token 已写入 `.env`
> **当前开发容器**: `mammo-new` — 从旧实例 `mammo-joint` 克隆的新副本
> SSH 脚本路径：`C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\`

## 实例 — 当前开发

| 项目 | 值 |
|------|-----|
| UUID | `pro-78351e099688` |
| SSH 别名 | `mammo-new` |
| GPU | vGPU-32GB (RTX 4080 SUPER) |
| 单价 | ¥1.68/小时 |
| 区域 | west-D |
| SSH | `connect.westd.seetacloud.com:51606` |
| 端口映射 | `127.0.0.1:6006` → `https://u528859-78351e099688.westd.seetacloud.com:8443` |
| Root 密码 | `oYT6W7xtNGAq` |
| 数据盘 | `/root/autodl-tmp/` (关机保留) |
| 镜像 | `base-image-l2t43iu6uk` (PyTorch 2.0, CUDA 11.8, Python 3.8) |

> ⚠️ 旧实例 `mammo-joint` (`pro-7835bd3832f7`, RTX 4090 48G) 因原区域 GPU 资源不足已无法开机。代码和权重已镜像到 `mammo-new`。不要尝试连接旧实例。

### 常用操作

#### 开机

```powershell
$token = (Get-Content .env | Select-String "AUTODL_TOKEN=(.*)").Matches.Groups[1].Value
$body = @{instance_uuid="pro-78351e099688"} | ConvertTo-Json
Invoke-RestMethod -Uri "https://api.autodl.com/api/v1/dev/instance/pro/power_on" -Method Post -Body $body -ContentType "application/json" -Headers @{Authorization=$token}
```

#### 关机

关机会自动保留数据盘，下次开机可直接继续。

```powershell
$token = (Get-Content .env | Select-String "AUTODL_TOKEN=(.*)").Matches.Groups[1].Value
$body = @{instance_uuid="pro-78351e099688"} | ConvertTo-Json
Invoke-RestMethod -Uri "https://api.autodl.com/api/v1/dev/instance/pro/power_off" -Method Post -Body $body -ContentType "application/json" -Headers @{Authorization=$token}
```

#### 查看实例状态

```powershell
$token = (Get-Content .env | Select-String "AUTODL_TOKEN=(.*)").Matches.Groups[1].Value
Invoke-RestMethod -Uri "https://api.autodl.com/api/v1/dev/instance/pro/snapshot?instance_uuid=pro-78351e099688" -Method Get -Headers @{Authorization=$token} | ConvertTo-Json -Depth 5
```

#### 查余额

```powershell
$token = (Get-Content .env | Select-String "AUTODL_TOKEN=(.*)").Matches.Groups[1].Value
$resp = Invoke-RestMethod -Uri "https://api.autodl.com/api/v1/dev/wallet/balance" -Method Post -Headers @{Authorization=$token}
"余额: ¥{0:N2}" -f ($resp.data.assets / 1000)
```

### SSH 远程操作

> 前缀：`python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_execute.py" mammo-new`
> ⚠️ PowerShell 会吃掉 `$`, `\`, 引号。避免内联复杂命令——优先上传 `.sh` 或 `.py` 脚本执行。
> `|`, `&&`, `>` 等 shell 操作符容易被 PowerShell 解析 — 用单引号或脚本文件规避。

#### 查看 GPU 使用

```powershell
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_execute.py" mammo-new "nvidia-smi"
```

#### 上传单个文件

```powershell
$env:MSYS_NO_PATHCONV = "1"
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_upload.py" mammo-new ".\local\file.py" "/root/autodl-tmp/work/"
```

#### 上传目录 (递归) — ⚠️ 可能扁平化结构，推荐用 zip 方法

```powershell
# 方法 A: zip 上传 (推荐，目录结构完整)
Compress-Archive -Path ".\backend\*" -DestinationPath "$env:TEMP\backend.zip" -Force
$env:MSYS_NO_PATHCONV = "1"
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_upload.py" mammo-new "$env:TEMP\backend.zip" "/root/autodl-tmp/work/backend.zip"
# 然后 SSH 解压: rm -rf /root/autodl-tmp/work/backend && unzip -q /root/autodl-tmp/work/backend.zip -d /root/autodl-tmp/work/backend

# 方法 B: 直接递归上传 (小目录可用，大目录可能扁平化)
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_upload.py" mammo-new ".\local\dir" "/root/autodl-tmp/work/" --recursive
```

#### 上传脚本并执行 (安全方式)

```powershell
$env:MSYS_NO_PATHCONV = "1"
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_upload.py" mammo-new ".\scripts\myscript.sh" "/root/autodl-tmp/work/myscript.sh"
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_execute.py" mammo-new "bash /root/autodl-tmp/work/myscript.sh"
```

#### 下载文件

```powershell
$env:MSYS_NO_PATHCONV = "1"
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_download.py" mammo-new "/root/autodl-tmp/work/output/" ".\output\" --recursive
```

### FastAPI 服务

#### 启动 / 重启

```powershell
# 上传启动脚本
$env:MSYS_NO_PATHCONV = "1"
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_upload.py" mammo-new ".\scripts\run_server.py" "/root/autodl-tmp/work/run_server.py"

# 杀旧进程 + 重启
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_execute.py" mammo-new "pkill -9 -f uvicorn 2>/dev/null; sleep 1; nohup /root/miniconda3/bin/python /root/autodl-tmp/work/run_server.py > /tmp/server.log 2>&1 & sleep 3; curl -s http://127.0.0.1:6006/api/v1/health"
```

#### 健康检查

```powershell
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_execute.py" mammo-new "curl -s http://127.0.0.1:6006/api/v1/health"
```

公网: `https://u528859-78351e099688.westd.seetacloud.com:8443/api/v1/health`

#### 查看日志

```powershell
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_execute.py" mammo-new "tail -30 /tmp/server.log"
```

### 联合推理 (standalone)

#### 部署模型代码 + 权重到实例

```powershell
$env:MSYS_NO_PATHCONV = "1"

# 模型代码 (必须保持 engine/ 下的目录结构)
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_upload.py" mammo-new ".\engine\dffdg\dffdg.py" "/root/autodl-tmp/work/engine/dffdg.py"
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_upload.py" mammo-new ".\engine\lasgam\lasgam-128-6.py" "/root/autodl-tmp/work/engine/lasgam-128-6.py"

# 推理脚本
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_upload.py" mammo-new ".\scripts\joint_inference.py" "/root/autodl-tmp/work/joint_inference.py"

# 模型权重
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_upload.py" mammo-new ".\models\checkpoints\dffdg\dffdg_best.pth" "/root/autodl-tmp/work/checkpoints/dffdg_best.pth"
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_upload.py" mammo-new ".\models\checkpoints\lasgam\lasgam_best.pth" "/root/autodl-tmp/work/checkpoints/lasgam_best.pth"
```

#### 运行推理

```powershell
# 快速测试 (随机 10 患者，仅分类)
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_execute.py" mammo-new "cd /root/autodl-tmp/work && /root/miniconda3/bin/python joint_inference.py --max-patients 10"

# 测试 + 可视化 (CAM 热力图 + ROI 标注)
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_execute.py" mammo-new "cd /root/autodl-tmp/work && /root/miniconda3/bin/python joint_inference.py --max-patients 10 --save-visualizations"

# 全量推理 (1287 患者)
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_execute.py" mammo-new "cd /root/autodl-tmp/work && /root/miniconda3/bin/python joint_inference.py"
```

#### 下载推理结果

```powershell
$env:MSYS_NO_PATHCONV = "1"
# CAM 热力图
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_download.py" mammo-new "/root/autodl-tmp/work/output/cam/" ".\output\cam\" --recursive
# ROI 标注
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_download.py" mammo-new "/root/autodl-tmp/work/output/roi/" ".\output\roi\" --recursive
```

### 远程目录结构

```
/root/autodl-tmp/
├── data/
│   └── ddsm_gray_600/                  # 训练/测试数据 (1287 患者, 5148 张图)
│       ├── benign/                      # 623 例
│       └── malignant/                   # 664 例
└── work/
    ├── backend/                         # FastAPI 应用 (Phase 1-2)
    │   ├── main.py                      # 应用入口 + lifespan (自动建表)
    │   ├── api/v1/endpoints/            # health, studies, images, diagnosis
    │   ├── engine/                      # lasgam, dffdg, diagnosis, birads, cam_roi
    │   ├── services/                    # dicom_parser, storage, study_service
    │   ├── models/                      # SQLAlchemy ORM (9 tables)
    │   ├── schemas/                     # Pydantic v2 schemas
    │   ├── annotation/                  # generator
    │   └── db/                          # session, migrations
    ├── engine/                          # 原始模型代码
    │   ├── dffdg.py                     # DFFDG model (DFFM + FFM)
    │   └── lasgam-128-6.py              # LAS-GAM model (GMIC)
    ├── checkpoints/
    │   ├── dffdg_best.pth               # DFFDG 权重 (70 MB)
    │   └── lasgam_best.pth              # LAS-GAM 权重 (415 MB)
    ├── joint_inference.py               # 联合推理脚本
    ├── run_server.py                    # FastAPI 启动脚本
    ├── requirements.txt                 # Python 依赖
    └── output/                          # 推理产出 (--save-visualizations)
        ├── cam/                          # CAM 热力图 PNG
        └── roi/                          # ROI JSON + 标注框 PNG
```

### 部署后端代码

首次部署或更新后端代码时：

```powershell
# 1. 本地打包
Compress-Archive -Path ".\backend\*" -DestinationPath "$env:TEMP\backend.zip" -Force

# 2. 上传 zip
$env:MSYS_NO_PATHCONV = "1"
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_upload.py" mammo-new "$env:TEMP\backend.zip" "/root/autodl-tmp/work/backend.zip"

# 3. 解压 + 重启
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_execute.py" mammo-new "pkill -9 -f uvicorn; sleep 1; rm -rf /root/autodl-tmp/work/backend && unzip -q /root/autodl-tmp/work/backend.zip -d /root/autodl-tmp/work/backend && nohup /root/miniconda3/bin/python /root/autodl-tmp/work/run_server.py > /tmp/server.log 2>&1 & sleep 3; curl -s http://127.0.0.1:6006/api/v1/health"
```

### 创建新实例

如需创建新实例（当前实例被释放或不可用）：

```powershell
$token = (Get-Content .env | Select-String "AUTODL_TOKEN=(.*)").Matches.Groups[1].Value
$body = @{
    req_gpu_amount = 1
    expand_system_disk_by_gb = 0
    gpu_spec_uuid = "v-48g"
    image_uuid = "base-image-l2t43iu6uk"
    cuda_v_from = 118
} | ConvertTo-Json
$resp = Invoke-RestMethod -Uri "https://api.autodl.com/api/v1/dev/instance/pro/create" -Method Post -Body $body -ContentType "application/json" -Headers @{Authorization=$token}
$resp.data  # 返回新实例 UUID
```

> GPU 规格备选：`v-48g` (4090 48G), `v-48g-350w` (3090 48G), `5090-p` (5090 32G)
> 新实例需重新上传代码、权重和数据。数据盘不跨实例共享。
> 创建后需添加 SSH alias 到 `~/.ssh/config`:
> ```
> Host mammo-new
>     HostName connect.{region}.seetacloud.com
>     User root
>     Port {port}
>     IdentityFile C:\Users\CloudChexx\.ssh\id_rsa_mammo
> ```

### 已释放/废弃的实例

| 实例 | UUID | 用途 | 状态 |
|------|------|------|------|
| mammo-train | `pro-78359f0e5695` | LAS-GAM 训练 (AUC 0.834) | ✅ 已释放 |
| mammo-dffdg | `pro-7835d3186050` | DFFDG 训练 (Val AUC 0.762) | ✅ 已释放 |
| mammo-joint | `pro-7835bd3832f7` | 联合推理 (RTX 4090 48G) | ⚫ 资源不足, 不可用 |

训练产出（权重、代码）均已下载到本地 `models/checkpoints/` 和 `engine/`。

### Python 3.8 注意事项

AutoDL 基础镜像 (`base-image-l2t43iu6uk`) 使用 Python 3.8，运行代码前确认：
- 已安装 `eval_type_backport` (`pip install eval_type_backport`)
- 所有 `X | None` 已替换为 `Optional[X]`
- 所有 `list[X]`, `dict[K,V]` 替换为 `List[X]`, `Dict[K,V]` (type annotations only)
- `typing.Annotated` 替换为 `typing_extensions.Annotated`
- 所有 `.py` 文件顶部有 `from __future__ import annotations`
- `backend/main.py` 顶部有 `import eval_type_backport  # noqa: F401`
