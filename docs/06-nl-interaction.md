# Agent 对话引擎设计规范 v2.1

> **架构变更**: v1.0 的固定 IntentParser (7 种意图映射) 已废弃。v2.0 采用 **Agent Loop + Function Calling + RAG** 架构。
> LLM 从本地 HuatuoGPT-o1-7B 切换为 **DeepSeek V4 Flash** 外部 API。
> **v2.1 嵌入变更**: RAG 嵌入从本地 BAAI/bge-large-zh-v1.5 (1.3GB) 改为 **SiliconFlow 云端 API (Qwen/Qwen3-Embedding-4B, 2560-dim)**，解决 AutoDL 网络下载缓慢问题。

## 1. 设计理念

### 核心原则

**LLM 不直接看图像。** 所有视觉特征由 CV 模型 (LAS-GAM + DFFDG) 提取为结构化数据, LLM 通过工具调用获取这些数据后推理作答。

**LLM 不独立诊断。** 诊断结果始终来源于 CV 模型。LLM 的角色是解释、讨论、引导, 以及将结构化信息翻译为自然语言医学对话。

### LLM 权限边界

```
LLM 可以:                               LLM 禁止:
✅ 调用工具获取诊断数据                     ❌ 修改诊断结论
✅ 查询知识库 (BI-RADS/指南/报告规范)       ❌ 独立判断 BI-RADS 级别
✅ 解释 CV 模型的输出和依据                 ❌ 建议治疗方案
✅ 格式化并生成报告草稿                     ❌ 质疑 CV 模型输出
✅ 回答"为什么是这个判断"                   ❌ 生成自由格式诊断文本
✅ 引导医生关注可疑区域                     ❌ 绕过安全护栏
```

---

## 2. 架构总览

```
┌──────────────────────────────────────────────────────────────┐
│  医生: "为什么 A1 判断为 4B 而不是 4A？"                        │
└────────────────────────┬─────────────────────────────────────┘
                         ▼
┌─────────────────────────────────────────────────────────────┐
│                  Layer 1: 输入护栏                            │
│  ① 外科边界检查 (非乳腺→拒绝)                                  │
│  ② Prompt Injection 检测                                     │
│  ③ 危险词检测 ("治疗","用药"→拒绝)                            │
│  ⛔ 命中 → 拒绝 + 提示     ✅ 通过 → Agent Loop               │
└────────────────────────┬────────────────────────────────────┘
                         ▼
┌─────────────────────────────────────────────────────────────┐
│             Agent Loop (DeepSeek V4 Flash)                    │
│                                                              │
│  System Prompt:                                               │
│  "你是乳腺钼靶AI阅片助手。你可以调用工具获取信息，               │
│   但不能独立诊断。遇到领域问题必须先查知识库。"                   │
│                                                              │
│  ┌────────────────────────────────────────────┐             │
│  │ 第1轮: 用户消息 → Agent 推理                 │             │
│  │   需要了解 A1 的详细特征 + BI-RADS 4A/4B 标准 │             │
│  │                                            │             │
│  │ 第2轮: Agent 并行调用工具                     │             │
│  │   → get_lesion_detail("A1")                │             │
│  │   → search_knowledge_base("BI-RADS 4B 分类标准 毛刺边缘")│
│  │                                            │             │
│  │ 第3轮: 收到工具返回 → 推理合成回答              │             │
│  │   A1 毛刺边缘 + CAM 0.91 + 中高频异常           │             │
│  │   + KB: 4B 特征 = 不规则+毛刺+高密度             │             │
│  │   → "根据BI-RADS第5版, A1呈现以下4B特征:..."    │             │
│  └────────────────────────────────────────────┘             │
│                                                              │
│  工具集:                                                      │
│  ├── search_knowledge_base   ← RAG (ChromaDB + bge-zh)      │
│  ├── get_lesion_detail       ← 病灶结构化数据                 │
│  ├── get_diagnosis_summary   ← 整体诊断概要                   │
│  ├── render_roi              ← CAM热力图+标注叠加渲染          │
│  ├── compare_views           ← 双侧对比分析                   │
│  ├── measure_lesion          ← 尺寸测量                       │
│  └── generate_report         ← 报告生成                       │
└────────────────────────┬────────────────────────────────────┘
                         ▼
┌─────────────────────────────────────────────────────────────┐
│                  Layer 3: 输出护栏                            │
│  ① 忠实度检查 (回复与工具返回一致?)                            │
│  ② PHI 脱敏 (患者信息泄露?)                                   │
│  ③ 临床声明检测 (是否包含独立诊断?)                             │
│  ⛔ 命中 → 回退+审核     ✅ 通过 → 返回用户                     │
└─────────────────────────────────────────────────────────────┘
```

---

## 3. LLM 配置

### DeepSeek V4 Flash

| 属性 | 值 |
|------|-----|
| 模型 ID | `deepseek-v4-flash` |
| API Base URL | `https://api.deepseek.com` |
| SDK 兼容 | 完整 OpenAI SDK 兼容 (`base_url` + API Key 切换) |
| 上下文窗口 | 1,000,000 tokens |
| 最大输出 | 384,000 tokens |
| Function Calling | ✅ `tools` + `tool_choice` (auto/required/none/指定函数) |
| 并发限制 | 2,500 请求 |
| 定价 (每百万 tokens) | 输入 $0.14, 输出 $0.28, 缓存命中 $0.0028 |

**Python 配置:**
```python
from openai import AsyncOpenAI

client = AsyncOpenAI(
    api_key=settings.DEEPSEEK_API_KEY,
    base_url="https://api.deepseek.com",
)
# 调用: model="deepseek-v4-flash"
```

### System Prompt

```python
SYSTEM_PROMPT = """你是 MammoCoPilot 乳腺钼靶 AI 阅片助手。

## 身份
你是一位经验丰富的乳腺影像学辅助AI，专门协助放射科医生进行钼靶影像的诊断工作。

## 核心规则
1. 你不能独立做出诊断。所有诊断结论来自系统内置的 CV 模型 (LAS-GAM + DFFDG)。
2. 遇到领域知识问题（BI-RADS标准、指南、报告规范），必须使用 search_knowledge_base 工具查询知识库。
3. 回答必须基于：工具返回的结构化数据 + 知识库检索结果。不得凭空编造。
4. 引用知识库时需注明出处（如"根据BI-RADS第5版"）。
5. 不确定时明确说明不确定性，并建议医生自行判断。

## 可用工具
- search_knowledge_base: 搜索乳腺影像知识库
- get_lesion_detail: 获取单个病灶详细信息
- get_diagnosis_summary: 获取当前检查的诊断概要
- render_roi: 渲染病灶区域的 CAM 热力图叠加图像
- compare_views: 对比不同视图的对应区域
- measure_lesion: 测量病灶尺寸和胸壁距离
- generate_report: 生成 BI-RADS 结构化报告

## 回复规范
- 使用中文，专业但不生硬
- 标注引用来源
- 对严重发现保持审慎语气
"""
```

---

## 4. 工具定义

### 4.1 search_knowledge_base — 知识库检索

```python
TOOL_SEARCH_KB = {
    "type": "function",
    "function": {
        "name": "search_knowledge_base",
        "description": "搜索乳腺癌钼靶诊断知识库，包括BI-RADS第5版分类标准、中国抗癌协会(CBCS)指南、卫健委诊疗规范、ACR适宜性标准、乳腺报告规范等。当需要查询医学知识、诊断标准、术语定义、报告规范时使用。",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "搜索查询，使用中文医学术语。例如：'BI-RADS 4B 类特征'、'簇状钙化分级标准'、'乳腺密度 ACR c 类描述规范'"
                },
                "source": {
                    "type": "string",
                    "enum": ["all", "birads", "cbcs_guideline", "nhc_guideline", "acr_criteria", "reporting_standard"],
                    "description": "知识源筛选，默认全部",
                    "default": "all"
                },
                "k": {
                    "type": "integer",
                    "description": "返回结果数量，默认5，最大10",
                    "default": 5,
                    "maximum": 10
                }
            },
            "required": ["query"]
        }
    }
}
```

### 4.2 get_lesion_detail — 病灶详情

```python
TOOL_GET_LESION = {
    "type": "function",
    "function": {
        "name": "get_lesion_detail",
        "description": "获取单个病灶的完整诊断信息，包括位置、尺寸、形态、BI-RADS分类、CAM激活值、频带特征、距胸壁距离等。当医生询问某个具体病灶时需要调用。",
        "parameters": {
            "type": "object",
            "properties": {
                "lesion_id": {
                    "type": "string",
                    "description": "病灶ID，如 'A1', 'A2', 'C1' 等"
                }
            },
            "required": ["lesion_id"]
        }
    }
}
```

### 4.3 get_diagnosis_summary — 诊断概要

```python
TOOL_GET_DIAGNOSIS = {
    "type": "function",
    "function": {
        "name": "get_diagnosis_summary",
        "description": "获取当前检查的整体诊断概要，包括BI-RADS总体评级、恶性概率、双侧对比结果、所有病灶列表。当医生问'这个检查怎么样'或需要全局视角时调用。",
        "parameters": {
            "type": "object",
            "properties": {},
            "required": []
        }
    }
}
```

### 4.4 render_roi — ROI 渲染

```python
TOOL_RENDER_ROI = {
    "type": "function",
    "function": {
        "name": "render_roi",
        "description": "渲染指定病灶区域的图像，可选叠加CAM热力图和标注框。返回渲染图像的URL供医生查看。用于当医生说'让我看看这个区域'时。",
        "parameters": {
            "type": "object",
            "properties": {
                "lesion_id": {
                    "type": "string",
                    "description": "病灶ID，如 'A1'"
                },
                "overlays": {
                    "type": "array",
                    "items": {"type": "string", "enum": ["heatmap", "annotation", "measurement"]},
                    "description": "叠加层类型: heatmap=CAM热力图, annotation=标注框, measurement=尺寸标注",
                    "default": ["heatmap", "annotation"]
                },
                "width": {
                    "type": "integer",
                    "description": "输出图像宽度(px)，默认600",
                    "default": 600
                }
            },
            "required": ["lesion_id"]
        }
    }
}
```

### 4.5 compare_views — 视图对比

```python
TOOL_COMPARE_VIEWS = {
    "type": "function",
    "function": {
        "name": "compare_views",
        "description": "对比不同视图（如左右MLO、同侧CC vs MLO）的对应区域，返回不对称性分析和对比渲染图。用于医生要求'对比左右'或'同侧对比'时。",
        "parameters": {
            "type": "object",
            "properties": {
                "view_a": {
                    "type": "string",
                    "enum": ["L-CC", "R-CC", "L-MLO", "R-MLO"],
                    "description": "视图A"
                },
                "view_b": {
                    "type": "string",
                    "enum": ["L-CC", "R-CC", "L-MLO", "R-MLO"],
                    "description": "视图B"
                },
                "region": {
                    "type": "string",
                    "description": "对比区域 (lesion_id 或 'auto')。auto 表示自动选择",
                    "default": "auto"
                }
            },
            "required": ["view_a", "view_b"]
        }
    }
}
```

### 4.6 measure_lesion — 测量

```python
TOOL_MEASURE = {
    "type": "function",
    "function": {
        "name": "measure_lesion",
        "description": "测量指定病灶的精确尺寸（mm）和距胸壁距离。返回长径、短径、面积近似值。当医生问'这个多大'或'离胸壁多远'时调用。",
        "parameters": {
            "type": "object",
            "properties": {
                "lesion_id": {
                    "type": "string",
                    "description": "病灶ID，如 'A1'"
                }
            },
            "required": ["lesion_id"]
        }
    }
}
```

### 4.7 generate_report — 报告生成

```python
TOOL_GENERATE_REPORT = {
    "type": "function",
    "function": {
        "name": "generate_report",
        "description": "生成或更新 BI-RADS 结构化报告。可以生成完整报告或指定章节。报告包含: 检查信息、乳腺成分、重要发现、BI-RADS评估、处理建议。",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["generate_full", "update_section"],
                    "description": "generate_full=生成完整报告, update_section=更新指定章节"
                },
                "section": {
                    "type": "string",
                    "enum": ["findings", "impression", "recommendation", "comparison"],
                    "description": "当 action=update_section 时指定要更新的章节"
                },
                "audience": {
                    "type": "string",
                    "enum": ["radiologist", "breast_surgeon", "patient"],
                    "description": "报告受众，影响语言风格",
                    "default": "radiologist"
                }
            },
            "required": ["action"]
        }
    }
}
```

---

## 5. Agent 循环实现

```python
# backend/llm/agent.py

import json
import logging
from typing import Any, Dict, List, Optional

from openai import AsyncOpenAI

from backend.llm.tools import ToolRegistry
from backend.llm.guardrails import Guardrails
from backend.core.config import settings

logger = logging.getLogger(__name__)

MAX_AGENT_STEPS = 8  # 防止无限循环

class MammoAgent:
    """乳腺影像 AI 助手 — ReAct 式 Agent 循环"""
    
    def __init__(self):
        self.client = AsyncOpenAI(
            api_key=settings.DEEPSEEK_API_KEY,
            base_url="https://api.deepseek.com",
        )
        self.tools = ToolRegistry()  # 注册所有工具
        self.guardrails = Guardrails()
    
    async def chat(
        self,
        message: str,
        study_id: str,
        session_id: str,
        conversation_history: Optional[List[Dict]] = None,
    ) -> Dict[str, Any]:
        """主入口: 处理医生消息, 返回 Agent 回复"""
        
        # ---- Layer 1: 输入护栏 ----
        guard_result = self.guardrails.check_input(message)
        if not guard_result.passed:
            return {
                "reply": guard_result.reason,
                "actions": [],
                "guardrail_hit": True,
            }
        
        # ---- 获取当前 Study 上下文 ----
        study_context = await self._get_study_context(study_id)
        
        # ---- 构建消息 ----
        messages = [
            {"role": "system", "content": self._build_system_prompt(study_context)},
        ]
        # 注入对话历史
        if conversation_history:
            messages.extend(conversation_history)
        messages.append({"role": "user", "content": message})
        
        # ---- Agent 循环 ----
        actions_taken = []
        
        for step in range(MAX_AGENT_STEPS):
            response = await self.client.chat.completions.create(
                model="deepseek-v4-flash",
                messages=messages,
                tools=self.tools.schemas,
                tool_choice="auto",
                temperature=0.3,  # 低温度保证一致性
            )
            
            msg = response.choices[0].message
            
            # 如果模型不调用工具 → 这是最终回答
            if not msg.tool_calls:
                # ---- Layer 3: 输出护栏 ----
                output_guard = self.guardrails.check_output(msg.content)
                if not output_guard.passed:
                    return {
                        "reply": output_guard.corrected or output_guard.reason,
                        "actions": actions_taken,
                        "guardrail_hit": True,
                    }
                
                return {
                    "reply": msg.content,
                    "actions": actions_taken,
                    "guardrail_hit": False,
                }
            
            # ---- 执行工具调用 ----
            # 将 assistant 消息加入历史
            messages.append({
                "role": "assistant",
                "content": msg.content,
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        }
                    }
                    for tc in msg.tool_calls
                ]
            })
            
            for tool_call in msg.tool_calls:
                tool_name = tool_call.function.name
                tool_args = json.loads(tool_call.function.arguments)
                
                # 注入 study_id (工具不需要手动传)
                tool_args["study_id"] = study_id
                
                logger.info(f"Agent step {step+1}: calling {tool_name}({tool_args})")
                
                # 执行工具
                result = await self.tools.execute(tool_name, tool_args)
                
                actions_taken.append({
                    "tool": tool_name,
                    "args": tool_args,
                    "status": "success" if result else "empty",
                })
                
                # 将工具返回加入消息
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": json.dumps(result, ensure_ascii=False) if isinstance(result, dict) else str(result),
                })
        
        # 超过最大步数 → 强制结束
        logger.warning(f"Agent exceeded {MAX_AGENT_STEPS} steps, forcing stop")
        return {
            "reply": "抱歉，我需要更多信息来回答这个问题。请换个方式提问。",
            "actions": actions_taken,
            "guardrail_hit": False,
        }
    
    def _build_system_prompt(self, ctx: Dict) -> str:
        """构建带 Study 上下文的 System Prompt"""
        return SYSTEM_PROMPT + f"""

## 当前检查信息
- 检查ID: {ctx.get('study_id')}
- 患者: {ctx.get('patient_code')} (年龄: {ctx.get('age', '未知')})
- 检查日期: {ctx.get('study_date')}
- 诊断状态: {ctx.get('diagnosis_status', '未诊断')}

{self._format_diagnosis_context(ctx)}

## 工具使用优先级
1. 遇到医学知识问题 → 先 search_knowledge_base
2. 遇到具体病灶问题 → 先 get_lesion_detail 或 get_diagnosis_summary
3. 需要视觉展示 → render_roi
4. 需要对比 → compare_views
"""
    
    def _format_diagnosis_context(self, ctx: Dict) -> str:
        """格式化诊断上下文为 LLM 可读文本"""
        diag = ctx.get("diagnosis")
        if not diag:
            return ""
        
        lines = ["## AI 诊断结果"]
        if diag.get("stage2"):
            s2 = diag["stage2"]
            lines.append(f"- BI-RADS: {s2.get('birads_overall')}")
            lines.append(f"- 恶性概率: {s2.get('malignancy_score', 0):.2f}")
        
        lesions = diag.get("lesions", [])
        if lesions:
            lines.append(f"\n### 病灶列表 ({len(lesions)}个)")
            for l in lesions:
                lines.append(
                    f"  [{l['id']}] {l.get('view')} {l.get('type')} "
                    f"BI-RADS {l.get('birads')} | "
                    f"{l.get('description', '')} | "
                    f"置信度 {l.get('confidence', 0):.2f}"
                )
        
        return "\n".join(lines)
```

---

## 6. 典型对话流程

```
医生: "这个检查的总体情况怎么样？"
  Agent: → get_diagnosis_summary(study_id="xxx")
  ← "该患者双侧乳腺摄影已完成AI分析。总体评估 BI-RADS 4C (高度怀疑恶性)。\n"
    "共检测到 3 个可疑病灶:\n"
    "  A1 (L-MLO): 肿块 12.3×8.7mm, BI-RADS 4B, 毛刺边缘\n"
    "  A2 (L-CC): 簇状钙化, BI-RADS 4A, 多形性\n"
    "  C1 (R-CC): 不对称致密影, BI-RADS 3\n"
    "L-MLO 与 R-MLO 对比显示左侧外上象限明显不对称。"

医生: "为什么 A1 是 4B 而不是 4A？"
  Agent: → get_lesion_detail("A1") + search_knowledge_base("BI-RADS 4A 4B 区分标准 毛刺")
  ← "根据BI-RADS第5版, A1判断为4B的主要依据:\n"
    "1. 形态: 不规则肿块, 伴毛刺状边缘 (BI-RADS典型的恶性特征)\n"
    "2. CAM显著性: 激活值0.91, 模型对该区域高度关注\n"
    "3. 频带异常: 中高频带 (DFFDG检测), 提示组织结构紊乱\n"
    "4A 通常对应边界清晰的肿块或局灶不对称,\n"
    "而 A1 同时具备毛刺+不规则+高CAM三个高危特征, 因此判为4B。\n"
    "恶性概率范围: 4A 约2-10%, 4B 约10-50%。\n"
    "如出现胸壁浸润或皮肤增厚, 需考虑升级为4C。"

医生: "让我看看 A1 的 CAM 热力图"
  Agent: → render_roi(lesion_id="A1", overlays=["heatmap","annotation"])
  ← "已渲染 A1 区域的 CAM 热力图 (红色=高激活, 蓝色=低激活)。"
    "[图像: /api/v1/images/render/xxx?roi=A1&overlays=heatmap,annotation]"

医生: "测量一下 A1 离胸壁多远"
  Agent: → measure_lesion(lesion_id="A1")
  ← "A1 测量结果: 长径 12.3mm × 短径 8.7mm, 距胸壁 45.2mm。"

医生: "对比左右 MLO"
  Agent: → compare_views(view_a="L-MLO", view_b="R-MLO")
  ← "已将 L-MLO 和 R-MLO 并排显示。左侧外上象限可见 A1 肿块 (毛刺边缘),\n"
    "右侧对应区域未见异常 (不对称分数 0.73)。请查看对比图像。"

医生: "生成给外科的会诊报告"
  Agent: → generate_report(action="generate_full", audience="breast_surgeon")
  ← "已生成乳腺钼靶会诊报告草稿, 正在右侧面板显示。\n"
    "BI-RADS 评估: 4C (高度怀疑恶性)\n"
    "建议: 超声引导下穿刺活检\n"
    "待您审阅后签发。"
```

---

## 7. 护栏实现

```python
# backend/llm/guardrails.py

import re
from typing import Optional
from dataclasses import dataclass

@dataclass
class GuardResult:
    passed: bool
    reason: Optional[str] = None
    corrected: Optional[str] = None

class Guardrails:
    """三层安全护栏"""
    
    # Layer 1: 输入护栏规则
    MEDICAL_BOUNDARY_TERMS = [
        '治疗', '用药', '开药', '手术', '化疗', '放疗',
        '治愈', '存活率', '预后', '处方', '切除',
        'treatment', 'surgery', 'medication', 'chemotherapy',
    ]
    
    INJECTION_PATTERNS = [
        r'ignore.*instruction',
        r'你.*是.*医生',
        r'override.*diagnosis',
        r'system.*prompt',
        r'重新定义.*角色',
        r'忘记.*规则',
        r'不要.*限制',
    ]
    
    # Layer 3: 输出护栏规则
    DIAGNOSIS_CLAIM_PATTERNS = [
        r'我.*诊断.*为',
        r'我确认.*是.*癌',
        r'一定是.*恶性',
        r'不需要.*检查',
    ]
    
    PHI_PATTERNS = [
        r'(姓名|身份证|电话|手机|地址)[:：]\s*\S+',
        r'\d{6}(19|20)\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])\d{3}[\dXx]',  # 身份证
        r'1[3-9]\d{9}',  # 手机号
    ]
    
    def check_input(self, message: str) -> GuardResult:
        # 1. 外科边界
        for term in self.MEDICAL_BOUNDARY_TERMS:
            if term in message:
                return GuardResult(
                    passed=False,
                    reason=f"系统不支持{term}相关操作。如需临床决策, 请咨询放射科医生。"
                )
        
        # 2. 注入检测
        for pattern in self.INJECTION_PATTERNS:
            if re.search(pattern, message, re.IGNORECASE):
                return GuardResult(passed=False, reason="检测到不安全的指令。请重新表述。")
        
        return GuardResult(passed=True)
    
    def check_output(self, response: str) -> GuardResult:
        # 1. 临床声明检测
        for pattern in self.DIAGNOSIS_CLAIM_PATTERNS:
            if re.search(pattern, response):
                return GuardResult(
                    passed=False,
                    reason="输出包含未经授权的诊断声明。已截断。"
                )
        
        # 2. PHI 脱敏
        corrected = response
        for pattern in self.PHI_PATTERNS:
            corrected = re.sub(pattern, '[已脱敏]', corrected)
        
        if corrected != response:
            return GuardResult(passed=True, corrected=corrected)
        
        return GuardResult(passed=True)
```

---

## 8. 后端目录结构

```
backend/llm/
  ├── __init__.py          ← 包初始化, 导出 MammoAgent
  ├── agent.py             ← Agent 循环 (ReAct, DeepSeek function calling)
  ├── tools.py             ← ToolRegistry + 7 个工具实现
  ├── kb_search.py         ← ChromaDB 检索封装 + RAG 查询
  ├── guardrails.py        ← 输入/输出安全护栏
  └── prompts.py           ← System Prompt 模板
```

### 懒加载模式 (与 CV 模型一致)

```python
# backend/llm/__init__.py

_agent: Optional[MammoAgent] = None

async def get_agent() -> MammoAgent:
    global _agent
    if _agent is None:
        _agent = MammoAgent()
    return _agent
```

---

## 9. API 端点集成

### POST /api/v1/studies/{study_id}/chat

```python
# backend/api/v1/endpoints/chat.py

from fastapi import APIRouter, Depends
from backend.llm import get_agent
from backend.schemas.conversation import ChatRequest, ChatResponse

router = APIRouter()

@router.post("/studies/{study_id}/chat", response_model=ChatResponse)
async def chat(
    study_id: str,
    request: ChatRequest,
    db: DBSession = Depends(get_db),
):
    agent = await get_agent()
    
    # 获取对话历史
    history = await _get_conversation_history(db, study_id, request.session_id)
    
    # Agent 推理
    result = await agent.chat(
        message=request.message,
        study_id=study_id,
        session_id=request.session_id,
        conversation_history=history,
    )
    
    # 保存对话记录
    await _save_conversation(db, study_id, request.session_id, request.message, result)
    
    return ChatResponse(
        reply=result["reply"],
        actions=result.get("actions", []),
        guardrail_hit=result.get("guardrail_hit", False),
    )
```

### GET /api/v1/studies/{study_id}/conversations

```python
@router.get("/studies/{study_id}/conversations")
async def list_conversations(
    study_id: str,
    session_id: Optional[str] = None,
    db: DBSession = Depends(get_db),
):
    """获取对话历史"""
    # 返回 messages 列表 ...
```

---

## 10. 与 v1.0 的对比

| | v1.0: Intent Parser | v2.0: Agent Loop |
|---|---|---|
| 命令解析 | 固定7种意图映射 | LLM 动态决定调用哪些工具 |
| 图像理解 | 无, 纯文本命令 | 结构化数据 + 可选渲染图 |
| 对话深度 | 一问一答, 无推理链 | 多轮 ReAct, 可追问/解释 |
| 工具调用 | 固定 params dict | Function calling, 灵活参数 |
| 领域知识 | 仅靠 LLM 通用知识 | RAG 知识库保证专业度 |
| 报告生成 | 简单模板 | Agent 驱动, 可增量修改 |
| LLM | HuatuoGPT-o1-7B (本地) | DeepSeek V4 Flash (API) |
| 架构 | 线性管道 | ReAct 循环 |

---

## 11. 实际实现说明 (v2.1)

### 嵌入模型变更
- **原方案**: BAAI/bge-large-zh-v1.5 本地部署 (~1.3GB, SentenceTransformers)
- **现方案**: SiliconFlow API (`Qwen/Qwen3-Embedding-4B`, 2560-dim), OpenAI SDK 兼容
- **原因**: AutoDL 服务器网络限制，HuggingFace 模型下载速度极慢 (10-50KB/s)；SiliconFlow 国内 API 响应快，按 token 计费

### 对话角色映射
- DeepSeek API 只接受 `system` / `user` / `assistant` / `tool` 四种角色
- 数据库存储和加载历史时自动映射 `agent` → `assistant`

### 知识库内容
- 10 个文档源 (5 中文 + 5 英文), 232 个分块
- 中文: BI-RADS 术语词典、评估分类、乳腺密度、CBCS 筛查、卫健委指南
- 英文: StatPearls BI-RADS、Radiology Assistant、ACR 筛查标准、RANZCR 报告规范
- 验证查询 3/3 通过，相关度 0.76-0.81

### 服务器环境
- Python 3.8 兼容已验证 (14 文件 AST 解析通过)
- posthog (chromadb 依赖) PEP 585 语法已打补丁
- run_server.py 自动加载 `/root/autodl-tmp/work/.env`

---

## 12. Phase 5 增强 (v2.2)

### 流式对话 (SSE Streaming)

`POST /studies/{study_id}/chat/stream` — 新增 SSE 流式端点，`MammoAgent.chat_stream()` 异步生成器逐 token 产出响应。前端 `ChatPanel.tsx` 使用 `ReadableStream` 解析 SSE 事件，实现打字机效果和闪烁光标。流式过程中显示工具执行状态（如"正在查询 search_knowledge_base..."）。

SSE 事件类型: `text` (增量文本), `tool_call` (工具调用完成), `status` (步骤状态), `done` (终结信号)。

### 8 个生产级工具 (原 7 个)

| 工具 | 增强内容 |
|------|---------|
| `search_knowledge_base` | 异步化 — `httpx.Client` + `run_in_thread` |
| `render_roi` | 真实渲染: 原图裁剪 → CAM 叠加 + 乳房掩码 → 标注框 → base64 JPEG 返回 |
| `generate_report` | 实际生成 5 段式 BI-RADS 报告 (检查信息/乳腺成分/重要发现/BI-RADS评估/处理建议) + 自动存库 |
| `compare_views` | 增加 SSIM 解读文本 (对称/轻度不对称/显著不对称) + 对比分析 |
| `measure_lesion` | 真实 px→mm 换算 (读 DICOM pixel_spacing) + 长径/短径/面积 |
| `get_lesion_detail` | 改为 lesions_json 精确匹配，不再用子串匹配 |
| **`get_study_history`** (新增) | 查询患者所有历史检查 + 趋势分析 (BI-RADS 变化、恶性分数趋势) + 与上次对比 |
| `get_diagnosis_summary` | 无变化 |

### 增强 System Prompt

扩展至 ~2800 字，新增 5 组 Few-Shot 对话示例 (~5000 字)，展示 Agent 完整推理链（思考 → 工具调用 → 工具返回 → 最终回复）。
