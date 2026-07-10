from __future__ import annotations

import json
import logging
from typing import Any, AsyncGenerator, Dict, List, Optional

from openai import AsyncOpenAI
from sqlalchemy import select

from backend.core.config import settings
from backend.db.session import AsyncSessionLocal
from backend.llm.guardrails import GuardResult, Guardrails
from backend.llm.prompts import SYSTEM_PROMPT, build_system_prompt
from backend.llm.tools import ToolRegistry
from backend.models.diagnosis import Diagnosis
from backend.models.patient import Patient
from backend.models.study import Study

logger = logging.getLogger(__name__)

MAX_AGENT_STEPS = 8  # 防止无限循环


class MammoAgent:
    """乳腺影像 AI 助手 — ReAct 式 Agent 循环。

    基于 DeepSeek V4 Flash (OpenAI-compatible API) 的 function calling 实现。
    支持多轮工具调用、输入/输出安全护栏、RAG 知识库查询。

    架构:
        1. Layer 1: 输入护栏 (Guardrails.check_input)
        2. Agent Loop: 消息 → DeepSeek → 处理 tool_calls → 循环
        3. Layer 3: 输出护栏 (Guardrails.check_output)
    """

    def __init__(self) -> None:
        """初始化 MammoAgent。

        使用 settings.LLM_API_KEY 作为主密钥 (DeepSeek 兼容),
        settings.LLM_ENDPOINT 和 settings.LLM_MODEL 作为后备。
        """
        # 优先使用 DeepSeek V4 Flash (主 LLM), 后备使用 settings.LLM_*
        api_key = settings.DEEPSEEK_API_KEY or settings.LLM_API_KEY
        base_url = settings.DEEPSEEK_BASE_URL or "https://api.deepseek.com"
        self.model: str = settings.DEEPSEEK_MODEL or "deepseek-v4-flash"

        # 如果没有配置 DeepSeek, 回退到通用 settings.LLM_* (通义千问等)
        if not settings.DEEPSEEK_API_KEY:
            api_key = settings.LLM_API_KEY
            base_url = settings.LLM_ENDPOINT
            self.model = settings.LLM_MODEL

        self.client = AsyncOpenAI(
            api_key=api_key,
            base_url=base_url,
        )
        self.tools = ToolRegistry()
        self.guardrails = Guardrails()

    async def chat(
        self,
        message: str,
        study_id: str,
        session_id: str,
        conversation_history: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """主入口: 处理医生消息, 返回 Agent 回复。

        Args:
            message: 用户消息。
            study_id: 当前检查 ID。
            session_id: 会话 ID (用于关联对话记录)。
            conversation_history: 可选的对话历史列表, 每项为
                {"role": "user"|"assistant", "content": str}。

        Returns:
            Dict 包含:
                - reply: Agent 回复文本
                - actions: 执行的工具调用列表
                - guardrail_hit: 是否被护栏拦截
        """
        # ── Layer 1: 输入护栏 ──
        guard_result: GuardResult = self.guardrails.check_input(message)
        if not guard_result.passed:
            return {
                "reply": guard_result.reason or "消息被安全护栏拦截。",
                "actions": [],
                "guardrail_hit": True,
            }

        # ── 获取当前 Study 上下文 ──
        study_context: Dict[str, Any] = await self._get_study_context(study_id)

        # ── 构建消息列表 ──
        messages: List[Dict[str, Any]] = [
            {"role": "system", "content": self._build_system_prompt(study_context)},
        ]

        # 注入对话历史
        if conversation_history:
            messages.extend(conversation_history)

        messages.append({"role": "user", "content": message})

        # ── Agent 循环 ──
        actions_taken: List[Dict[str, Any]] = []

        for step in range(MAX_AGENT_STEPS):
            logger.debug(
                "Agent step %d/%d: sending %d messages",
                step + 1, MAX_AGENT_STEPS, len(messages),
            )

            response = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,  # type: ignore[arg-type]
                tools=self.tools.schemas,  # type: ignore[arg-type]
                tool_choice="auto",
                temperature=0.3,  # 低温度保证一致性
            )

            msg = response.choices[0].message

            # 如果模型不调用工具 → 这是最终回答
            if not msg.tool_calls:
                final_content = msg.content or ""

                # ── Layer 3: 输出护栏 ──
                output_guard: GuardResult = self.guardrails.check_output(final_content)
                if not output_guard.passed:
                    return {
                        "reply": output_guard.corrected or output_guard.reason or "输出被安全护栏拦截。",
                        "actions": actions_taken,
                        "guardrail_hit": True,
                    }

                return {
                    "reply": output_guard.corrected or final_content,
                    "actions": actions_taken,
                    "guardrail_hit": False,
                }

            # ── 执行工具调用 ──
            # 将 assistant 消息 (含 tool_calls) 加入历史
            assistant_msg: Dict[str, Any] = {
                "role": "assistant",
                "content": msg.content,
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in msg.tool_calls
                ],
            }
            messages.append(assistant_msg)

            for tool_call in msg.tool_calls:
                tool_name: str = tool_call.function.name
                tool_args: Dict[str, Any] = json.loads(tool_call.function.arguments)

                # 注入 study_id (工具不需要手动传)
                tool_args["study_id"] = study_id

                logger.info(
                    "Agent step %d: calling %s(%s)",
                    step + 1, tool_name, json.dumps(tool_args, ensure_ascii=False),
                )

                # 执行工具
                result: Any = await self.tools.execute(tool_name, tool_args)

                actions_taken.append({
                    "tool": tool_name,
                    "args": tool_args,
                    "status": "error" if isinstance(result, dict) and "error" in result else "success",
                })

                # 将工具返回加入消息
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": json.dumps(result, ensure_ascii=False) if isinstance(result, dict) else str(result),
                })

        # 超过最大步数 → 强制结束
        logger.warning("Agent exceeded %d steps, forcing stop", MAX_AGENT_STEPS)
        return {
            "reply": "抱歉，我需要更多信息来回答这个问题。请换个方式提问。",
            "actions": actions_taken,
            "guardrail_hit": False,
        }

    async def chat_stream(
        self,
        message: str,
        study_id: str,
        session_id: str,
        conversation_history: Optional[List[Dict[str, Any]]] = None,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """Like :meth:`chat` but yields SSE-compatible dicts for each step.

        Yields:
            Dict with keys:
                - ``type``: ``"status"`` | ``"text"`` | ``"tool_call"`` | ``"done"``
                - plus event-specific fields (``step``, ``message``, ``content``,
                  ``name``, ``args``, ``actions``, ``guardrail_hit``).
        """
        # ── Layer 1: 输入护栏 ──
        guard_result: GuardResult = self.guardrails.check_input(message)
        if not guard_result.passed:
            yield {
                "type": "text",
                "content": guard_result.reason or "消息被安全护栏拦截。",
            }
            yield {"type": "done", "actions": [], "guardrail_hit": True}
            return

        # ── 获取当前 Study 上下文 ──
        study_context: Dict[str, Any] = await self._get_study_context(study_id)

        # ── 构建消息列表 ──
        messages: List[Dict[str, Any]] = [
            {"role": "system", "content": self._build_system_prompt(study_context)},
        ]

        if conversation_history:
            messages.extend(conversation_history)

        messages.append({"role": "user", "content": message})

        # ── Agent 循环 ──
        actions_taken: List[Dict[str, Any]] = []

        for step in range(MAX_AGENT_STEPS):
            yield {
                "type": "status",
                "step": step + 1,
                "message": f"正在分析 (第{step + 1}步)...",
            }

            logger.debug(
                "Agent stream step %d/%d: sending %d messages",
                step + 1, MAX_AGENT_STEPS, len(messages),
            )

            # ── 流式调用 DeepSeek ──
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,  # type: ignore[arg-type]
                tools=self.tools.schemas,  # type: ignore[arg-type]
                tool_choice="auto",
                temperature=0.3,
                stream=True,
            )

            # Accumulate streaming response
            content_chunks: List[str] = []
            tool_call_accums: Dict[int, Dict[str, Any]] = {}

            async for chunk in response:
                if not chunk.choices:
                    continue

                delta = chunk.choices[0].delta
                finish_reason = chunk.choices[0].finish_reason

                # Text content delta
                if delta.content:
                    content_chunks.append(delta.content)
                    yield {"type": "text", "content": delta.content}

                # Tool call deltas (may arrive across multiple chunks)
                if delta.tool_calls:
                    for tc_delta in delta.tool_calls:
                        idx: int = tc_delta.index
                        if idx not in tool_call_accums:
                            tool_call_accums[idx] = {
                                "id": "",
                                "function": {"name": "", "arguments": ""},
                            }
                        if tc_delta.id:
                            tool_call_accums[idx]["id"] = tc_delta.id
                        if tc_delta.function:
                            if tc_delta.function.name:
                                tool_call_accums[idx]["function"]["name"] = tc_delta.function.name
                            if tc_delta.function.arguments:
                                tool_call_accums[idx]["function"]["arguments"] += tc_delta.function.arguments

                # Optional: early break on finish (not strictly necessary)
                if finish_reason:
                    pass

            # ── After stream completes ──

            # Reconstruct full text content (may be empty string)
            full_content: str = "".join(content_chunks)

            # No tool calls → this is the final answer
            if not tool_call_accums:
                # ── Layer 3: 输出护栏 ──
                output_guard: GuardResult = self.guardrails.check_output(full_content)
                if not output_guard.passed:
                    # Guardrail corrected/rejected content may differ from streamed text.
                    # Yield the corrected version as the final text.
                    corrected: str = output_guard.corrected or output_guard.reason or ""
                    # If the corrected text is different, we should notify. For simplicity,
                    # we just yield it as text and let the front-end replace the content.
                    yield {"type": "text", "content": corrected}
                    yield {"type": "done", "actions": actions_taken, "guardrail_hit": True}
                    return

                yield {"type": "done", "actions": actions_taken, "guardrail_hit": False}
                return

            # ── Has tool calls: execute them ──

            # Build assistant message for history (matching non-streaming format)
            tool_calls_list: List[Dict[str, Any]] = []
            for idx in sorted(tool_call_accums.keys()):
                tc: Dict[str, Any] = tool_call_accums[idx]
                tool_calls_list.append({
                    "id": tc["id"],
                    "type": "function",
                    "function": {
                        "name": tc["function"]["name"],
                        "arguments": tc["function"]["arguments"],
                    },
                })

            assistant_msg: Dict[str, Any] = {
                "role": "assistant",
                "content": full_content or None,
                "tool_calls": tool_calls_list,
            }
            messages.append(assistant_msg)

            # Execute each tool
            for tc_data in tool_calls_list:
                tool_name: str = tc_data["function"]["name"]
                tool_args: Dict[str, Any] = json.loads(tc_data["function"]["arguments"])

                # Inject study_id
                tool_args["study_id"] = study_id

                yield {
                    "type": "status",
                    "step": step + 1,
                    "message": f"正在查询 {tool_name}...",
                }
                yield {
                    "type": "tool_call",
                    "name": tool_name,
                    "args": tool_args,
                }

                logger.info(
                    "Agent stream step %d: calling %s(%s)",
                    step + 1, tool_name, json.dumps(tool_args, ensure_ascii=False),
                )

                # Execute tool
                result: Any = await self.tools.execute(tool_name, tool_args)

                actions_taken.append({
                    "tool": tool_name,
                    "args": tool_args,
                    "status": "error" if isinstance(result, dict) and "error" in result else "success",
                })

                # Append tool result as message for next LLM call
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc_data["id"],
                    "content": json.dumps(result, ensure_ascii=False) if isinstance(result, dict) else str(result),
                })

        # ── Exceeded max steps ──
        logger.warning("Agent stream exceeded %d steps, forcing stop", MAX_AGENT_STEPS)
        yield {
            "type": "text",
            "content": "抱歉，我需要更多信息来回答这个问题。请换个方式提问。",
        }
        yield {"type": "done", "actions": actions_taken, "guardrail_hit": False}

    # ── 内部辅助方法 ──────────────────────────────────────

    async def _get_study_context(self, study_id: str) -> Dict[str, Any]:
        """从数据库查询 Study 上下文信息。

        Args:
            study_id: 检查 ID。

        Returns:
            包含 Study、Patient、Diagnosis 信息的 dict。
        """
        async with AsyncSessionLocal() as db:
            # 查询 Study
            study_stmt = select(Study).where(Study.id == study_id)
            study_result = await db.execute(study_stmt)
            study: Optional[Study] = study_result.scalar_one_or_none()

            if study is None:
                return {"study_id": study_id, "error": "Study not found"}

            ctx: Dict[str, Any] = {
                "study_id": study.id,
                "study_date": str(study.study_date) if study.study_date else None,
                "modality": study.modality,
                "description": study.description,
                "status": study.status,
                "clinical_info": study.clinical_info,
                "stage1_risk": study.stage1_risk,
                "birads_overall": study.birads_overall,
                "malignancy_score": study.malignancy_score,
            }

            # 查询 Patient
            if study.patient_id:
                patient_stmt = select(Patient).where(Patient.id == study.patient_id)
                patient_result = await db.execute(patient_stmt)
                patient: Optional[Patient] = patient_result.scalar_one_or_none()
                if patient:
                    ctx["patient_code"] = patient.patient_code
                    ctx["age"] = patient.age
                    ctx["breast_density"] = patient.breast_density
            else:
                ctx["patient_code"] = "未知"
                ctx["age"] = None

            # 查询 Diagnosis
            diag_stmt = select(Diagnosis).where(Diagnosis.study_id == study_id)
            diag_result = await db.execute(diag_stmt)
            diagnosis: Optional[Diagnosis] = diag_result.scalar_one_or_none()

            if diagnosis:
                ctx["diagnosis_status"] = diagnosis.status
                ctx["diagnosis"] = {
                    "stage2": {
                        "birads_overall": diagnosis.birads_overall,
                        "malignancy_score": diagnosis.malignancy_score,
                        "fusion_prob": diagnosis.fusion_prob,
                        "global_prob": diagnosis.global_prob,
                        "local_prob": diagnosis.local_prob,
                        "cam_prob": diagnosis.cam_prob,
                    },
                    "lesions": self._parse_lesions(diagnosis.lesions_json),
                    "contralateral_comparison": diagnosis.contralateral_comparison,
                }
            else:
                ctx["diagnosis_status"] = "未诊断"
                ctx["diagnosis"] = None

            return ctx

    @staticmethod
    def _build_system_prompt(ctx: Dict[str, Any]) -> str:
        """构建带 Study 上下文的 System Prompt。

        Args:
            ctx: _get_study_context 返回的上下文 dict。

        Returns:
            完整的 system prompt 文本。
        """
        return build_system_prompt(ctx)

    @staticmethod
    def _parse_lesions(
        lesions_json: Optional[Any],
    ) -> List[Dict[str, Any]]:
        """解析病变 JSON 为统一格式的列表。

        Args:
            lesions_json: Diagnosis.lesions_json 字段值。

        Returns:
            病灶列表, 每项包含 id, view, type, birads, description, confidence。
        """
        if not lesions_json:
            return []

        if isinstance(lesions_json, list):
            result: List[Dict[str, Any]] = []
            for lesion in lesions_json:
                if isinstance(lesion, dict):
                    result.append({
                        "id": lesion.get("id", ""),
                        "view": lesion.get("view", ""),
                        "type": lesion.get("type", ""),
                        "birads": lesion.get("birads", ""),
                        "description": lesion.get("description", ""),
                        "confidence": lesion.get("confidence", 0),
                    })
            return result

        return []
