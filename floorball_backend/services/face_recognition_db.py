import os
import cv2
import torch
import torchvision.transforms as transforms
from torchvision import models
import numpy as np

# 使用 ResNet50 预训练模型提取人脸特征（去掉最后的全连接层，输出 2048 维特征向量）
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
model = models.resnet50(pretrained=True)
model = torch.nn.Sequential(*list(model.children())[:-1])  # 移除分类层，保留特征提取器
model = model.to(device)
model.eval()

# 2. 图像预处理（与 ResNet 训练时的预处理方式一致）
transform = transforms.Compose([
    transforms.ToPILImage(),
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
])

def extract_features(image_path):
    """从图片的中间 50% 宽度区域提取 ResNet 特征（人脸通常位于画面中央）"""
    if not image_path or not os.path.exists(image_path):
        print(f"[WARN] Image path is empty or does not exist: {image_path}")
        return None
    with open(image_path, "rb") as f:
        image_data = np.frombuffer(f.read(), dtype=np.uint8)
    image = cv2.imdecode(image_data, cv2.IMREAD_COLOR)
    if image is None:
        print(f"[WARN] Failed to decode image: {image_path}")
        return None

    # 裁剪中间 50% 宽度区域（人脸通常位于画面中央）
    h, w, _ = image.shape
    x1, x2 = w // 4, 3 * w // 4
    image = image[:, x1:x2]

    # 预处理
    image = transform(image)
    image = image.unsqueeze(0).to(device)  # 添加 batch 维度

    # 计算特征
    with torch.no_grad():
        features = model(image).squeeze().numpy()  # (2048,)

    return features

def match_image(input_image_path, known_image_paths):
    """通过余弦相似度匹配输入图片与球员数据库中最相似的人脸，返回最佳匹配路径和相似度分数（阈值 0.5）"""
    input_features = extract_features(input_image_path)
    if input_features is None:
        return None, -1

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
