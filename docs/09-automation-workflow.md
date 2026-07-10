# AutoDL + SSH-Skill 联合操作指南 v1.0

## 概述

本文档说明如何通过 AutoDL Pro API + ssh-skill 实现 MammoCoPilot 开发的**全自动化 GPU 服务器管理**。

**核心目标**: 把"租卡 → 配环境 → 开发/训练 → 关机"变成几条命令，减少重复操作和 GPU 闲置浪费。

---

## 工具链

```
┌──────────────────────────────────────────────────────────────┐
│                     工具链架构                                │
│                                                              │
│  AutoDL Pro API                 ssh-skill                    │
│  ─────────────                  ─────────                    │
│  • 创建/开机/关机/释放           • SSH 远程命令执行             │
│  • 查状态/SSH信息/余额           • 文件上传/下载               │
│  • 保存/管理镜像                 • 服务器间传输                │
│  • start_command 开机自动执行     • SSH 隧道 (端口转发)        │
│                                 • 守护进程长连接              │
│                                                              │
│  管理实例生命周期                 管理实例内部操作              │
└──────────────────────────────────────────────────────────────┘
```

**工作目录**:
- AutoDL API 脚本: `scripts/autodl_*.py` (待开发)
- ssh-skill 脚本: `~/.claude/skills/ssh-skill/scripts/`
- API Token: 环境变量 `AUTODL_TOKEN` 或 `.env` 文件

---

## 前置准备 (一次性)

### 1. 获取 AutoDL API Token

登录 [AutoDL 控制台](https://www.autodl.com/console) → 账号 → 设置 → 开发者Token → 复制

```bash
# 写入环境变量 (Windows PowerShell)
[Environment]::SetEnvironmentVariable("AUTODL_TOKEN", "你的token", "User")

# 或在项目 .env 中
echo AUTODL_TOKEN=你的token >> .env
```

### 2. 确认 ssh-skill 可用

```bash
python ~/.claude/skills/ssh-skill/scripts/ssh_config_manager_v3.py list-servers
# 应该返回 JSON 数组，至少有一台服务器
```

### 3. 创建 MammoCoPilot 基础镜像 (一次性,最重要)

```bash
# Step 1: 在 AutoDL 控制台手动租一台 GPU
# 选 PyTorch 2.x 基础镜像

# Step 2: SSH 上去配环境
ssh root@<host> -p <port>

# Step 3: 一键安装全部依赖
git clone <your-repo> /root/ruxianai-agent
cd /root/ruxianai-agent
bash scripts/setup_env.sh   # 安装 Docker, Python 依赖, 下载模型权重

# Step 4: 验证
docker-compose up -d
curl http://localhost:8000/health

# Step 5: 保存为镜像
# 控制台 → 实例 → 更多 → 保存镜像
# 或通过 API:
curl -X POST https://api.autodl.com/api/v1/dev/instance/pro/image/save \
  -H "Authorization: $AUTODL_TOKEN" \
  -d '{"instance_uuid":"<实例ID>", "image_name":"mammocopilot-v1"}'

# 记录返回的 image_uuid: ____________________
```

之后每次创建实例只需指定这个 `image_uuid`，3 分钟环境就绪。

---

## 每日操作手册

### 场景 1: 开始开发 (开机 + 连上)

**目标**: 把一台 GPU 实例开起来，配好 SSH，启动服务，准备开发。

**手动步骤** (当前):

```bash
# Step 1: 开机 (如果有已关机的实例)
python scripts/autodl_start.py --instance <实例ID>
# 或创建新实例:
python scripts/autodl_start.py --create --gpu a10 --image mammocopilot-v1

# 输出:
# ✓ 实例 pro-abc123 已开机
# ✓ IP: 123.45.67.89, SSH端口: 28545
# ✓ 别名 mammo-gpu 已配置到 ~/.ssh/config
# ✓ API: http://123.45.67.89:8000
# ✓ 成本: ¥3.2/小时

# Step 2: 验证连接
python ~/.claude/skills/ssh-skill/scripts/ssh_execute.py mammo-gpu "nvidia-smi"

# Step 3: 确认服务运行
python ~/.claude/skills/ssh-skill/scripts/ssh_execute.py mammo-gpu \
  "cd /root/ruxianai-agent && docker-compose ps"
```

**等 `scripts/autodl_start.py` 写好后就是一条命令**:

```bash
python scripts/autodl_start.py --image mammocopilot-v1
# 输出上述全部信息，30秒内可用
```

### 场景 2: 同步代码到服务器

```bash
# 上传整个后端代码
MSYS_NO_PATHCONV=1 python ~/.claude/skills/ssh-skill/scripts/ssh_upload.py \
  mammo-gpu "./backend/" "/root/ruxianai-agent/backend/" --recursive

# 仅上传改动文件 (加 --resume 跳过已有)
MSYS_NO_PATHCONV=1 python ~/.claude/skills/ssh-skill/scripts/ssh_upload.py \
  mammo-gpu "./backend/engine/lasgam.py" "/root/ruxianai-agent/backend/engine/" --resume
```

### 场景 3: 远程调试 (查看日志/运行测试)

```bash
# 查看 API 日志
python ~/.claude/skills/ssh-skill/scripts/ssh_execute.py mammo-gpu \
  "docker-compose -f /root/ruxianai-agent/docker-compose.yml logs api --tail 50"

# 运行测试
python ~/.claude/skills/ssh-skill/scripts/ssh_execute.py mammo-gpu \
  "cd /root/ruxianai-agent && python -m pytest tests/ -v"

# 直接访问远程 API (通过 SSH 隧道)
python ~/.claude/skills/ssh-skill/scripts/ssh_tunnel.py start mammo-gpu --remote-port 8000
# 然后浏览器访问 http://127.0.0.1:<本地端口>/docs
```

### 场景 4: 训练模型

```bash
# 上传最新代码
MSYS_NO_PATHCONV=1 python ~/.claude/skills/ssh-skill/scripts/ssh_upload.py \
  mammo-gpu "./" "/root/ruxianai-agent/" --recursive --resume

# 后台运行训练 (nohup, 断SSH不中断)
python ~/.claude/skills/ssh-skill/scripts/ssh_execute.py mammo-gpu \
  "cd /root/ruxianai-agent && nohup python lasgam-128-6.py > train.log 2>&1 &"

# 查看训练进度
python ~/.claude/skills/ssh-skill/scripts/ssh_execute.py mammo-gpu \
  "tail -20 /root/ruxianai-agent/train.log"

# 训练完自动关机 (在训练命令末尾加)
python ~/.claude/skills/ssh-skill/scripts/ssh_execute.py mammo-gpu \
  "cd /root/ruxianai-agent && python lasgam-128-6.py && curl -X POST https://api.autodl.com/api/v1/dev/instance/pro/power_off -H 'Authorization: $AUTODL_TOKEN' -d '{\"instance_uuid\":\"pro-abc123\"}'"
```

### 场景 5: 下载训练好的模型权重

```bash
# 下载到本地
MSYS_NO_PATHCONV=1 python ~/.claude/skills/ssh-skill/scripts/ssh_download.py \
  mammo-gpu "/root/ruxianai-agent/models/checkpoints/fold_1_epoch_40.pth" \
  "./models/checkpoints/"

# 服务器间传输 (从训练服务器传到持久存储)
MSYS_NO_PATHCONV=1 python ~/.claude/skills/ssh-skill/scripts/ssh_server_transfer.py \
  mammo-gpu "/root/models/*.pth" storage-server "/backups/models/"
```

### 场景 6: 结束开发 (关机省钱)

```bash
# Step 1: 确认没有任务在跑
python ~/.claude/skills/ssh-skill/scripts/ssh_execute.py mammo-gpu \
  "nvidia-smi | grep python"

# Step 2: 备份数据库 (如需要)
python ~/.claude/skills/ssh-skill/scripts/ssh_execute.py mammo-gpu \
  "cd /root/ruxianai-agent && docker-compose exec postgres pg_dump -U mammo mammocopilot > /root/autodl-tmp/backup.sql"

# Step 3: 关机
curl -X POST https://api.autodl.com/api/v1/dev/instance/pro/power_off \
  -H "Authorization: $AUTODL_TOKEN" \
  -d '{"instance_uuid":"pro-abc123"}'

# Step 4: 查看本次费用
curl -X POST https://api.autodl.com/api/v1/dev/wallet/balance \
  -H "Authorization: $AUTODL_TOKEN"
```

---

## 成本管理

### 查余额

```bash
curl -X POST https://api.autodl.com/api/v1/dev/wallet/balance \
  -H "Authorization: $AUTODL_TOKEN" | python -c "import sys,json; d=json.load(sys.stdin); print(f'余额: ¥{d[\"data\"][\"assets\"]/1000:.2f}')"
```

### 估算训练成本

| GPU | 单价 (约) | LAS-GAM 训练 (5-fold, 40epoch) 预估 |
|-----|---------|-----------------------------------|
| RTX 3090 24G | ¥1.5/h | ~6h → ¥9 |
| RTX 4090 24G | ¥2.5/h | ~4h → ¥10 |
| A10 24G | ¥3.0/h | ~5h → ¥15 |
| RTX 4090 48G | ¥3.5/h | ~3h → ¥10.5 |

### 省钱技巧

1. **只用开机时段付费**: 不用时务必关机，关机只收存储费 (极低)
2. **训练用 nohup + 自动关机**: 训完自动关，不过夜
3. **开发用 Mock 模式**: 写代码时不开 GPU
4. **先用小数据调试**: 确认代码无误再用全量数据跑
5. **复用镜像**: 不要每次都重装环境

---

## 常见问题

### Q: 实例关机后代码还在吗？

**系统盘** (`/root/`) 关机后保留，但释放实例后清空。
**数据盘** (`/root/autodl-tmp/`) 关机、释放都保留 (需在释放时勾选保留)。

**最佳实践**:

```
/root/                        ← 系统盘 (关机保留, 释放清空)
├── ruxianai-agent/           ← Git clone 的代码 (可以从 Git 恢复)
└── autodl-tmp/               ← 数据盘 (永久保留)
    ├── dataset/               ← 训练数据 (放这里!)
    ├── models/                ← 训练好的权重 (放这里!)
    └── postgres-data/         ← 数据库文件 (放这里!)
```

### Q: 如何知道当前实例的 SSH 连接信息？

```bash
# AutoDL API 查 snapshot
curl "https://api.autodl.com/api/v1/dev/instance/pro/snapshot?instance_uuid=pro-abc123" \
  -H "Authorization: $AUTODL_TOKEN" | python -c "
import sys,json
d = json.load(sys.stdin)['data']
print(f'SSH: ssh {d[\"ssh_user\"]}@{d[\"ssh_host\"]} -p {d[\"ssh_port\"]}')
"
```

### Q: ssh-skill 连接失败？

```bash
# 查看当前配置
python ~/.claude/skills/ssh-skill/scripts/ssh_config_manager_v3.py list-servers

# 更新某台服务器的连接信息
python ~/.claude/skills/ssh-skill/scripts/ssh_config_manager_v3.py update mammo-gpu \
  --host <新IP> --port <新端口>

# 测试连接
python ~/.claude/skills/ssh-skill/scripts/ssh_execute.py mammo-gpu "hostname"
```

---

## 速查表

| 操作 | 命令 |
|------|------|
| 远程执行命令 | `python ~/.claude/skills/ssh-skill/scripts/ssh_execute.py <别名> "<命令>"` |
| 上传文件 | `MSYS_NO_PATHCONV=1 python ~/.claude/skills/ssh-skill/scripts/ssh_upload.py <别名> "<本地>" "<远程>"` |
| 下载文件 | `MSYS_NO_PATHCONV=1 python ~/.claude/skills/ssh-skill/scripts/ssh_download.py <别名> "<远程>" "<本地>"` |
| 服务器间传输 | `MSYS_NO_PATHCONV=1 python ~/.claude/skills/ssh-skill/scripts/ssh_server_transfer.py <源> "<路径>" <目标> "<路径>"` |
| 列出所有服务器 | `python ~/.claude/skills/ssh-skill/scripts/ssh_config_manager_v3.py list-servers` |
| 查找服务器 | `python ~/.claude/skills/ssh-skill/scripts/ssh_config_manager_v3.py find "<关键词>"` |
| 开机实例 | `POST /api/v1/dev/instance/pro/power_on` |
| 关机实例 | `POST /api/v1/dev/instance/pro/power_off` |
| 查实例状态 | `GET /api/v1/dev/instance/pro/status` |
| 查实例详情 (SSH信息) | `GET /api/v1/dev/instance/pro/snapshot` |
| 查余额 | `POST /api/v1/dev/wallet/balance` |
| 训练 (后台+自动关机) | `nohup python train.py && curl power_off` |
| 查看 GPU 使用 | `nvidia-smi` |
| 查看训练日志 | `tail -f train.log` |
