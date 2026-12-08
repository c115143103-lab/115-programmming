"""使用 Streamlit 與新版 MediaPipe Tasks 偵測圖片中的人體姿勢。"""

from __future__ import annotations

import shutil
from pathlib import Path
from urllib.request import urlopen

import mediapipe as mp
import numpy as np
import streamlit as st
from PIL import Image, ImageDraw, ImageOps


MODEL_PATH = Path(__file__).resolve().parent / "pose_landmarker_lite.task"
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
    "pose_landmarker_lite/float16/1/pose_landmarker_lite.task"
)

# MediaPipe Pose 的人體骨架連線，landmark 編號共 0 到 32。
POSE_CONNECTIONS = (
    (0, 1), (1, 2), (2, 3), (3, 7),
    (0, 4), (4, 5), (5, 6), (6, 8),
    (9, 10),
    (11, 12), (11, 13), (13, 15), (15, 17), (15, 19), (15, 21), (17, 19),
    (12, 14), (14, 16), (16, 18), (16, 20), (16, 22), (18, 20),
    (11, 23), (12, 24), (23, 24),
    (23, 25), (25, 27), (27, 29), (29, 31), (27, 31),
    (24, 26), (26, 28), (28, 30), (30, 32), (28, 32),
)


def ensure_model_file() -> Path:
    """確認姿勢模型存在；首次執行時下載到本程式所在資料夾。"""
    if MODEL_PATH.is_file() and MODEL_PATH.stat().st_size > 0:
        return MODEL_PATH

    temporary_path = MODEL_PATH.with_suffix(".task.download")
    try:
        with urlopen(MODEL_URL, timeout=60) as response:
            with temporary_path.open("wb") as model_file:
                shutil.copyfileobj(response, model_file)

        if temporary_path.stat().st_size == 0:
            raise OSError("下載的姿勢模型是空檔案。")

        temporary_path.replace(MODEL_PATH)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()

    return MODEL_PATH


@st.cache_resource(show_spinner=False)
def create_pose_landmarker(model_path: str):
    """建立並快取 MediaPipe Tasks 的圖片姿勢偵測器。"""
    options = mp.tasks.vision.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=model_path),
        running_mode=mp.tasks.vision.RunningMode.IMAGE,
        num_poses=1,
        min_pose_detection_confidence=0.5,
        min_pose_presence_confidence=0.5,
    )
    return mp.tasks.vision.PoseLandmarker.create_from_options(options)


def detect_and_draw_pose(image: Image.Image, landmarker) -> tuple[Image.Image, int]:
    """偵測圖片姿勢並繪製骨架，回傳標註圖片與偵測到的人數。"""
    rgb_image = image.convert("RGB")
    image_array = np.asarray(rgb_image)
    mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=image_array)
    result = landmarker.detect(mp_image)

    annotated_image = rgb_image.copy()
    draw = ImageDraw.Draw(annotated_image)
    width, height = annotated_image.size
    line_width = max(2, min(width, height) // 250)
    joint_radius = max(3, min(width, height) // 100)
    pose_count = len(result.pose_landmarks)

    for pose_landmarks in result.pose_landmarks:
        points = [
            (
                max(0, min(width - 1, round(landmark.x * (width - 1)))),
                max(0, min(height - 1, round(landmark.y * (height - 1)))),
            )
            for landmark in pose_landmarks
        ]

        for start, end in POSE_CONNECTIONS:
            draw.line(
                (points[start], points[end]),
                fill=(0, 230, 130),
                width=line_width,
            )

        for x, y in points:
            draw.ellipse(
                (x - joint_radius, y - joint_radius, x + joint_radius, y + joint_radius),
                fill=(255, 80, 65),
                outline=(255, 255, 255),
                width=max(1, line_width // 2),
            )

    return annotated_image, pose_count


st.set_page_config(page_title="人體姿勢骨架偵測", page_icon="🧍", layout="wide")
st.title("人體姿勢骨架偵測")
st.write("上傳一張圖片，使用 MediaPipe Tasks 偵測人體姿勢並標示骨架。")

uploaded_file = st.file_uploader(
    "載入圖片",
    type=("jpg", "jpeg", "png", "webp", "bmp"),
    help="選擇含有人體的 JPG、PNG、WebP 或 BMP 圖片。",
)

left_column, right_column = st.columns(2, gap="large")

if uploaded_file is None:
    with left_column:
        st.subheader("原始圖片")
        st.info("請先使用上方「載入圖片」按鈕選擇圖片。")
    with right_column:
        st.subheader("人體骨架偵測結果")
        st.info("偵測結果會顯示在這裡。")
else:
    try:
        original_image = ImageOps.exif_transpose(
            Image.open(uploaded_file)
        ).convert("RGB")
    except (OSError, ValueError) as error:
        st.error(f"無法讀取這張圖片：{error}")
    else:
        with left_column:
            st.subheader("原始圖片")
            st.image(original_image, caption=uploaded_file.name, use_container_width=True)

        with right_column:
            st.subheader("人體骨架偵測結果")
            try:
                with st.spinner("正在載入模型並偵測人體姿勢…"):
                    model_path = ensure_model_file()
                    pose_landmarker = create_pose_landmarker(str(model_path))
                    annotated_image, pose_count = detect_and_draw_pose(
                        original_image, pose_landmarker
                    )

                st.image(
                    annotated_image,
                    caption="MediaPipe 人體姿勢骨架",
                    use_container_width=True,
                )
                if pose_count:
                    st.success(f"偵測到 {pose_count} 個人體姿勢。")
                else:
                    st.info("沒有偵測到人體，請嘗試上傳人物較清楚、完整的圖片。")
            except Exception as error:
                st.error(f"人體姿勢偵測失敗：{error}")
