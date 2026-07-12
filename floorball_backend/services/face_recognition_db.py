import os
import cv2
import torch
import torchvision.transforms as transforms
from torchvision import models
import numpy as np
from config import settings


def _resolve_photo_path(raw_path: str) -> str:
    """将球员照片路径解析为当前机器上的有效路径。

    数据库中可能存有旧机器的绝对路径（如 D:/lessons/3B/.../playerdatabase/photos/xxx.jpg），
    本函数提取 playerdatabase/ 后面的部分，拼到当前项目的 BASE_DIR 上。
    """
    if not raw_path:
        return ""
    # 统一斜杠
    normalized = raw_path.replace("\\", "/")
    # 如果路径已经存在，直接用
    if os.path.isfile(normalized):
        return normalized
    # 提取 playerdatabase/ 后面的部分
    marker = "playerdatabase/"
    idx = normalized.find(marker)
    if idx >= 0:
        relative = normalized[idx:]
        candidate = os.path.join(settings.BASE_DIR, relative)
        if os.path.isfile(candidate):
            return candidate
    return ""


# 检测 GPU 是否可用
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

# 加载 ResNet 预训练模型（去掉最后的全连接层）
model = models.resnet50(pretrained=True)
model = torch.nn.Sequential(*list(model.children())[:-1])  # 去掉分类层
model = model.to(device)  # 将模型移动到 GPU 或 CPU
model.eval()  # 设为评估模式

# 2. 图像预处理（与 ResNet 训练时的预处理方式一致）
transform = transforms.Compose([
    transforms.ToPILImage(),
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
])

def extract_features(image_path):
    """ 从图片的中间部分提取 ResNet 特征 """
    image_path = _resolve_photo_path(image_path)
    if not image_path:
        print(f"[人脸匹配] 照片路径无法解析: {image_path}")
        return None
    with open(image_path, "rb") as f:
        image_data = np.frombuffer(f.read(), dtype=np.uint8)
    # 使用 OpenCV 解析图片数据
    image = cv2.imdecode(image_data, cv2.IMREAD_COLOR)

    # 计算中间区域（原始图片宽度的一半）
    h, w, _ = image.shape
    x1, x2 = w // 4, 3 * w // 4  # 中间部分
    image = image[:, x1:x2]  # 裁剪

    # 预处理
    image = transform(image)
    image = image.unsqueeze(0).to(device)  # 添加 batch 维度

    # 计算特征
    with torch.no_grad():
        features = model(image).squeeze().numpy()  # (2048,)

    return features

def match_image(input_image_path, known_image_paths):
    """ 计算输入图片与已知图片的特征相似度（余弦相似度） """
    input_features = extract_features(input_image_path)
    if input_features is None:
        return None, -1.0

    best_match = None
    best_score = -1  # 余弦相似度越接近 1 越相似

    for known_path in known_image_paths:
        known_features = extract_features(known_path)
        if known_features is None:
            continue

        # 计算余弦相似度
        similarity = np.dot(input_features, known_features) / (np.linalg.norm(input_features) * np.linalg.norm(known_features))

        if similarity > best_score:
            best_match = known_path
            best_score = similarity

    return best_match, best_score

# if __name__ == "__main__":
#     # 示例用法
#     known_image_paths = [
#         "D:/university/2024AIPracticeHomework/floorball_backend/results/imgs/people/frame_1_track_1.jpg",
#         "D:/university/2024AIPracticeHomework/floorball_backend/results/imgs/people/frame_1_track_2.jpg",
#         "D:/university/2024AIPracticeHomework/floorball_backend/results/imgs/people/frame_1_track_3.jpg",
#         "D:/university/2024AIPracticeHomework/floorball_backend/results/imgs/people/frame_1_track_5.jpg",
#     ]
#
#     input_image_path = "D:/university/2024AIPracticeHomework/floorball_backend/results/imgs/people/frame_1_track_3.jpg"
#
#     match, score = match_image(input_image_path, known_image_paths)
#     if match:
#         print(f"匹配到: {match} (相似度: {score:.2f})")
#     else:
#         print("未找到匹配的人物")
