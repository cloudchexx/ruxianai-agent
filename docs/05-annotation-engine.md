# 标注引擎设计规范 v1.0

## 概述

标注引擎负责: AI 自动生成病灶标注 → 医生交互 (确认/修改/驳回) → 状态管理 → DICOM 导出。

---

## 1. AI 自动标注管线

```
LAS-GAM CAM 输出
      │
      ▼
┌──────────────────────────────────────┐
│ Step 1: CAM → 候选区域                │
│                                      │
│   cam_l = sigmoid(CAM(L-MLO))        │
│   cam_r = sigmoid(CAM(R-MLO))        │
│                                      │
│   for each cam:                      │
│     binary = cam > threshold (0.5)   │
│     connected_components(binary)     │
│       → candidate_regions[]          │
└──────────────────┬───────────────────┘
                   ▼
┌──────────────────────────────────────┐
│ Step 2: 候选区域精化 (CRF)            │
│                                      │
│   for each region:                   │
│     dense_crf(image, cam_prob,       │
│                region_bbox)          │
│       → refined_mask                 │
│                                      │
│   过滤: area < min_area → 丢弃       │
│   去重: NMS (IoU > 0.5)             │
└──────────────────┬───────────────────┘
                   ▼
┌──────────────────────────────────────┐
│ Step 3: 病灶分类 (per-region)         │
│                                      │
│   for each refined_region:           │
│     roi = crop(image, bbox)          │
│     features = local_backbone(roi)   │
│     type_logits = lesion_classifier  │
│     → mass / calcification /         │
│       asymmetry / distortion         │
│                                      │
│     birads_logits = birads_head      │
│     → 2 / 3 / 4A / 4B / 4C / 5     │
│                                      │
│     suspicion = low/moderate/high    │
│       (基于 malignancy prob)         │
└──────────────────┬───────────────────┘
                   ▼
┌──────────────────────────────────────┐
│ Step 4: 生成标注对象                   │
│                                      │
│   for each classified_region:        │
│     annotation = {                   │
│       created_by: "AI",              │
│       status: "proposed",            │
│       geometry: bbox + polygon,      │
│       finding: {type, birads, ...},  │
│       confidence: classifier_prob    │
│     }                                │
│     → INSERT INTO annotations        │
└──────────────────────────────────────┘
```

### 1.1 实现参考

```python
class AutoAnnotator:
    """从 LAS-GAM 输出自动生成标注"""

    def __init__(self, local_backbone, lesion_classifier, birads_head,
                 cam_threshold=0.5, min_area_px=100, nms_iou=0.5):
        self.local_backbone = local_backbone    # ResNet18 (from LAS-GAM)
        self.lesion_classifier = lesion_classifier  # 4-class: mass/calc/asym/distortion
        self.birads_head = birads_head          # 6-class: 2/3/4A/4B/4C/5
        self.cam_threshold = cam_threshold
        self.min_area_px = min_area_px
        self.nms_iou = nms_iou

    def generate(self, image_dict, cam_dict, diagnosis_id, study_id):
        """
        Args:
            image_dict: { 'L-MLO': tensor[B,C,H,W], ... }
            cam_dict:   { 'L-MLO': tensor[B,1,19,19], ... }  sigmoid后
            diagnosis_id: UUID
            study_id: UUID

        Returns:
            List[AnnotationCreate] 待插入数据库的标注对象
        """
        annotations = []

        for view_name in ['L-MLO', 'R-MLO', 'L-CC', 'R-CC']:
            if view_name not in image_dict:
                continue

            image = image_dict[view_name]
            cam = cam_dict.get(view_name)
            if cam is None:
                continue

            # Step 1: 上采样 CAM 到原图分辨率
            cam_full = F.interpolate(cam, size=image.shape[-2:], mode='bilinear')

            # Step 2: 阈值 + 连通域
            binary = (cam_full > self.cam_threshold).float()
            regions = self._extract_regions(binary[0, 0])  # 取 batch 第一张

            # Step 3: CRF 精化 + 过滤
            refined_regions = []
            for region in regions:
                refined = self._crf_refine(image[0], cam_full[0, 0], region['bbox'])
                if refined['area'] >= self.min_area_px:
                    refined_regions.append(refined)

            # Step 4: NMS
            refined_regions = self._nms(refined_regions)

            # Step 5: 病灶分类 + BI-RADS
            for region in refined_regions:
                roi = self._crop_roi(image[0], region['bbox'])
                features = self.local_backbone(roi.unsqueeze(0))

                finding_type = self.lesion_classifier(features).argmax(dim=1).item()
                birads = self.birads_head(features).argmax(dim=1).item()
                confidence = F.softmax(self.birads_head(features), dim=1).max().item()

                annotations.append(AnnotationCreate(
                    study_id=study_id,
                    diagnosis_id=diagnosis_id,
                    view=view_name,
                    created_by='AI',
                    status='proposed',
                    geometry_type='polygon',
                    coordinates=region['polygon'],
                    finding_type=FINDING_TYPES[finding_type],
                    birads=BIRADS_CLASSES[birads],
                    suspicion_level=self._calc_suspicion(birads),
                    ai_confidence=confidence,
                    description=self._generate_description(finding_type, birads, region)
                ))

        return annotations

    def _extract_regions(self, binary_mask):
        """连通域分析 → 候选区域列表"""
        labeled, num_features = label(binary_mask.cpu().numpy())
        regions = []
        for i in range(1, num_features + 1):
            ys, xs = np.where(labeled == i)
            bbox = {
                'x': int(xs.min()), 'y': int(ys.min()),
                'width': int(xs.max() - xs.min()),
                'height': int(ys.max() - ys.min())
            }
            polygon = self._mask_to_polygon(labeled == i)
            area = (labeled == i).sum()
            regions.append({'bbox': bbox, 'polygon': polygon, 'area': area, 'mask': labeled == i})
        return regions

    def _crf_refine(self, image, cam_prob, bbox):
        """Dense CRF 边界精化"""
        import pydensecrf.densecrf as dcrf
        # ... CRF 实现 ...
        pass

    def _nms(self, regions):
        """非极大值抑制, 按面积×置信度排序"""
        if len(regions) <= 1:
            return regions
        # 按 IoU 去重
        scores = [r['area'] for r in regions]
        boxes = [[r['bbox']['x'], r['bbox']['y'],
                  r['bbox']['x']+r['bbox']['width'],
                  r['bbox']['y']+r['bbox']['height']] for r in regions]
        keep = torchvision.ops.nms(
            torch.tensor(boxes, dtype=torch.float),
            torch.tensor(scores, dtype=torch.float),
            self.nms_iou
        )
        return [regions[i] for i in keep]

    def _calc_suspicion(self, birads_idx):
        """BI-RADS → suspicion_level"""
        birads = BIRADS_CLASSES[birads_idx]
        if birads in ['2', '3']:
            return 'low'
        elif birads in ['4A', '4B']:
            return 'moderate'
        else:  # '4C', '5'
            return 'high'
```

---

## 2. 标注 CRUD 与状态管理

```python
class AnnotationManager:
    """标注生命周期管理"""

    def __init__(self, db_session):
        self.db = db_session

    # ---- AI 自动标注 ----
    def create_ai_annotations(self, annotations: List[AnnotationCreate]):
        """批量插入 AI 标注 (status=proposed)"""
        for ann in annotations:
            db_ann = Annotation(
                study_id=ann.study_id,
                diagnosis_id=ann.diagnosis_id,
                image_id=self._get_image_id(ann.study_id, ann.view),
                created_by='AI',
                status='proposed',
                geometry_type=ann.geometry_type,
                coordinates=ann.coordinates,
                finding_type=ann.finding_type,
                birads=ann.birads,
                suspicion_level=ann.suspicion_level,
                ai_confidence=ann.ai_confidence,
                description=ann.description
            )
            self.db.add(db_ann)
        self.db.commit()

    # ---- 医生操作 ----
    def confirm(self, annotation_id, doctor_id):
        """医生确认 AI 标注"""
        ann = self.db.query(Annotation).get(annotation_id)
        if ann.status != 'proposed':
            raise AnnotationError(f"Cannot confirm annotation with status '{ann.status}'")
        ann.status = 'confirmed'
        ann.updated_at = now()
        self._audit('annotation.confirmed', annotation_id, doctor_id)
        self.db.commit()

    def reject(self, annotation_id, doctor_id, reason=None):
        """医生驳回 AI 标注"""
        ann = self.db.query(Annotation).get(annotation_id)
        if ann.status not in ('proposed', 'confirmed'):
            raise AnnotationError(f"Cannot reject annotation with status '{ann.status}'")
        ann.status = 'rejected'
        ann.description = f"[驳回] {reason or ''}"
        ann.updated_at = now()
        self._audit('annotation.rejected', annotation_id, doctor_id)
        self.db.commit()

    def modify(self, annotation_id, doctor_id, changes: dict):
        """
        医生修改标注

        逻辑:
        1. 原标注 → status='rejected' (如果是 AI 标注)
        2. 新建 modified 标注, parent_id 指向原标注
        """
        original = self.db.query(Annotation).get(annotation_id)

        # 驳回原标注
        if original.created_by == 'AI' and original.status != 'rejected':
            original.status = 'rejected'
            original.updated_at = now()

        # 创建修改后的标注
        modified = Annotation(
            study_id=original.study_id,
            diagnosis_id=original.diagnosis_id,
            image_id=original.image_id,
            created_by='doctor',
            status='modified',
            parent_id=original.id,
            geometry_type=changes.get('geometry_type', original.geometry_type),
            coordinates=changes.get('coordinates', original.coordinates),
            finding_type=changes.get('finding_type', original.finding_type),
            birads=changes.get('birads', original.birads),
            suspicion_level=changes.get('suspicion_level', original.suspicion_level),
            description=changes.get('description', original.description),
            version=original.version + 1,
            modified_by=doctor_id
        )
        self.db.add(modified)
        self._audit('annotation.modified', annotation_id, doctor_id, changes)
        self.db.commit()
        return modified

    def create_manual(self, doctor_id, study_id, view, geometry, finding):
        """医生手动新建标注 (status=confirmed 跳过 proposed)"""
        ann = Annotation(
            study_id=study_id,
            image_id=self._get_image_id(study_id, view),
            created_by='doctor',
            status='confirmed',
            geometry_type=geometry['type'],
            coordinates=geometry['coordinates'],
            finding_type=finding.get('type'),
            birads=finding.get('birads'),
            suspicion_level=finding.get('suspicion'),
            description=finding.get('description')
        )
        self.db.add(ann)
        self._audit('annotation.created_manual', ann.id, doctor_id)
        self.db.commit()
        return ann

    def delete(self, annotation_id, doctor_id):
        """删除标注 (仅 status=proposed + created_by=doctor)"""
        ann = self.db.query(Annotation).get(annotation_id)
        if ann.created_by == 'AI':
            raise AnnotationError("Cannot delete AI-generated annotations. Use reject instead.")
        if ann.status == 'confirmed':
            raise AnnotationError("Cannot delete confirmed annotations.")
        self._audit('annotation.deleted', annotation_id, doctor_id)
        self.db.delete(ann)
        self.db.commit()

    # ---- 查询 ----
    def get_by_study(self, study_id, status=None, created_by=None):
        """获取检查的所有标注 (含历史版本)"""
        q = self.db.query(Annotation).filter(Annotation.study_id == study_id)
        if status:
            q = q.filter(Annotation.status == status)
        if created_by:
            q = q.filter(Annotation.created_by == created_by)
        return q.order_by(Annotation.created_at.desc()).all()
```

---

## 3. DICOM SR/SEG 导出

```python
class DICOMExporter:
    """标注 → DICOM SR (TID 4000) + DICOM SEG"""

    def export_sr(self, study_id, annotations):
        """
        导出为 DICOM Structured Report (Mammography CAD SR)
        使用 dcmqi 库或 pydicom 手动构建
        """
        import pydicom
        from pydicom.dataset import Dataset, FileDataset

        ds = FileDataset(None, {}, file_meta=Dataset(), preamble=b"\0" * 128)

        # DICOM SR IOD 基本属性
        ds.SOPClassUID = '1.2.840.10008.5.1.4.1.1.88.50'  # Mammography CAD SR
        ds.Modality = 'SR'
        ds.SeriesDescription = 'MammoCoPilot AI Findings'

        # TID 4000: Mammography CAD Report
        # 为每个标注添加一个 TID 4006 (Single Image Finding)
        content_sequence = []
        for ann in annotations:
            if ann.status == 'rejected':
                continue

            finding_item = Dataset()
            # SCOORD: 2D 空间坐标
            if ann.geometry_type == 'bbox':
                finding_item.GraphicType = 'POLYLINE'
                x, y, w, h = ann.coordinates['x'], ann.coordinates['y'], \
                             ann.coordinates['width'], ann.coordinates['height']
                finding_item.GraphicData = [x, y, x+w, y, x+w, y+h, x, y+h, x, y]

            # 编码术语 (CID 6014: Mammography Single Image Finding)
            finding_item.ConceptNameCodeSequence = [self._code('finding_type', ann.finding_type)]
            finding_item.MeasuredValueSequence = [self._code('birads', ann.birads)]

            content_sequence.append(finding_item)

        ds.ContentSequence = content_sequence
        return ds

    def export_seg(self, study_id, annotations):
        """
        导出为 DICOM Segmentation (像素级 mask)
        使用 itkimage2segimage (from dcmqi)
        """
        # 将标注 polygon → mask
        mask = self._annotations_to_mask(annotations)

        # 保存为 NIfTI → itkimage2segimage 转 DICOM SEG
        import nibabel as nib
        nii = nib.Nifti1Image(mask, np.eye(4))
        nib.save(nii, '/tmp/seg.nii.gz')

        # 调用 itkimage2segimage
        import subprocess
        subprocess.run([
            'itkimage2segimage',
            '--inputImage', '/tmp/seg.nii.gz',
            '--outputDICOM', f'/tmp/seg_{study_id}.dcm',
            '--inputMetadata', '/tmp/metadata.json'
        ])
```
