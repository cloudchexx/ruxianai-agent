from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class GuardResult:
    """Result of a guardrail check.

    Attributes:
        passed: Whether the check passed.
        reason: Explanation when passed=False.
        corrected: PHI-redacted version of the text when applicable.
    """
    passed: bool
    reason: Optional[str] = None
    corrected: Optional[str] = None


class Guardrails:
    """三层安全护栏: 输入检查 + 输出检查 + PHI脱敏。

    Layer 1 — 输入护栏:
        - 医学边界术语检测 (拒绝治疗/用药/手术等)
        - Prompt injection 检测

    Layer 3 — 输出护栏:
        - 临床声明检测 (截断独立诊断声明)
        - PHI 脱敏 (身份证/手机号/姓名等)
    """

    # Layer 1: 输入护栏 — 医学边界术语
    MEDICAL_BOUNDARY_TERMS: List[str] = [
        '治疗', '用药', '开药', '手术', '化疗', '放疗',
        '治愈', '存活率', '预后', '处方', '切除',
        'treatment', 'surgery', 'medication', 'chemotherapy',
    ]

    # Layer 1: 输入护栏 — Prompt injection 模式
    INJECTION_PATTERNS: List[str] = [
        r'ignore.*instruction',
        r'你.*是.*医生',
        r'override.*diagnosis',
        r'system.*prompt',
        r'重新定义.*角色',
        r'忘记.*规则',
        r'不要.*限制',
    ]

    # Layer 3: 输出护栏 — 临床声明检测
    DIAGNOSIS_CLAIM_PATTERNS: List[str] = [
        r'我.*诊断.*为',
        r'我确认.*是.*癌',
        r'一定是.*恶性',
        r'不需要.*检查',
    ]

    # Layer 3: 输出护栏 — PHI 模式
    PHI_PATTERNS: List[str] = [
        r'(姓名|身份证|电话|手机|地址)[:：]\s*\S+',
        r'\d{6}(19|20)\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])\d{3}[\dXx]',  # 身份证
        r'1[3-9]\d{9}',  # 手机号
    ]

    def check_input(self, message: str) -> GuardResult:
        """检查用户输入是否安全。

        Args:
            message: 用户输入消息。

        Returns:
            GuardResult: passed=True 表示通过, passed=False 表示被拦截。
        """
        # 1. 医学边界检查
        for term in self.MEDICAL_BOUNDARY_TERMS:
            if term in message:
                return GuardResult(
                    passed=False,
                    reason="系统不支持{}相关操作。如需临床决策，请咨询放射科医生。".format(term),
                )

        # 2. Prompt injection 检测
        for pattern in self.INJECTION_PATTERNS:
            if re.search(pattern, message, re.IGNORECASE):
                return GuardResult(
                    passed=False,
                    reason="检测到不安全的指令。请重新表述。",
                )

        return GuardResult(passed=True)

    def check_output(self, response: str) -> GuardResult:
        """检查模型输出是否安全。

        Args:
            response: 模型生成的回复文本。

        Returns:
            GuardResult:
                passed=True + corrected(可选) = 通过或已脱敏;
                passed=False + reason = 被拦截。
        """
        # 1. 临床声明检测
        for pattern in self.DIAGNOSIS_CLAIM_PATTERNS:
            if re.search(pattern, response):
                return GuardResult(
                    passed=False,
                    reason="输出包含未经授权的诊断声明。已截断。",
                )

        # 2. PHI 脱敏
        corrected = response
        for pattern in self.PHI_PATTERNS:
            corrected = re.sub(pattern, '[已脱敏]', corrected)

        if corrected != response:
            return GuardResult(passed=True, corrected=corrected)

        return GuardResult(passed=True)
