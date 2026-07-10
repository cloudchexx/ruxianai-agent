from sklearn.model_selection import KFold
import random
import torchvision
import os
from PIL import Image
from torch.utils.data import Dataset, DataLoader
import collections as col
import numpy as np
import torch.nn.functional as F
import pandas as pd
# from skimage.metrics import structural_similarity as ssim
from piqa import SSIM

import torch
import torch.nn as nn
from sklearn.metrics import roc_auc_score
import matplotlib.pyplot as plt
import os
import torchvision
from PIL import Image
from torchvision import transforms
from torch.utils.data import Dataset, DataLoader
from torch.utils.data import DataLoader, Subset
from torch.optim.lr_scheduler import StepLR
import sys
from torchvision import models
from torchvision.utils import save_image
from torch.autograd import Variable
from sklearn.metrics import f1_score
from sklearn.manifold import TSNE


class VIEWS:
    L_CC = "L-CC"
    R_CC = "R-CC"
    L_MLO = "L-MLO"
    R_MLO = "R-MLO"

    LIST = [L_CC, R_CC, L_MLO, R_MLO]

    @classmethod
    def is_cc(cls, view):
        return view in (cls.L_CC, cls.R_CC)

    @classmethod
    def is_mlo(cls, view):
        return view in (cls.L_MLO, cls.R_MLO)

    @classmethod
    def is_left(cls, view):
        return view in (cls.L_CC, cls.L_MLO)

    @classmethod
    def is_right(cls, view):
        return view in (cls.R_CC, cls.R_MLO)


class AllViewsAvgPool(nn.Module):
    """Average-pool across all 4 views"""

    def __init__(self):
        super(AllViewsAvgPool, self).__init__()

    def forward(self, x):
        return {
            view_name: self.single_avg_pool(view_tensor)
            for view_name, view_tensor in x.items()
        }

    @staticmethod
    def single_avg_pool(single_view):
        n, c, _, _ = single_view.size()
        return single_view.view(n, c, -1).mean(-1)


def initialize_resnet34(pretrained=True):
    model = models.resnet34(pretrained=pretrained)

    model = nn.Sequential(*list(model.children())[:-2])
    return model


def initialize_resnet18(pretrained=True):
    model = models.resnet18(pretrained=pretrained)

    model = nn.Sequential(*list(model.children())[:-1])
    # num_features = model.fc.in_features
    # model.fc = nn.Linear(num_features, 2)
    return model


class FourViewResNet(nn.Module):
    def __init__(self, input_channels):
        super(FourViewResNet, self).__init__()

        self.cc = initialize_resnet34()
        self.mlo = initialize_resnet34()

        self.model_dict = {}
        self.model_dict[VIEWS.L_CC] = self.l_cc = self.cc
        self.model_dict[VIEWS.L_MLO] = self.l_mlo = self.mlo
        self.model_dict[VIEWS.R_CC] = self.r_cc = self.cc
        self.model_dict[VIEWS.R_MLO] = self.r_mlo = self.mlo

    def forward(self, x):
        h_dict = {
            view: self.single_forward(x[view], view)
            for view in VIEWS.LIST
        }
        return h_dict

    def single_forward(self, single_x, view):
        return self.model_dict[view](single_x)


def print_progress_and_save(*args, **kwargs):
    file = kwargs.pop('file', sys.stdout)
    print(*args, **kwargs)
    print(*args, **kwargs, file=file)
    file.flush()


# torch.Size([b, 512, 19, 19])
class CrossViewAttention(nn.Module):
    def __init__(self, channel, height, width):
        super(CrossViewAttention, self).__init__()
        self.scale = (channel // 8) ** -0.5
        self.query_conv = nn.Conv2d(in_channels=channel, out_channels=channel // 8, kernel_size=1)
        self.key_conv = nn.Conv2d(in_channels=channel, out_channels=channel // 8, kernel_size=1)
        self.value_conv = nn.Conv2d(in_channels=channel, out_channels=channel, kernel_size=1)

        self.query_conv2 = nn.Conv2d(in_channels=channel, out_channels=channel // 8, kernel_size=1)
        self.key_conv2 = nn.Conv2d(in_channels=channel, out_channels=channel // 8, kernel_size=1)
        self.value_conv2 = nn.Conv2d(in_channels=channel, out_channels=channel, kernel_size=1)

        self.softmax = nn.Softmax(dim=-1)
        self.height = height
        self.width = width

    def forward(self, x1, x2):
        m_batchsize, C, width, height = x1.size()
        proj_query_1 = self.query_conv(x1).view(m_batchsize, -1, width * height).permute(0, 2, 1)  # B X CX(N)
        proj_query_2 = self.query_conv2(x2).view(m_batchsize, -1, width * height).permute(0, 2, 1)  # B X CX(N)

        proj_key_1 = self.key_conv(x1).view(m_batchsize, -1, width * height)  # B X C x (*W*H)
        proj_key_2 = self.key_conv2(x2).view(m_batchsize, -1, width * height)  # B X C x (*W*H)

        proj_value_1 = self.value_conv(x1).view(m_batchsize, -1, width * height)  # B X C X N
        proj_value_2 = self.value_conv2(x2).view(m_batchsize, -1, width * height)  # B X C X N

        energy_1 = torch.bmm(proj_query_2, proj_key_1) * self.scale
        attention_1 = self.softmax(energy_1)
        out_1 = torch.bmm(proj_value_1, attention_1.permute(0, 2, 1))
        out_1 = out_1.view(m_batchsize, C, width, height)

        energy_2 = torch.bmm(proj_query_1, proj_key_2) * self.scale
        attention_2 = self.softmax(energy_2)
        out_2 = torch.bmm(proj_value_2, attention_2.permute(0, 2, 1))
        out_2 = out_2.view(m_batchsize, C, width, height)

        return out_1, out_2


class GMIC(nn.Module):
    def __init__(self, input_channels=3):
        super(GMIC, self).__init__()

        self.a = nn.Parameter(torch.tensor(1.0))
        self.b = nn.Parameter(torch.tensor(1.0))
        self.loss_weight_fusion = nn.Parameter(torch.tensor(1.0))
        self.loss_weight_global = nn.Parameter(torch.tensor(1.0))
        self.loss_weight_local = nn.Parameter(torch.tensor(1.0))
        self.loss_weight_cam = nn.Parameter(torch.tensor(1.0))

        self.four_view_resnet = FourViewResNet(input_channels)
        self.cross_view_attention = CrossViewAttention(channel=512, height=10, width=10)

        self.lmlo = initialize_resnet34()
        self.rmlo = initialize_resnet34()

        self.local = initialize_resnet18()

        self.crop_size = 128

        self.factor = 19 / 600

        self.caml = nn.Conv2d(512, 1, (1, 1), bias=False)
        self.camr = nn.Conv2d(512, 1, (1, 1), bias=False)

        self.batchnorm = nn.BatchNorm1d(512)

        self.global_head = nn.Sequential(
            nn.Linear(2048, 512),
            nn.ReLU(inplace=True),
            nn.Dropout(0.5),
            nn.Linear(512, 2))

        self.avp = nn.AdaptiveAvgPool2d((1, 1))

        self.all_views_avg_pool = AllViewsAvgPool()
        self.dropout = nn.Dropout(0.7)

        self.ssim = SSIM()

        self.local_head = nn.Sequential(
            nn.Linear(2048, 512),
            nn.ReLU(inplace=True),
            nn.Dropout(0.5),
            nn.Linear(512, 2))

        self.fusion_head = nn.Sequential(
            nn.Linear(4096, 2048),
            nn.ReLU(inplace=True),
            nn.Dropout(0.5),
            nn.Linear(2048, 512),
            nn.ReLU(inplace=True),
            nn.Dropout(0.5),
            nn.Linear(512, 2))

    def retrieve_roi(self, x, cam, m1, device='cuda'):

        x = x.to(device)
        cam = cam.to(device)
        m1 = m1.to(device)

        crop_size = self.crop_size
        crop_num = 6
        bs, ch, h0, w0 = x.shape

        cam_full = F.interpolate(cam, size=(h0, w0), mode='nearest')
        x2 = torch.concat([x, cam_full], dim=1)
        pad_h, pad_w = (crop_size - h0 % crop_size) % crop_size, (crop_size - w0 % crop_size) % crop_size

        x2 = F.pad(x2, (pad_w // 2, pad_w - pad_w // 2, pad_h // 2, pad_h - pad_h // 2, 0, 0), mode='constant', value=0)
        _, _, h2, w2 = x2.shape
        # print(x2.shape)
        x2 = x2.view(bs, ch + 1, h2 // crop_size, crop_size, w2 // crop_size, crop_size)
        x2 = x2.permute(0, 2, 4, 1, 3, 5).contiguous()
        x2 = x2.view(bs, -1, ch + 1, crop_size, crop_size)
        # print(x2.shape)

        score = torch.mean(x2[:, :, -1:, :, :], dim=(2, 3, 4))
        x2 = x2[:, :, :-1, :, :]
        score_sort = torch.argsort(score, dim=1, descending=True).to(device)

        row_indices = torch.div(torch.arange(x2.shape[1], device=device), w2 // crop_size, rounding_mode='trunc').view(
            -1, 1) * crop_size
        col_indices = (torch.arange(x2.shape[1], device=device) % (w2 // crop_size)).view(-1, 1) * crop_size
        coords = torch.cat((row_indices, col_indices), dim=1)
        coords = coords.unsqueeze(0).repeat(bs, 1, 1)

        coords = coords[torch.arange(bs, device=device)[:, None], score_sort]
        coords = coords[:, :crop_num]

        m1_padded = F.pad(m1, (pad_w // 2, pad_w - pad_w // 2, pad_h // 2, pad_h - pad_h // 2, 0, 0), mode='constant',
                          value=0)
        m1_padded = m1_padded.view(bs, ch, h2 // crop_size, crop_size, w2 // crop_size, crop_size)
        m1_padded = m1_padded.permute(0, 2, 4, 1, 3, 5).contiguous()
        m1_padded = m1_padded.view(bs, -1, ch, crop_size, crop_size)

        x2_o = x2[torch.arange(bs, device=device)[:, None], score_sort]
        m1_padded = m1_padded[torch.arange(bs, device=device)[:, None], score_sort]

        x2 = torch.sigmoid(x2_o[:, :crop_num].clone())
        m1_padded = torch.sigmoid(m1_padded[:, :crop_num].clone())

        coords = torch.floor(coords * self.factor).int()

        return x2, m1_padded, coords, x2_o

    def aggregate_cam(self, cam):
        bs, ch, h, w = cam.shape
        cam_flatten = cam.view(bs, ch, -1)
        top_t = int(round(w * h * 0.1))
        selected_area = cam_flatten.topk(top_t, dim=2)[0]
        return selected_area.mean(dim=2)

    def select_patches_based_on_ssim(self, l_patches, r_patches, coordinates, l_o):
        batch_size, crop_num, channels, h, w = l_patches.shape
        # print(l_patches.shape)######################################################################################################################################
        ssim_scores = torch.zeros(batch_size, crop_num)

        for b in range(batch_size):
            for c in range(crop_num):
                ssim_scores[b, c] = self.ssim(l_patches[b, c].unsqueeze(0), r_patches[b, c].unsqueeze(0))

        min_ssim_indices = torch.topk(ssim_scores, 2, dim=1, largest=False).indices

        selected_l_patches = torch.stack([l_o[b, min_ssim_indices[b]] for b in range(batch_size)])

        min_indices = torch.argmin(ssim_scores, dim=1)

        min_coordinates = coordinates[torch.arange(batch_size), min_indices]

        return selected_l_patches, min_coordinates

    def average_pooling_in_rectangles(self, cam_sig, coordinates, h, w):
        batch_size = cam_sig.shape[0]
        pooled_features = torch.zeros(batch_size, 1, device=cam_sig.device)

        for i in range(batch_size):
            x, y = coordinates[i]

            x = int(x.item())
            y = int(y.item())
            x_end = int(min(x + w, cam_sig.shape[3]))
            y_end = int(min(y + h, cam_sig.shape[2]))

            rectangle = cam_sig[i, 0, y:y_end, x:x_end]
            pooled_features[i] = rectangle.mean()

        return pooled_features

    def forward(self, x):

        image_dict = {
            "L-CC": x[:, 0, :, :, :],
            "L-MLO": x[:, 1, :, :, :],
            "R-CC": x[:, 2, :, :, :],
            "R-MLO": x[:, 3, :, :, :]
        }

        feature_dict = self.four_view_resnet(image_dict)  # 特征图  b，512,19，19

        cam_r = self.camr(feature_dict["R-MLO"])
        cam_l = self.camr(feature_dict["L-MLO"])
        cam_r_sig = torch.sigmoid(cam_r)
        cam_l_sig = torch.sigmoid(cam_l)  # 显著性图 b，1,19,19

        l_main_patch, r_in_l_patch, l_coor, l_o = self.retrieve_roi(image_dict["L-MLO"], cam_l_sig, image_dict["R-MLO"])
        r_main_patch, l_in_r_patch, r_coor, r_o = self.retrieve_roi(image_dict["R-MLO"], cam_r_sig,
                                                                    image_dict["L-MLO"])  # 裁剪ROI (B,n_crop,h,w)

        select_l, coor_l = self.select_patches_based_on_ssim(l_main_patch, r_in_l_patch, l_coor, l_o)
        # print(select_l)
        select_r, coor_r = self.select_patches_based_on_ssim(r_main_patch, l_in_r_patch, r_coor,
                                                             r_o)  # 筛选出合适的ROI b,2,c,h,w

        l_cam_prb = self.average_pooling_in_rectangles(cam_l_sig, coor_l, 4, 4)
        # l_cam_prb=l_cam_prb.squeeze(dim=1)

        r_cam_prb = self.average_pooling_in_rectangles(cam_r_sig, coor_l, 4, 4)
        # r_cam_prb=r_cam_prb.squeeze(dim=1)

        cam_f = (l_cam_prb + r_cam_prb) / 2

        cam_final = torch.cat((1 - cam_f, cam_f), dim=1)  # b,2

        bl, nvl, cl, hl, wl = select_l.size()
        br, nvr, cr, hr, wr = select_r.size()
        select_l = select_l.view(bl * nvl, cl, hl, wl)
        select_r = select_r.view(br * nvr, cr, hr, wr)

        feature_local_l = self.local(select_l)
        feature_local_r = self.local(select_r)  # ROI特征提取  b*2,512,1,1

        l_flat = feature_local_l.flatten(start_dim=1)  # [b*2,512]
        l_con = l_flat.view(bl, -1)  # b,1024
        r_flat = feature_local_r.flatten(start_dim=1)  # [b,2,512]
        r_con = r_flat.view(br, -1)  # b,1024  特征向量用于拼接

        concat_local = torch.cat((l_con, r_con), dim=1)  # b,2048 局部网络的最终特征
        output_local = self.local_head(concat_local)  # b,2  局部网络的分类结果

        feature_dict["L-MLO"], feature_dict["L-CC"] = self.cross_view_attention(feature_dict["L-MLO"],
                                                                                feature_dict["L-CC"])
        feature_dict["R-MLO"], feature_dict["R-CC"] = self.cross_view_attention(feature_dict["R-MLO"], feature_dict[
            "R-CC"])  # b,512,19,19 全局网络中的 跨试图注意力
        h_global = self.all_views_avg_pool(feature_dict)

        concat_global = torch.cat(
            [h_global[VIEWS.L_CC], h_global[VIEWS.L_MLO], h_global[VIEWS.R_CC], h_global[VIEWS.R_MLO]],
            dim=1)  # 全局网络分支1的最终特征
        output_global = self.global_head(concat_global)  # 全局网络分支1的分类结果  b,2

        concat_fusion = torch.cat((concat_global, concat_local), dim=1)
        output_fusion = self.fusion_head(concat_fusion)  # 融合网络分类结果 b,2

        return output_fusion, output_local, output_global, cam_final, concat_fusion


def plot_and_save_tsne(features, labels, file_name):
    tsne = TSNE(n_components=2, random_state=42)
    tsne_results = tsne.fit_transform(features)

    plt.figure(figsize=(8, 6))
    for label in np.unique(labels):
        indices = labels == label
        plt.scatter(tsne_results[indices, 0], tsne_results[indices, 1], label=f'Class {label}')
    plt.legend()
    plt.title(file_name)

    # 保存图像而不显示
    plt.savefig(f"{file_name}.png")
    plt.close()


def plot_auc_curves(auc_records, auc_local_records, auc_global_records, fold_number, save_dir):
    epochs = len(auc_records)
    plt.figure(figsize=(10, 5))
    plt.plot(range(epochs), auc_records, label='Y_fusion')
    plt.plot(range(epochs), auc_local_records, label='Y_local')
    plt.plot(range(epochs), auc_global_records, label='Y_global')
    plt.xlabel('Epoch Number')
    plt.ylabel('AUC')
    plt.title(f'Validation AUC Curves for Fold {fold_number}')
    plt.legend()
    plt.grid(True)
    plt.savefig(f"{save_dir}/fold_{fold_number}_val_auc.png")
    plt.close()


class Dataset1(Dataset):
    def __init__(self, root_dir, transform=None):
        self.root_dir = root_dir
        self.transform = transform
        self.samples = []
        # 遍历数据集目录，获取每个病人的图像路径和标签
        for label in ['benign', 'malignant']:
            label_dir = os.path.join(root_dir, label)
            for patient in os.listdir(label_dir):
                patient_dir = os.path.join(label_dir, patient)
                images = [os.path.join(patient_dir, img) for img in os.listdir(patient_dir)]
                self.samples.append((images, 0 if label == 'benign' else 1))

    def __len__(self):
        return len(self.samples)

    def __getitem__(self, idx):
        image_paths, label = self.samples[idx]
        images = []
        for image_path in image_paths:
            image = Image.open(image_path).convert('RGB')
            if self.transform:
                image = self.transform(image)
            images.append(image)
        # 将四张图像堆叠成一个tensor
        images = torch.stack(images, 0)
        return images, label


def train_one_epoch(model, dataloader, criterion, optimizer, device):
    model.train()
    total_loss, total_acc, total = 0, 0, 0
    all_labels = []
    all_predictions = []
    all_preds = []  # F1
    fusion_features = []

    for inputs, labels in dataloader:
        inputs, labels = inputs.to(device), labels.to(device)
        # labels_float=labels.float()
        optimizer.zero_grad()
        outputs, output_local, output_global, output_cam, fusion = model(inputs)

        loss = criterion(outputs, labels) + 0.5 * criterion(output_local, labels) + 0.5 * criterion(output_global,
                                                                                                    labels) + 0.5 * criterion(
            output_cam, labels)

        loss.backward()
        optimizer.step()

        total_loss += loss.item() * inputs.size(0)
        _, predicted = torch.max(outputs.data, 1)
        total_acc += (predicted == labels).sum().item()
        total += labels.size(0)

        all_labels.extend(labels.cpu().numpy())
        probs = torch.nn.functional.softmax(outputs, dim=1)
        all_predictions.extend(probs[:, 1].detach().cpu().numpy())
        all_preds.extend(predicted.cpu().numpy())
        fusion_features.append(fusion.detach().cpu().numpy())

    avg_loss = total_loss / total
    avg_acc = total_acc / total

    try:
        train_auc = roc_auc_score(all_labels, all_predictions)
    except ValueError:
        train_auc = float('nan')  # 如果只有一类标签出现，roc_auc_score将会失败

    train_f1 = f1_score(all_labels, all_preds)
    return avg_loss, avg_acc, train_auc, train_f1, np.concatenate(fusion_features), all_labels
    # return avg_loss, avg_acc, train_auc,train_f1


def validate(model, dataloader, criterion, device):
    model.eval()
    total_loss, total_acc, total = 0, 0, 0
    all_labels = []
    all_predictions = []
    all_preds_val = []
    fusion_features_val = []
    all_predictions_local = []
    all_predictions_global = []

    with torch.no_grad():
        for inputs, labels in dataloader:
            inputs, labels = inputs.to(device), labels.to(device)
            # labels_float=labels.float()

            outputs, output_local, output_global, output_cam, fusion = model(inputs)
            loss = criterion(outputs, labels) + 0.5 * criterion(output_local, labels) + 0.5 * criterion(output_global,
                                                                                                        labels) + 0.5 * criterion(
                output_cam, labels)

            total_loss += loss.item() * inputs.size(0)
            _, predicted = torch.max(outputs.data, 1)
            total_acc += (predicted == labels).sum().item()
            total += labels.size(0)
            all_labels.extend(labels.cpu().numpy())
            probs = torch.nn.functional.softmax(outputs, dim=1)
            probs_local = torch.nn.functional.softmax(output_local, dim=1)
            probs_global = torch.nn.functional.softmax(output_global, dim=1)

            all_predictions.extend(outputs.cpu()[:, 1].numpy())

            all_predictions_local.extend(probs_local[:, 1].detach().cpu().numpy())
            all_predictions_global.extend(probs_global[:, 1].detach().cpu().numpy())

            all_preds_val.extend(predicted.cpu().numpy())

            fusion_features_val.append(fusion.detach().cpu().numpy())

    auc_score = roc_auc_score(all_labels, all_predictions)
    auc_local = roc_auc_score(all_labels, all_predictions_local)
    auc_global = roc_auc_score(all_labels, all_predictions_global)
    val_f1 = f1_score(all_labels, all_preds_val)

    return total_loss / total, total_acc / total, auc_score, val_f1, np.concatenate(
        fusion_features_val), all_labels, auc_local, auc_global
    # return total_loss / total, total_acc / total, auc_score,val_f1


def train_and_validate(data_root, seed, epochs, lr, txt_file, batch, save_dir='lasgam-128-6', patience=10):
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed(seed)

    if not os.path.exists(save_dir):
        os.makedirs(save_dir)

    transform_train = transforms.Compose([
        transforms.RandomHorizontalFlip(),
        transforms.RandomVerticalFlip(),
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.203, 0.203, 0.203], std=[0.148, 0.148, 0.148])
    ])

    transform_val = transforms.Compose([
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.203, 0.203, 0.203], std=[0.148, 0.148, 0.148])
    ])

    epoch_auc_records = [[] for _ in range(epochs)]
    epoch_acc_records = [[] for _ in range(epochs)]
    epoch_f1_records = [[] for _ in range(epochs)]

    full_dataset = Dataset1(data_root)
    val_aucs_folds = []
    val_acc_folds = []

    kf = KFold(n_splits=5, shuffle=True, random_state=seed)

    for fold, (train_idx, val_idx) in enumerate(kf.split(full_dataset.samples)):
        print_progress_and_save(f"Fold {fold + 1}", file=txt_file)

        train_subset = Subset(full_dataset, train_idx)
        val_subset = Subset(full_dataset, val_idx)

        train_dataset = Dataset1(data_root, transform=transform_train)
        train_dataset.samples = [train_subset.dataset.samples[i] for i in train_subset.indices]

        val_dataset = Dataset1(data_root, transform=transform_val)
        val_dataset.samples = [val_subset.dataset.samples[i] for i in val_subset.indices]

        train_loader = DataLoader(train_dataset, batch_size=batch, shuffle=True, drop_last=True)
        val_loader = DataLoader(val_dataset, batch_size=8, shuffle=False, drop_last=True)

        device = torch.device("cuda")
        model = GMIC(3).to(device)
        criterion = nn.CrossEntropyLoss()

        optimizer = torch.optim.Adam(model.parameters(), lr=lr)
        scheduler = StepLR(optimizer, step_size=10, gamma=0.1)

        best_val_auc = 0.0
        best_epoch = 0
        patience_counter = 0

        fold_val_auc_records = []
        fold_val_auc_local_records = []
        fold_val_auc_global_records = []

        for epoch in range(epochs):
            train_loss, train_acc, train_auc, train_f1, train_features, train_labels = train_one_epoch(model,
                                                                                                       train_loader,
                                                                                                       criterion,
                                                                                                       optimizer,
                                                                                                       device)
            val_loss, val_acc, val_auc, val_f1, val_features, val_labels, auc_local, auc_global = validate(model,
                                                                                                           val_loader,
                                                                                                           criterion,
                                                                                                           device)
            epoch_auc_records[epoch].append(val_auc)
            epoch_acc_records[epoch].append(val_acc)
            epoch_f1_records[epoch].append(val_f1)

            fold_val_auc_records.append(val_auc)
            fold_val_auc_local_records.append(auc_local)
            fold_val_auc_global_records.append(auc_global)

            scheduler.step()

            # Save best model for this fold
            if val_auc > best_val_auc:
                best_val_auc = val_auc
                best_epoch = epoch
                patience_counter = 0
                torch.save(model.state_dict(), os.path.join(save_dir, f'fold_{fold + 1}_best.pth'))
            else:
                patience_counter += 1

            print_progress_and_save(
                f"Epoch {epoch + 1}, Fold {fold + 1}, Train Loss: {train_loss:.4f}, Train AUC: {train_auc:.4f},Train ACC: {train_acc:.4f},Train F1: {train_f1:.4f} ,Val Loss: {val_loss:.4f}, Val AUC: {val_auc:.4f},VAL ACC: {val_acc:.4f},Val F1: {val_f1:.4f}",
                file=txt_file)

            # Early stopping
            if patience_counter >= patience:
                print_progress_and_save(
                    f"Early stopping: no improvement for {patience} epochs. Best Val AUC: {best_val_auc:.4f} at epoch {best_epoch + 1}",
                    file=txt_file)
                break

        # Load best model and save as final fold weight
        if best_val_auc > 0:
            model.load_state_dict(torch.load(os.path.join(save_dir, f'fold_{fold + 1}_best.pth')))
            final_weight = os.path.join(save_dir, f'fold_{fold + 1}_best_epoch_{best_epoch + 1}.pth')
            torch.save(model.state_dict(), final_weight)
            val_aucs_folds.append(best_val_auc)
            print_progress_and_save(f"Fold {fold + 1} saved: epoch {best_epoch + 1}, Val AUC: {best_val_auc:.4f}", file=txt_file)

        # AUC curves for this fold
        plot_auc_curves(fold_val_auc_records, fold_val_auc_local_records, fold_val_auc_global_records, fold + 1, save_dir)

    if val_aucs_folds:
        print_progress_and_save(f"Average best Val AUC across {len(val_aucs_folds)} folds: {np.mean(val_aucs_folds):.4f}", file=txt_file)
        print_progress_and_save(f"Per-fold best Val AUCs: {val_aucs_folds}", file=txt_file)

    average_aucs_per_epoch = [np.mean(aucs) for aucs in epoch_auc_records]
    average_accs_per_epoch = [np.mean(accs) for accs in epoch_acc_records]
    average_f1s_per_epoch = [np.mean(f1s) for f1s in epoch_f1_records]
    print_progress_and_save("Average AUCs per epoch across all folds:", file=txt_file)
    print_progress_and_save(average_aucs_per_epoch, file=txt_file)

    print_progress_and_save("Average ACCs per epoch across all folds:", file=txt_file)
    print_progress_and_save(average_accs_per_epoch, file=txt_file)

    print_progress_and_save("Average F1s per epoch across all folds:", file=txt_file)
    print_progress_and_save(average_f1s_per_epoch, file=txt_file)


if __name__ == "__main__":

    datasets = [

        # "/root/autodl-tmp/hos15",

        "/root/autodl-tmp/data/ddsm_gray_600",
        # "/root/autodl-tmp/hos25",

        # "/root/autodl-tmp/hos15balance"

    ]


    

    #     datasets = [

    #                 r"E:\dataset\breast\hos15",
    #                 r"E:\dataset\breast\hos25",
    #                 r"E:\dataset\breast\ddsm_gray_600"
    #             ]

    with open("lasgam-128-6.txt", "w") as result_file:
        for i, dataset_path in enumerate(datasets):
            print_progress_and_save(f"Training on dataset {i + 1}/{len(datasets)}: {dataset_path}", file=result_file)
            train_and_validate(data_root=dataset_path, seed=6599, epochs=40, lr=0.0001, txt_file=result_file, batch=32)
            print_progress_and_save("\n\n", file=result_file)

