from __future__ import annotations

import base64
import io
import json
import logging
from typing import Any, Dict, List, Optional

import numpy as np
from PIL import Image as PILImage, ImageDraw, ImageFont
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.session import AsyncSessionLocal
from backend.llm.kb_search import get_knowledge_base
from backend.models.annotation import Annotation
from backend.models.diagnosis import Diagnosis
from backend.models.image import Image
from backend.models.patient import Patient
from backend.models.report import Report
from backend.models.study import Study
from backend.services.storage import storage

logger = logging.getLogger(__name__)


# ── OpenAI Function Calling 工具 Schema ──────────────────────

TOOL_SEARCH_KB: Dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "search_knowledge_base",
        "description": "搜索乳腺癌钼靶诊断知识库，包括BI-RADS第5版分类标准、中国抗癌协会(CBCS)指南、卫健委诊疗规范、ACR适宜性标准、乳腺报告规范等。当需要查询医学知识、诊断标准、术语定义、报告规范时使用。",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "搜索查询，使用中文医学术语。例如：'BI-RADS 4B 类特征'、'簇状钙化分级标准'、'乳腺密度 ACR c 类描述规范'",
                },
                "source": {
                    "type": "string",
                    "enum": ["all", "birads", "cbcs_guideline", "nhc_guideline", "acr_criteria", "reporting_standard"],
                    "description": "知识源筛选，默认全部",
                    "default": "all",
                },
                "k": {
                    "type": "integer",
                    "description": "返回结果数量，默认5，最大10",
                    "default": 5,
                    "maximum": 10,
                },
            },
            "required": ["query"],
        },
    },
}


TOOL_GET_LESION: Dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "get_lesion_detail",
        "description": "获取单个病灶的完整诊断信息，包括位置、尺寸、形态、BI-RADS分类、CAM激活值、频带特征、距胸壁距离等。当医生询问某个具体病灶时需要调用。",
        "parameters": {
            "type": "object",
            "properties": {
                "lesion_id": {
                    "type": "string",
                    "description": "病灶ID，如 'A1', 'A2', 'C1' 等",
                },
            },
            "required": ["lesion_id"],
        },
    },
}


TOOL_GET_DIAGNOSIS: Dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "get_diagnosis_summary",
        "description": "获取当前检查的整体诊断概要，包括BI-RADS总体评级、恶性概率、双侧对比结果、所有病灶列表。当医生问'这个检查怎么样'或需要全局视角时调用。",
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
}


TOOL_RENDER_ROI: Dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "render_roi",
        "description": "渲染指定病灶区域的图像，可选叠加CAM热力图和标注框。返回渲染图像的URL供医生查看。用于当医生说'让我看看这个区域'时。",
        "parameters": {
            "type": "object",
            "properties": {
                "lesion_id": {
                    "type": "string",
                    "description": "病灶ID，如 'A1'",
                },
                "overlays": {
                    "type": "array",
                    "items": {"type": "string", "enum": ["heatmap", "annotation", "measurement"]},
                    "description": "叠加层类型: heatmap=CAM热力图, annotation=标注框, measurement=尺寸标注",
                    "default": ["heatmap", "annotation"],
                },
                "width": {
                    "type": "integer",
                    "description": "输出图像宽度(px)，默认600",
                    "default": 600,
                },
            },
            "required": ["lesion_id"],
        },
    },
}


TOOL_COMPARE_VIEWS: Dict[str, Any] = {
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
                    "description": "视图A",
                },
                "view_b": {
                    "type": "string",
                    "enum": ["L-CC", "R-CC", "L-MLO", "R-MLO"],
                    "description": "视图B",
                },
                "region": {
                    "type": "string",
                    "description": "对比区域 (lesion_id 或 'auto')。auto 表示自动选择",
                    "default": "auto",
                },
            },
            "required": ["view_a", "view_b"],
        },
    },
}


TOOL_MEASURE: Dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "measure_lesion",
        "description": "测量指定病灶的精确尺寸（mm）和距胸壁距离。返回长径、短径、面积近似值。当医生问'这个多大'或'离胸壁多远'时调用。",
        "parameters": {
            "type": "object",
            "properties": {
                "lesion_id": {
                    "type": "string",
                    "description": "病灶ID，如 'A1'",
                },
            },
            "required": ["lesion_id"],
        },
    },
}


TOOL_GENERATE_REPORT: Dict[str, Any] = {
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
                    "description": "generate_full=生成完整报告, update_section=更新指定章节",
                },
                "section": {
                    "type": "string",
                    "enum": ["findings", "impression", "recommendation", "comparison"],
                    "description": "当 action=update_section 时指定要更新的章节",
                },
                "audience": {
                    "type": "string",
                    "enum": ["radiologist", "breast_surgeon", "patient"],
                    "description": "报告受众，影响语言风格",
                    "default": "radiologist",
                },
            },
            "required": ["action"],
        },
    },
}


TOOL_GET_HISTORY: Dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "get_study_history",
        "description": "获取该患者的既往检查历史，包括历次检查日期、BI-RADS结果、关键发现。用于回答'与上次检查相比有什么变化？'或评估病情演变趋势。",
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
}


# ── ToolRegistry ────────────────────────────────────────────

class ToolRegistry:
    """工具注册中心 — 管理 8 个工具的定义和执行。

    每个工具对应一个 OpenAI function calling schema 和一个异步 handler。
    """

    def __init__(self) -> None:
        self.kb = get_knowledge_base()

        # 工具名 → handler 映射
        self._handlers: Dict[str, Any] = {
            "search_knowledge_base": self._search_knowledge_base,
            "get_lesion_detail": self._get_lesion_detail,
            "get_diagnosis_summary": self._get_diagnosis_summary,
            "render_roi": self._render_roi,
            "compare_views": self._compare_views,
            "measure_lesion": self._measure_lesion,
            "generate_report": self._generate_report,
            "get_study_history": self._get_study_history,
        }

        # 工具 schema 列表 (传递给 LLM)
        self._schemas: List[Dict[str, Any]] = [
            TOOL_SEARCH_KB,
            TOOL_GET_LESION,
            TOOL_GET_DIAGNOSIS,
            TOOL_RENDER_ROI,
            TOOL_COMPARE_VIEWS,
            TOOL_MEASURE,
            TOOL_GENERATE_REPORT,
            TOOL_GET_HISTORY,
        ]

    @property
    def schemas(self) -> List[Dict[str, Any]]:
        """返回所有工具的 OpenAI function calling schema。"""
        return self._schemas

    async def execute(self, name: str, args: Dict[str, Any]) -> Any:
        """执行指定工具。

        Args:
            name: 工具名称。
            args: 参数字典 (包含 study_id 等上下文)。

        Returns:
            工具执行结果 (dict 或 str)。
        """
        handler = self._handlers.get(name)
        if handler is None:
            return {"error": "未知工具: {}".format(name)}
        try:
            return await handler(**args)
        except Exception as e:
            logger.error("Tool {} failed: {}".format(name, str(e)))
            return {"error": "工具执行失败: {}".format(str(e))}

    # ── 工具 Handler 实现 ──────────────────────────────────

    async def _search_knowledge_base(
        self,
        query: str,
        source: str = "all",
        k: int = 5,
        study_id: Optional[str] = None,
        **kwargs: Any,
    ) -> str:
        """搜索知识库。

        Args:
            query: 搜索关键词。
            source: 知识源筛选。
            k: 返回条数。
            study_id: (自动注入) 当前 study 上下文。

        Returns:
            格式化的检索结果文本。
        """
        chunks = await self.kb.search(query=query, source=source, k=min(k, 10))
        return self.kb.format_for_llm(chunks)

    async def _get_lesion_detail(
        self,
        lesion_id: str,
        study_id: Optional[str] = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """获取单个病灶的详细信息。

        优先从 ``Diagnosis.lesions_json`` 按 ``lesion_id`` 直接匹配，
        回退到查询 Annotation 表。

        Args:
            lesion_id: 病灶标识 (如 'A1')。
            study_id: (自动注入) 当前 study 上下文。

        Returns:
            病灶详情 dict, 包含位置、形态、BI-RADS、CAM 等信息。
        """
        if not study_id:
            return {"error": "缺少 study_id"}

        async with AsyncSessionLocal() as db:
            # ── 优先从 lesions_json 按 ID 精确匹配 ────────────────
            diag_stmt = select(Diagnosis).where(Diagnosis.study_id == study_id)
            diag_result = await db.execute(diag_stmt)
            diagnosis = diag_result.scalar_one_or_none()

            if diagnosis and diagnosis.lesions_json:
                raw_lesions = diagnosis.lesions_json
                if isinstance(raw_lesions, list):
                    for lesion in raw_lesions:
                        if lesion.get("id") == lesion_id:
                            return self._format_lesion(lesion)
                elif isinstance(raw_lesions, dict):
                    # Some pipelines store lesions as a dict keyed by lesion_id
                    lesion = raw_lesions.get(lesion_id)
                    if lesion:
                        return self._format_lesion(lesion)

            # ── 回退：从 Annotation 表中查找 ───────────────────────
            stmt = select(Annotation).where(
                Annotation.study_id == study_id,
                Annotation.finding_type.isnot(None),
            )
            result = await db.execute(stmt)
            annotations = result.scalars().all()

            target = None
            for ann in annotations:
                desc = ann.description or ""
                # Check annotation ID directly
                if ann.id == lesion_id:
                    target = ann
                    break
                # Check description for lesion_id
                if lesion_id in desc:
                    target = ann
                    break

            if target is None:
                return {"error": "未找到病灶: {}".format(lesion_id)}

            # Resolve view from the associated Image record
            resolved_view: Optional[str] = None
            if target.image_id:
                img_stmt = select(Image).where(Image.id == target.image_id)
                img_result = await db.execute(img_stmt)
                img = img_result.scalar_one_or_none()
                if img:
                    resolved_view = img.view
            lesion_data: Dict[str, Any] = {
                "id": lesion_id,
                "view": resolved_view,
                "type": target.finding_type,
                "birads": target.birads,
                "suspicion_level": target.suspicion_level,
                "confidence": target.ai_confidence,
                "coordinates": target.coordinates,
                "geometry_type": target.geometry_type,
                "description": target.description,
                "status": target.status,
            }
            return {"lesion": lesion_data}

    async def _get_diagnosis_summary(
        self,
        study_id: Optional[str] = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """获取当前检查的整体诊断概要。

        Args:
            study_id: (自动注入) 当前 study 上下文。

        Returns:
            诊断概要 dict。
        """
        if not study_id:
            return {"error": "缺少 study_id"}

        async with AsyncSessionLocal() as db:
            # 查询 study
            study_stmt = select(Study).where(Study.id == study_id)
            study_result = await db.execute(study_stmt)
            study = study_result.scalar_one_or_none()
            if study is None:
                return {"error": "未找到检查记录"}

            # 查询患者
            patient = None
            if study.patient_id:
                patient_stmt = select(Patient).where(Patient.id == study.patient_id)
                patient_result = await db.execute(patient_stmt)
                patient = patient_result.scalar_one_or_none()

            # 查询诊断
            diag_stmt = select(Diagnosis).where(Diagnosis.study_id == study_id)
            diag_result = await db.execute(diag_stmt)
            diagnosis = diag_result.scalar_one_or_none()

            # 查询病灶 (annotations)
            ann_stmt = select(Annotation).where(Annotation.study_id == study_id)
            ann_result = await db.execute(ann_stmt)
            annotations = ann_result.scalars().all()

            summary: Dict[str, Any] = {
                "study_id": study_id,
                "status": study.status,
                "patient_code": patient.patient_code if patient else None,
                "study_date": str(study.study_date) if study.study_date else None,
                "birads_overall": study.birads_overall,
                "malignancy_score": study.malignancy_score,
                "stage1_risk": study.stage1_risk,
            }

            if diagnosis:
                summary["diagnosis"] = {
                    "model_version": diagnosis.model_version,
                    "status": diagnosis.status,
                    "stage1_risk": diagnosis.stage1_risk,
                    "stage1_confidence": diagnosis.stage1_confidence,
                    "malignancy_score": diagnosis.malignancy_score,
                    "birads_overall": diagnosis.birads_overall,
                    "fusion_prob": diagnosis.fusion_prob,
                    "lesions_json": diagnosis.lesions_json,
                    "contralateral_comparison": diagnosis.contralateral_comparison,
                }

            ai_annotations = [
                {
                    "id": ann.id,
                    "finding_type": ann.finding_type,
                    "birads": ann.birads,
                    "suspicion_level": ann.suspicion_level,
                    "confidence": ann.ai_confidence,
                    "description": ann.description,
                }
                for ann in annotations
                if ann.created_by == "AI"
            ]
            summary["ai_annotations"] = ai_annotations

            return summary

    async def _render_roi(
        self,
        lesion_id: str,
        overlays: Optional[List[str]] = None,
        width: int = 600,
        study_id: Optional[str] = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """渲染病灶 ROI 图像 — 实际裁剪、叠加 CAM 热力图、绘制标注框。

        从对象存储加载原始图像和 CAM 热力图，在病灶周围裁剪带 padding
        的 ROI，叠加热力图和标注框，返回 URL + base64 内嵌图像。

        Args:
            lesion_id: 病灶 ID。
            overlays: 叠加层类型列表 (heatmap, annotation, measurement)。
            width: 输出宽度。
            study_id: (自动注入) 当前 study 上下文。

        Returns:
            ROI 渲染结果, 包含 base64 图像和 URL。
        """
        if overlays is None:
            overlays = ["heatmap", "annotation"]
        if not study_id:
            return {"error": "缺少 study_id"}

        annotation_box = None
        padding = 50  # px padding around bbox for context

        async with AsyncSessionLocal() as db:
            # ── Resolve lesion from diagnosis.lesions_json ─────
            diag_stmt = select(Diagnosis).where(Diagnosis.study_id == study_id)
            diag_result = await db.execute(diag_stmt)
            diagnosis = diag_result.scalar_one_or_none()
            if not diagnosis:
                return {"error": "未找到诊断记录"}

            lesion_data = None
            view: Optional[str] = None
            if isinstance(diagnosis.lesions_json, list):
                for lesion in diagnosis.lesions_json:
                    if lesion.get("id") == lesion_id:
                        lesion_data = lesion
                        view = lesion.get("view")
                        break
            elif isinstance(diagnosis.lesions_json, dict):
                lesion_data = diagnosis.lesions_json.get(lesion_id)
                if lesion_data:
                    view = lesion_data.get("view")

            if not lesion_data or not view:
                return {"error": "病灶 {} 的定位数据未找到".format(lesion_id)}

            bbox = lesion_data.get("bbox", {})
            if not bbox:
                return {"error": "病灶 {} 缺少 bbox 坐标".format(lesion_id)}

            # bbox can be dict {"x":..., "y":..., "width":..., "height":...}
            # or tuple (x, y, w, h)
            if isinstance(bbox, (list, tuple)) and len(bbox) >= 4:
                bx, by, bw, bh = int(bbox[0]), int(bbox[1]), int(bbox[2]), int(bbox[3])
            else:
                bx = int(bbox.get("x", 0))
                by = int(bbox.get("y", 0))
                bw = int(bbox.get("width", bbox.get("w", 64)))
                bh = int(bbox.get("height", bbox.get("h", 64)))

            annotation_box = (bx, by, bx + bw, by + bh)

            # ── Find the Image record for this view ──────────────
            img_stmt = select(Image).where(
                Image.study_id == study_id,
                Image.view == view,
            )
            img_result = await db.execute(img_stmt)
            image_record = img_result.scalar_one_or_none()
            if not image_record:
                return {"error": "视图 {} 的图像记录未找到".format(view)}

            # ── Load original image from storage ────────────────
            try:
                img_data = await storage.download(image_record.storage_path)
            except Exception as exc:
                return {"error": "加载原始图像失败: {}".format(str(exc))}

            from backend.utils.image_utils import bytes_to_pil
            pil_img = bytes_to_pil(img_data, image_record.original_filename or "")
            # Convert grayscale to RGB for compositing
            if pil_img.mode != "RGB":
                pil_img = pil_img.convert("RGB")

            img_w, img_h = pil_img.size

            # ── Compute crop region with padding ────────────────
            crop_x1 = max(0, bx - padding)
            crop_y1 = max(0, by - padding)
            crop_x2 = min(img_w, bx + bw + padding)
            crop_y2 = min(img_h, by + bh + padding)

            # ── Convert to RGBA for compositing ─────────────────
            roi_rgba = pil_img.crop((crop_x1, crop_y1, crop_x2, crop_y2)).convert("RGBA")
            overlay_img = PILImage.new("RGBA", roi_rgba.size, (0, 0, 0, 0))
            draw = ImageDraw.Draw(overlay_img)

            # Adjust drawing coordinates relative to crop origin
            ox, oy = crop_x1, crop_y1
            rel_box = (bx - ox, by - oy, bx + bw - ox, by + bh - oy)

            # ── Overlay: CAM heatmap ───────────────────────────
            if "heatmap" in overlays:
                try:
                    cam_key = "heatmaps/{}/{}_{}.png".format(study_id, view, "cam")
                    cam_data = await storage.download(cam_key)
                    heatmap = PILImage.open(io.BytesIO(cam_data)).convert("RGBA")

                    # Resize heatmap to match original image
                    if heatmap.size != (img_w, img_h):
                        heatmap = heatmap.resize((img_w, img_h), PILImage.Resampling.LANCZOS)

                    # Crop to same ROI
                    heatmap_roi = heatmap.crop((crop_x1, crop_y1, crop_x2, crop_y2))

                    # Apply breast mask if available
                    try:
                        mask_key = "masks/{}/{}_{}.png".format(study_id, view, "mask")
                        mask_data = await storage.download(mask_key)
                        mask_img = PILImage.open(io.BytesIO(mask_data)).convert("L")
                        if mask_img.size != (img_w, img_h):
                            mask_img = mask_img.resize((img_w, img_h), PILImage.Resampling.LANCZOS)
                        mask_roi = mask_img.crop((crop_x1, crop_y1, crop_x2, crop_y2))
                        mask_arr = np.array(mask_roi) > 128
                        r, g, b, a = heatmap_roi.split()
                        a_arr = np.array(a).astype(float)
                        a_arr[~mask_arr] = 0
                        masked_a = PILImage.fromarray(a_arr.astype(np.uint8))
                        heatmap_roi = PILImage.merge("RGBA", (r, g, b, masked_a))
                    except Exception:
                        pass  # mask not available, use heatmap as-is

                    # Composite heatmap onto ROI
                    roi_rgba = PILImage.alpha_composite(roi_rgba, heatmap_roi)
                except Exception as exc:
                    logger.debug("CAM heatmap not available for %s/%s: %s", study_id, view, exc)

            # ── Overlay: annotation box ────────────────────────
            if "annotation" in overlays:
                suspicion = lesion_data.get("suspicion", "")
                border_color_map = {
                    "low": (0, 160, 60),
                    "moderate": (220, 160, 0),
                    "high": (220, 40, 40),
                }
                fill_color_map = {
                    "low": (0, 200, 80, 60),
                    "moderate": (255, 200, 0, 60),
                    "high": (255, 60, 60, 80),
                }
                border = border_color_map.get(suspicion, (60, 100, 220))
                fill = fill_color_map.get(suspicion, (60, 120, 255, 50))

                draw.rectangle(rel_box, fill=fill, outline=border, width=3)

                # Label
                birads_label = lesion_data.get("birads", "")
                conf = lesion_data.get("confidence", 0)
                label = "BI-RADS {}".format(birads_label) if birads_label else ""
                if conf:
                    label += " ({:.0%})".format(conf)
                # Add finding type
                lesion_type = lesion_data.get("type", "")
                if lesion_type:
                    label = "{} | {}".format(lesion_type, label) if label else lesion_type

                try:
                    font = ImageFont.truetype("arial.ttf", 14)
                except Exception:
                    font = ImageFont.load_default()

                text_x = rel_box[0] + 4
                text_y = max(rel_box[1] - 18, 0)
                if label:
                    draw.text((text_x, text_y), label, fill=border, font=font)

            # ── Overlay: measurement ───────────────────────────
            if "measurement" in overlays:
                # Draw dimension lines
                mid_y = (rel_box[1] + rel_box[3]) // 2
                mid_x = (rel_box[0] + rel_box[2]) // 2

                # Horizontal dimension line (width)
                draw.line([(rel_box[0], mid_y), (rel_box[2], mid_y)],
                          fill=(255, 255, 0), width=2)
                draw.line([(rel_box[0], mid_y - 4), (rel_box[0], mid_y + 4)],
                          fill=(255, 255, 0), width=2)
                draw.line([(rel_box[2], mid_y - 4), (rel_box[2], mid_y + 4)],
                          fill=(255, 255, 0), width=2)

                # Vertical dimension line (height)
                draw.line([(mid_x, rel_box[1]), (mid_x, rel_box[3])],
                          fill=(255, 255, 0), width=2)
                draw.line([(mid_x - 4, rel_box[1]), (mid_x + 4, rel_box[1])],
                          fill=(255, 255, 0), width=2)
                draw.line([(mid_x - 4, rel_box[3]), (mid_x + 4, rel_box[3])],
                          fill=(255, 255, 0), width=2)

                # Dimension labels
                dim_label = "{:.0f}px × {:.0f}px".format(bw, bh)
                if image_record.pixel_spacing_mm:
                    px_mm = image_record.pixel_spacing_mm
                    w_mm = bw * px_mm
                    h_mm = bh * px_mm
                    dim_label += " ({:.1f}mm × {:.1f}mm)".format(w_mm, h_mm)
                draw.text((mid_x - 30, mid_y + 4), dim_label, fill=(255, 255, 0), font=font)

            # ── Composite final image ──────────────────────────
            result = PILImage.alpha_composite(roi_rgba, overlay_img).convert("RGB")

            # ── Resize to desired output width ──────────────────
            if width and width > 0:
                aspect = result.height / result.width
                new_h = int(width * aspect)
                result = result.resize((width, new_h), PILImage.Resampling.LANCZOS)

            # ── Encode as base64 JPEG ───────────────────────────
            buf = io.BytesIO()
            result.save(buf, format="JPEG", quality=90)
            buf.seek(0)
            b64_data = base64.b64encode(buf.getvalue()).decode("ascii")
            data_uri = "data:image/jpeg;base64,{}".format(b64_data)

            # ── Also return a URL-based reference ──────────────
            overlay_param = ",".join(overlays)
            image_url = "/api/v1/images/render/{}?roi={}&overlays={}&width={}".format(
                study_id, lesion_id, overlay_param, width,
            )

        return {
            "lesion_id": lesion_id,
            "view": view,
            "image_url": image_url,
            "image_base64": data_uri,
            "bbox_pixels": {"x": bx, "y": by, "width": bw, "height": bh},
            "overlays": overlays,
            "width": width,
            "message": "已渲染 {} 区域的 ROI 图像（padding={}px），包含 {} 叠加层。".format(
                lesion_id, padding, ", ".join(overlays),
            ),
        }

    async def _compare_views(
        self,
        view_a: str,
        view_b: str,
        region: str = "auto",
        study_id: Optional[str] = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """对比不同视图的对应区域 — 包含 SSIM 评分解释和详细文本分析。

        Args:
            view_a: 视图 A (如 'L-MLO')。
            view_b: 视图 B (如 'R-MLO')。
            region: 对比区域 (lesion_id 或 'auto')。
            study_id: (自动注入) 当前 study 上下文。

        Returns:
            对比结果, 包含不对称性分析文本和对比图像 URL。
        """
        if not study_id:
            return {"error": "缺少 study_id"}

        async with AsyncSessionLocal() as db:
            # 获取诊断数据中的双侧对比结果
            diag_stmt = select(Diagnosis).where(Diagnosis.study_id == study_id)
            diag_result = await db.execute(diag_stmt)
            diagnosis = diag_result.scalar_one_or_none()

            comparison_data: Dict[str, Any] = {}
            if diagnosis and diagnosis.contralateral_comparison:
                comparison_data = diagnosis.contralateral_comparison

            # ── SSIM 评分解释 ───────────────────────────────────
            asymmetry_score = comparison_data.get("asymmetry_score", None)
            if asymmetry_score is not None:
                asymmetry_score = float(asymmetry_score)

            ssim_interpretation: Optional[str] = None
            if asymmetry_score is not None:
                # SSIM: 1.0 = identical, lower = more asymmetric
                if asymmetry_score >= 0.95:
                    ssim_interpretation = "对称良好（SSIM ≥ 0.95），双侧乳腺组织密度和结构高度一致。"
                elif asymmetry_score >= 0.85:
                    ssim_interpretation = "基本对称（SSIM 0.85-0.95），存在轻微不对称但无临床意义。"
                elif asymmetry_score >= 0.70:
                    ssim_interpretation = "轻度不对称（SSIM 0.70-0.85），建议结合其他影像学特征综合评估。"
                else:
                    ssim_interpretation = "明显不对称（SSIM < 0.70），需警惕致密型不对称或占位性病变。"
                ssim_interpretation += " 不对称性评分: {:.3f}".format(asymmetry_score)

            # ── 对比区域描述 ────────────────────────────────────
            if region and region != "auto":
                region_desc = "指定病灶 {} 区域对比".format(region)
            else:
                # Determine if it's a contralateral or ipsilateral comparison
                sides_a = view_a.split("-")[0] if "-" in view_a else ""
                sides_b = view_b.split("-")[0] if "-" in view_b else ""
                proj_a = view_a.split("-")[1] if "-" in view_a else ""
                proj_b = view_b.split("-")[1] if "-" in view_b else ""

                if sides_a and sides_b and sides_a != sides_b:
                    region_desc = "双侧 {} 位对比（{} vs {}）".format(proj_a or "同体位", sides_a, sides_b)
                else:
                    region_desc = "{} vs {} 同侧不同体位对比".format(view_a, view_b)

            # ── 构建详细分析文本 ────────────────────────────────
            analysis_parts: List[str] = []
            if ssim_interpretation:
                analysis_parts.append(ssim_interpretation)

            findings_text = comparison_data.get("findings", "")
            if findings_text:
                analysis_parts.append("对比发现: {}".format(findings_text))

            # Add any additional comparison fields
            for key, val in comparison_data.items():
                if key not in ("asymmetry_score", "findings") and val is not None:
                    analysis_parts.append("{}: {}".format(key, str(val)))

            if not analysis_parts:
                analysis_parts.append("当前诊断数据中未包含 {} vs {} 的详细对比信息。请参考单视图分析结果。".format(
                    view_a, view_b,
                ))

            analysis_text = "\n".join(analysis_parts)

            image_url = "/api/v1/images/compare/{}/{}?study_id={}&region={}".format(
                view_a, view_b, study_id, region,
            )

            return {
                "view_a": view_a,
                "view_b": view_b,
                "region": region,
                "image_url": image_url,
                "comparison_data": comparison_data,
                "ssim_score": asymmetry_score,
                "ssim_interpretation": ssim_interpretation,
                "analysis": analysis_text,
                "message": "已完成 {} 的对比分析。{}".format(
                    region_desc,
                    ssim_interpretation or "",
                ),
            }

    async def _measure_lesion(
        self,
        lesion_id: str,
        study_id: Optional[str] = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """测量病灶尺寸 — 从 bbox 提取像素尺寸并转换为 mm。

        使用存储的 ``pixel_spacing_mm``（DICOM 标签）进行像素→mm 转换。
        若无 DICOM 元数据，使用标准乳腺摄影默认值 0.07mm/pixel。

        Args:
            lesion_id: 病灶 ID。
            study_id: (自动注入) 当前 study 上下文。

        Returns:
            测量结果, 包含尺寸、面积、距胸壁距离。
        """
        if not study_id:
            return {"error": "缺少 study_id"}

        DEFAULT_PIXEL_SPACING_MM = 0.07  # standard mammography pixel size
        pixel_spacing_mm = DEFAULT_PIXEL_SPACING_MM
        spacing_source = "default (0.07mm/px)"

        async with AsyncSessionLocal() as db:
            # ── Get diagnosis data ──────────────────────────────
            diag_stmt = select(Diagnosis).where(Diagnosis.study_id == study_id)
            diag_result = await db.execute(diag_stmt)
            diagnosis = diag_result.scalar_one_or_none()

            if not diagnosis:
                return {"error": "未找到诊断记录"}

            lesion_data = None
            view: Optional[str] = None
            if isinstance(diagnosis.lesions_json, list):
                for lesion in diagnosis.lesions_json:
                    if lesion.get("id") == lesion_id:
                        lesion_data = lesion
                        view = lesion.get("view")
                        break
            elif isinstance(diagnosis.lesions_json, dict):
                lesion_data = diagnosis.lesions_json.get(lesion_id)
                if lesion_data:
                    view = lesion_data.get("view")

            if not lesion_data:
                return {
                    "lesion_id": lesion_id,
                    "error": "未在诊断数据中找到该病灶",
                    "message": "该病灶暂无自动测量数据。请使用标注工具手动测量。",
                }

            # ── Extract bbox coordinates ─────────────────────────
            bbox = lesion_data.get("bbox", {})
            if not bbox:
                return {
                    "lesion_id": lesion_id,
                    "error": "该病灶缺少 bbox 坐标数据",
                    "message": "无法进行自动测量，请使用标注工具手动标注重测。",
                }

            if isinstance(bbox, (list, tuple)) and len(bbox) >= 4:
                width_px = float(bbox[2])
                height_px = float(bbox[3])
            else:
                width_px = float(bbox.get("width", bbox.get("w", 0)))
                height_px = float(bbox.get("height", bbox.get("h", 0)))

            if width_px <= 0 or height_px <= 0:
                return {
                    "lesion_id": lesion_id,
                    "error": "病灶尺寸数据不完整",
                    "message": "请使用标注工具手动绘制边界框后重试。",
                }

            # ── Get pixel spacing from associated Image ─────────
            if view:
                img_stmt = select(Image).where(
                    Image.study_id == study_id,
                    Image.view == view,
                )
                img_result = await db.execute(img_stmt)
                image_record = img_result.scalar_one_or_none()
                if image_record and image_record.pixel_spacing_mm:
                    pixel_spacing_mm = float(image_record.pixel_spacing_mm)
                    spacing_source = "DICOM tag"

            # ── Compute measurements ─────────────────────────────
            long_axis_mm = max(width_px, height_px) * pixel_spacing_mm
            short_axis_mm = min(width_px, height_px) * pixel_spacing_mm
            area_mm2 = width_px * height_px * pixel_spacing_mm * pixel_spacing_mm

            # ── Chest wall distance ──────────────────────────────
            distance_to_chest_wall_mm = lesion_data.get("distance_to_chest_wall_mm")
            chest_wall_explanation: Optional[str] = None
            if distance_to_chest_wall_mm is None:
                # Try to compute from bbox y-position (approximate: y=0 is chest wall in MLO)
                if view and "MLO" in view and isinstance(bbox, dict):
                    bx = int(bbox.get("x", 0))
                    by = int(bbox.get("y", 0))
                    if by > 0:
                        distance_to_chest_wall_mm = round(by * pixel_spacing_mm, 1)
                        chest_wall_explanation = (
                            "由 bbox 上缘与图像顶端的距离估算（基于 {} 像素间距）。"
                            "精确距胸壁距离需在完整 DICOM 数据中根据胸壁轮廓计算。"
                        ).format(spacing_source)
                else:
                    chest_wall_explanation = (
                        "无法计算距胸壁距离：需要 MLO 视图和胸壁轮廓数据。"
                        "请参考原始 DICOM 图像或手动测量。"
                    )

            result: Dict[str, Any] = {
                "lesion_id": lesion_id,
                "view": view,
                "size_pixels": {
                    "width": round(width_px, 1),
                    "height": round(height_px, 1),
                },
                "long_axis_mm": round(long_axis_mm, 1),
                "short_axis_mm": round(short_axis_mm, 1),
                "area_mm2": round(area_mm2, 1),
                "distance_to_chest_wall_mm": (
                    round(distance_to_chest_wall_mm, 1)
                    if distance_to_chest_wall_mm is not None
                    else None
                ),
                "pixel_spacing_mm": pixel_spacing_mm,
                "spacing_source": spacing_source,
            }

            if chest_wall_explanation:
                result["chest_wall_note"] = chest_wall_explanation
            else:
                result["chest_wall_note"] = "距胸壁距离直接来自模型输出。"

            result["measurement_source"] = (
                "AI model with pixel spacing calibration"
                if spacing_source == "DICOM tag"
                else "AI model (default pixel spacing)"
            )

            # Include any existing model-provided measurements
            model_long = lesion_data.get("long_axis_mm")
            model_short = lesion_data.get("short_axis_mm")
            if model_long is not None or model_short is not None:
                result["model_estimate_mm"] = {
                    "long_axis_mm": model_long,
                    "short_axis_mm": model_short,
                }
                result["note"] = (
                    "AI 模型输出的测量值与基于 bbox 像素的计算值可能存在差异。"
                    "建议以 DICOM 校准测量为准。"
                )
            else:
                result["note"] = "测量值基于病灶边界框像素尺寸和像素间距计算。"

            return result

    async def _generate_report(
        self,
        action: str,
        audience: str = "radiologist",
        section: Optional[str] = None,
        study_id: Optional[str] = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """生成或更新 BI-RADS 结构化报告 — 从诊断数据构建完整 Markdown 报告并存入数据库。

        报告包含以下章节:
        1. 检查信息 (study info)
        2. 乳腺成分 (breast composition)
        3. 重要发现 (key findings)
        4. BI-RADS 评估
        5. 处理建议 (recommendations)

        Args:
            action: generate_full 或 update_section。
            audience: 报告受众 (影响语言风格)。
            section: 更新章节 (仅 update_section)。
            study_id: (自动注入) 当前 study 上下文。

        Returns:
            报告操作结果，包含完整报告 Markdown 内容。
        """
        if not study_id:
            return {"error": "缺少 study_id"}

        async with AsyncSessionLocal() as db:
            # ── 加载相关数据 ────────────────────────────────────
            study_stmt = select(Study).where(Study.id == study_id)
            study_result = await db.execute(study_stmt)
            study = study_result.scalar_one_or_none()
            if not study:
                return {"error": "未找到检查记录"}

            patient = None
            if study.patient_id:
                patient_stmt = select(Patient).where(Patient.id == study.patient_id)
                patient_result = await db.execute(patient_stmt)
                patient = patient_result.scalar_one_or_none()

            diag_stmt = select(Diagnosis).where(Diagnosis.study_id == study_id)
            diag_result = await db.execute(diag_stmt)
            diagnosis = diag_result.scalar_one_or_none()

            report_stmt = select(Report).where(Report.study_id == study_id)
            report_result = await db.execute(report_stmt)
            existing_report = report_result.scalar_one_or_none()

            # ── 构建报告内容 ────────────────────────────────────

            # 1. 检查信息
            study_date_str = str(study.study_date) if study.study_date else "未知"
            patient_code = patient.patient_code if patient else "未知"
            patient_age = str(patient.age) if patient and patient.age else "未知"
            breast_density = patient.breast_density if patient and patient.breast_density else "未知"
            density_map = {
                "a": "a类 — 脂肪型",
                "b": "b类 — 散在纤维腺体型",
                "c": "c类 — 不均匀致密型",
                "d": "d类 — 极度致密型",
            }
            density_label = density_map.get(breast_density, breast_density)

            report_sections: Dict[str, str] = {}

            if action == "generate_full" or (action == "update_section" and section == "comparison"):
                # Section is not used standalone for study_info in update mode
                pass

            # ── 根据受众调整语言风格 ────────────────────────────
            is_patient_audience = audience == "patient"
            is_surgeon_audience = audience == "breast_surgeon"

            report_sections["检查信息"] = (
                "| 项目 | 内容 |\n"
                "|------|------|\n"
                "| 患者编号 | {} |\n"
                "| 年龄 | {}岁 |\n"
                "| 检查日期 | {} |\n"
                "| 检查方法 | 双侧乳腺钼靶摄影 (Mediolateral Oblique/ Craniocaudal) |\n"
                "| 乳腺成分 (ACR) | {} |\n"
            ).format(patient_code, patient_age, study_date_str, density_label)

            # 2. 乳腺成分 (展开描述)
            density_description = ""
            if breast_density == "a":
                density_description = "乳腺组织主要为脂肪组织，纤维腺体组织少于25%。病变检出敏感性高。"
            elif breast_density == "b":
                density_description = "散在的纤维腺体组织占25-50%。病变检出敏感性中等。"
            elif breast_density == "c":
                density_description = "不均匀致密，纤维腺体组织占51-75%。可能掩盖小病灶。"
            elif breast_density == "d":
                density_description = "极度致密，纤维腺体组织超过75%。病变检出敏感性显著降低。"
            else:
                density_description = "未提供详细的乳腺密度评估。"
            if is_patient_audience:
                density_description = "乳腺组织密度情况的详细说明。"

            report_sections["乳腺成分"] = density_description

            # 3. 重要发现
            findings_lines: List[str] = []

            # Stage 1 screening result
            if diagnosis and diagnosis.stage1_risk:
                risk = diagnosis.stage1_risk
                risk_labels = {"normal": "正常", "suspicious": "可疑", "urgent": "紧急"}
                risk_label = risk_labels.get(risk, risk)
                findings_lines.append("- **Stage 1 筛查结果**: {} (置信度: {:.1%})".format(
                    risk_label, diagnosis.stage1_confidence or 0,
                ))

            # Lesions
            lesions_raw = diagnosis.lesions_json if diagnosis else None
            lesions_list: List[Dict[str, Any]] = []
            if isinstance(lesions_raw, list):
                lesions_list = lesions_raw
            elif isinstance(lesions_raw, dict):
                lesions_list = list(lesions_raw.values())

            if lesions_list:
                findings_lines.append("\n- **AI 检测病灶**:\n")
                for lesion in lesions_list:
                    lid = lesion.get("id", "?")
                    lview = lesion.get("view", "?")
                    ltype = lesion.get("type", "?")
                    lbirads = lesion.get("birads", "?")
                    lsuspicion = lesion.get("suspicion", "?")
                    lconf = lesion.get("confidence", 0)
                    suspicion_map = {
                        "low": "低度可疑", "moderate": "中度可疑", "high": "高度可疑",
                    }
                    suspicion_label = suspicion_map.get(lsuspicion, lsuspicion)
                    findings_lines.append(
                        "  - 病灶 {} ({}): {}，BI-RADS {}，{} (置信度 {:.0%})".format(
                            lid, lview, ltype, lbirads, suspicion_label, lconf,
                        )
                    )

                    # Add measurement info
                    bbox = lesion.get("bbox", {})
                    if bbox:
                        if isinstance(bbox, dict):
                            bw = bbox.get("width", bbox.get("w", 0))
                            bh = bbox.get("height", bbox.get("h", 0))
                        else:
                            bw = bbox[2] if len(bbox) > 2 else 0
                            bh = bbox[3] if len(bbox) > 3 else 0
                        if bw and bh:
                            findings_lines.append(
                                "    - 大小: {}×{} px".format(int(bw), int(bh))
                            )

                    # Asymmetry
                    asym = lesion.get("asymmetry_score")
                    if asym is not None:
                        findings_lines.append(
                            "    - 不对称性评分: {:.3f}".format(float(asym))
                        )
            else:
                findings_lines.append("\n- AI 未检测到明确病灶。")

            # Contralateral comparison
            comparison = diagnosis.contralateral_comparison if diagnosis else None
            if comparison:
                asym_score = comparison.get("asymmetry_score")
                if asym_score is not None:
                    if float(asym_score) < 0.85:
                        findings_lines.append(
                            "\n- **双侧对比**: 存在不对称性 (评分 {:.3f})。".format(float(asym_score))
                        )
                    else:
                        findings_lines.append(
                            "\n- **双侧对比**: 对称良好 (评分 {:.3f})。".format(float(asym_score))
                        )

                findings_text = comparison.get("findings", "")
                if findings_text:
                    findings_lines.append("  - {}".format(findings_text))

            if is_patient_audience:
                # Simplify for patients
                findings_simple = "本次检查未见明确异常。" if not lesions_list else "本次检查发现需要关注的区域。"
                report_sections["重要发现"] = findings_simple + "\n" + "\n".join(findings_lines)
            else:
                report_sections["重要发现"] = "\n".join(findings_lines) if findings_lines else "未见明确异常。"

            # 4. BI-RADS 评估
            birads_overall = study.birads_overall or (diagnosis.birads_overall if diagnosis else None)
            malignancy_score = study.malignancy_score or (diagnosis.malignancy_score if diagnosis else None)

            birads_descriptions = {
                "0": "评估不完整 — 需进一步影像学检查",
                "1": "阴性 — 未见异常",
                "2": "良性发现",
                "3": "可能良性 — 建议短期随访 (6个月)",
                "4a": "低度可疑恶性 — 建议活检 (恶性可能性 2-10%)",
                "4b": "中度可疑恶性 — 建议活检 (恶性可能性 10-50%)",
                "4c": "高度可疑恶性 — 建议活检 (恶性可能性 50-95%)",
                "5": "高度提示恶性 — 建议活检 (恶性可能性 ≥95%)",
            }
            birads_desc = birads_descriptions.get(birads_overall or "", "")
            if is_patient_audience:
                # Patient-friendly version
                birads_patient = {
                    "0": "需要进一步检查才能做出判断。",
                    "1": "检查结果正常，没有发现异常。",
                    "2": "发现良性改变（非癌性），无需担忧。",
                    "3": "发现可能良性的改变，建议短期复查以确保稳定。",
                    "4a": "发现低度可疑的征象，建议活检以明确诊断。",
                    "4b": "发现中度可疑的征象，建议活检以明确诊断。",
                    "4c": "发现高度可疑的征象，建议活检以明确诊断。",
                    "5": "发现高度提示恶性的征象，强烈建议活检。",
                }
                birads_desc = birads_patient.get(birads_overall or "", "")

            birads_section = "**BI-RADS {}**: {}".format(birads_overall or "未评估", birads_desc)
            if malignancy_score is not None:
                malignancy_pct = malignancy_score * 100
                if is_surgeon_audience:
                    birads_section += "\n\n- **恶性概率**: {:.1f}% (融合评分 {:.4f})".format(
                        malignancy_pct, malignancy_score,
                    )
                elif is_patient_audience:
                    birads_section += "\n\n- 评估依据为AI辅助分析结果。"
                else:
                    birads_section += "\n\n- **恶性概率**: {:.1f}%".format(malignancy_pct)

            if diagnosis:
                if diagnosis.fusion_prob is not None:
                    birads_section += "\n- **融合概率**: {:.3f}".format(diagnosis.fusion_prob)
                if diagnosis.cam_prob is not None:
                    birads_section += "\n- **CAM概率**: {:.3f}".format(diagnosis.cam_prob)

            report_sections["BI-RADS评估"] = birads_section

            # 5. 处理建议
            recommendations = self._generate_recommendations(
                birads_overall or "", lesions_list, comparison, is_patient_audience,
            )
            report_sections["处理建议"] = recommendations

            # ── 组装完整 Markdown 报告 ──────────────────────────
            if is_patient_audience:
                report_title = "# 乳腺钼靶检查报告（患者版）\n\n"
            elif is_surgeon_audience:
                report_title = "# 乳腺钼靶检查报告（外科参考）\n\n"
            else:
                report_title = "# 乳腺钼靶检查报告\n\n"

            if action == "update_section" and section and existing_report and existing_report.content:
                # Update a specific section in existing report
                old_content = existing_report.content
                section_header = "## {}".format(section)
                section_content = report_sections.get(section, "")
                new_section = "{}\n\n{}\n".format(section_header, section_content)
                # Simple replace or append
                if section_header in old_content:
                    old_content = old_content.split(section_header)[0]
                    remaining = section_header.join(old_content.split(section_header)[1:]) if len(old_content.split(section_header)) > 1 else ""
                    # More reliable: rebuild sections
                    # For now, just rebuild the whole report with updated section
                full_content = self._build_report_markdown(report_title, report_sections)
            else:
                full_content = self._build_report_markdown(report_title, report_sections)

            # ── 保存到数据库 ─────────────────────────────────────
            if existing_report:
                existing_report.content = full_content
                existing_report.content_structured = report_sections
                existing_report.version += 1
                await db.flush()
                saved_version = existing_report.version
            else:
                new_report = Report(
                    study_id=study_id,
                    diagnosis_id=diagnosis.id if diagnosis else None,
                    content=full_content,
                    content_structured=report_sections,
                    status="draft",
                    version=1,
                )
                db.add(new_report)
                await db.flush()
                saved_version = 1

            await db.commit()

            return {
                "action": action,
                "audience": audience,
                "section": section,
                "study_id": study_id,
                "birads": birads_overall,
                "malignancy_score": malignancy_score,
                "diagnosis_status": diagnosis.status if diagnosis else None,
                "has_existing_report": existing_report is not None,
                "report_version": saved_version,
                "report_markdown": full_content,
                "report_sections": report_sections,
                "message": "BI-RADS 结构化报告已生成并保存（版本 {}）。".format(saved_version),
            }

    def _generate_recommendations(
        self,
        birads: str,
        lesions: List[Dict[str, Any]],
        comparison: Optional[Dict[str, Any]],
        is_patient: bool = False,
    ) -> str:
        """根据 BI-RADS 类别和病灶信息生成处理建议。"""
        birads_num = birads[0] if birads else "0"

        if is_patient:
            recs_map: Dict[str, str] = {
                "0": "建议进行额外的影像学检查（如放大摄影、超声等）以获得完整评估。",
                "1": "继续保持常规乳腺筛查，建议每年一次。",
                "2": "继续保持常规乳腺筛查，无需特殊处理。",
                "3": "建议6个月后短期复查，以确认病灶稳定性。如复查发现变化，可能需要进一步检查。",
                "4": "建议进行穿刺活检以明确诊断。请咨询乳腺外科医生。",
                "5": "强烈建议进行活检。请立即咨询乳腺专科医生进行进一步评估和处理。",
            }
            return recs_map.get(birads_num, "请咨询放射科医生进行个体化评估。")

        # Professional versions
        recs: List[str] = []
        birads_num = birads[0] if birads else "0"

        if birads_num == "0":
            recs.append("建议补充影像学检查：")
            recs.append("- 局部放大摄影或点压摄影")
            recs.append("- 乳腺超声检查")
            recs.append("- 必要时行乳腺MRI增强检查")
        elif birads_num == "1":
            recs.append("常规乳腺筛查，建议每1-2年随访。")
        elif birads_num == "2":
            recs.append("常规乳腺筛查，建议每1-2年随访。")
        elif birads_num == "3":
            recs.append("短期随访（6个月后复查）：")
            recs.append("- 对侧乳腺同时复查以作对照")
            recs.append("- 如病灶增大或形态变化，升级至BI-RADS 4类并建议活检")
            recs.append("- 建议结合临床触诊及乳腺超声")
        elif birads_num in ("4", "5"):
            recs.append("建议影像引导下穿刺活检：")
            if lesions:
                recs.append("- 靶病灶: {}".format(
                    ", ".join([l.get("id", "?") for l in lesions])
                ))
            recs.append("- 推荐空心针穿刺活检 (Core needle biopsy)")
            recs.append("- 活检前建议行乳腺超声定位")
            if birads_num == "5":
                recs.append("- 恶性可能性≥95%，建议同时行术前分期评估")

        # Add comparison-based recommendations
        if comparison:
            asymmetry_score = comparison.get("asymmetry_score")
            if asymmetry_score is not None and float(asymmetry_score) < 0.85:
                recs.append("- 双侧不对称，建议结合临床体检及超声进一步评估。")

        if not recs:
            recs.append("请结合临床资料综合评估。")

        return "\n".join(recs)

    @staticmethod
    def _build_report_markdown(
        title: str,
        sections: Dict[str, str],
    ) -> str:
        """从章节 dict 组装完整 Markdown 报告。"""
        parts: List[str] = [title]
        section_order = ["检查信息", "乳腺成分", "重要发现", "BI-RADS评估", "处理建议"]
        for sec_name in section_order:
            content = sections.get(sec_name, "")
            if content:
                parts.append("## {}\n\n{}".format(sec_name, content))
        parts.append("\n---\n*本报告由 MammoCoPilot AI 辅助生成，仅供临床参考。*")
        return "\n\n".join(parts)

    async def _get_study_history(
        self,
        study_id: Optional[str] = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """获取该患者的既往检查历史。

        查询同一患者的所有历史检查，返回每次检查的日期、BI-RADS 结果、
        关键发现和恶性概率。用于回答"与上次检查相比有什么变化？"。

        Args:
            study_id: (自动注入) 当前 study 上下文。

        Returns:
            检查历史摘要, 包含既往检查列表和趋势分析。
        """
        if not study_id:
            return {"error": "缺少 study_id"}

        async with AsyncSessionLocal() as db:
            # ── 获取当前 study 以确定患者 ────────────────────────
            current_stmt = select(Study).where(Study.id == study_id)
            current_result = await db.execute(current_stmt)
            current_study = current_result.scalar_one_or_none()
            if not current_study or not current_study.patient_id:
                return {
                    "has_history": False,
                    "message": "当前检查未关联患者信息，无法查询历史。",
                }

            patient_id = current_study.patient_id

            # ── 查询该患者的所有检查（按日期降序） ──────────────
            studies_stmt = (
                select(Study)
                .where(Study.patient_id == patient_id)
                .order_by(Study.study_date.desc())
            )
            studies_result = await db.execute(studies_stmt)
            all_studies = studies_result.scalars().all()

            # ── 获取患者信息 ──────────────────────────────────────
            patient_stmt = select(Patient).where(Patient.id == patient_id)
            patient_result = await db.execute(patient_stmt)
            patient = patient_result.scalar_one_or_none()

            history: List[Dict[str, Any]] = []
            current_idx = -1

            for idx, study in enumerate(all_studies):
                # Get associated diagnosis for each study
                diag_stmt = select(Diagnosis).where(Diagnosis.study_id == study.id)
                diag_result = await db.execute(diag_stmt)
                diag = diag_result.scalar_one_or_none()

                # Count lesions
                lesion_count = 0
                lesions_raw = diag.lesions_json if diag else None
                if isinstance(lesions_raw, list):
                    lesion_count = len(lesions_raw)
                elif isinstance(lesions_raw, dict):
                    lesion_count = len(lesions_raw)

                entry: Dict[str, Any] = {
                    "study_id": study.id,
                    "study_date": str(study.study_date) if study.study_date else None,
                    "birads": study.birads_overall or (diag.birads_overall if diag else None),
                    "malignancy_score": study.malignancy_score or (diag.malignancy_score if diag else None),
                    "status": study.status,
                    "lesion_count": lesion_count,
                    "stage1_risk": diag.stage1_risk if diag else None,
                    "is_current": study.id == study_id,
                }

                if diag and diag.contralateral_comparison:
                    entry["asymmetry_score"] = diag.contralateral_comparison.get("asymmetry_score")

                if study.id == study_id:
                    current_idx = idx

                history.append(entry)

            if not history:
                return {
                    "has_history": False,
                    "patient_code": patient.patient_code if patient else "未知",
                    "message": "该患者无历史检查记录。",
                }

            # ── 计算趋势分析 ──────────────────────────────────────
            trend: Dict[str, Any] = {
                "total_studies": len(history),
                "current_index": current_idx if current_idx >= 0 else 0,
            }

            # BI-RADS trend
            birads_values = [h.get("birads") for h in history if h.get("birads")]
            trend["birads_values"] = birads_values

            # Malignancy score trend
            scores = [
                h.get("malignancy_score") for h in history
                if h.get("malignancy_score") is not None
            ]
            if scores:
                trend["malignancy_scores"] = scores
                if len(scores) >= 2:
                    trend["malignancy_trend"] = (
                        "上升" if scores[0] > scores[1] + 0.05
                        else "下降" if scores[0] < scores[1] - 0.05
                        else "稳定"
                    )

            # Check if there's a previous study for comparison
            previous_study = None
            for study_entry in history:
                if not study_entry["is_current"]:
                    previous_study = study_entry
                    break

            comparison_text: Optional[str] = None
            if previous_study:
                cur_birads = history[current_idx].get("birads") if current_idx >= 0 else None
                prev_birads = previous_study.get("birads")
                if cur_birads and prev_birads:
                    if cur_birads != prev_birads:
                        comparison_text = (
                            "与上次检查（{}）相比，BI-RADS 从 {} 变为 {}。".format(
                                previous_study.get("study_date", "未知日期"),
                                prev_birads, cur_birads,
                            )
                        )
                    else:
                        comparison_text = (
                            "与上次检查（{}）相比，BI-RADS 分类无变化（均为 {}）。".format(
                                previous_study.get("study_date", "未知日期"),
                                cur_birads,
                            )
                        )

                # Compare lesion counts
                cur_lesions = history[current_idx].get("lesion_count", 0) if current_idx >= 0 else 0
                prev_lesions = previous_study.get("lesion_count", 0)
                if cur_lesions != prev_lesions:
                    direction = "新增了" if cur_lesions > prev_lesions else "减少了"
                    if comparison_text:
                        comparison_text += " 病灶数量{}（{} → {}）。".format(
                            direction, prev_lesions, cur_lesions,
                        )
                    else:
                        comparison_text = (
                            "与上次检查（{}）相比，病灶数量{}（{} → {}）。".format(
                                previous_study.get("study_date", "未知日期"),
                                direction, prev_lesions, cur_lesions,
                            )
                        )

            return {
                "has_history": len(history) > 1 or current_idx < 0,
                "patient_code": patient.patient_code if patient else "未知",
                "current_study_date": str(current_study.study_date) if current_study.study_date else None,
                "total_studies": len(history),
                "history": history,
                "trend": trend,
                "comparison_with_previous": comparison_text,
                "message": (
                    "该患者共有 {} 次检查记录。".format(len(history))
                    + (" " + comparison_text if comparison_text else "")
                ),
            }

    @staticmethod
    def _format_lesion(lesion: Dict[str, Any]) -> Dict[str, Any]:
        """格式化单病灶数据。

        Args:
            lesion: 病灶原始 dict。

        Returns:
            格式化后的病灶详情。
        """
        return {
            "lesion": {
                "id": lesion.get("id"),
                "view": lesion.get("view", ""),
                "type": lesion.get("type", ""),
                "birads": lesion.get("birads", ""),
                "confidence": lesion.get("confidence", 0),
                "description": lesion.get("description", ""),
                "long_axis_mm": lesion.get("long_axis_mm"),
                "short_axis_mm": lesion.get("short_axis_mm"),
                "area_mm2": lesion.get("area_mm2"),
                "cam_activation": lesion.get("cam_activation"),
                "frequency_band": lesion.get("frequency_band"),
                "distance_to_chest_wall_mm": lesion.get("distance_to_chest_wall_mm"),
            },
        }
