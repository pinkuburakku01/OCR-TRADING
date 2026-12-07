"""Conversion entre imagenes Qt, numpy/OpenCV y data URLs."""

from __future__ import annotations

import base64
from pathlib import Path

import cv2
import numpy as np
from PySide6.QtGui import QImage, QPixmap


def qimage_to_bgr(image: QImage) -> np.ndarray | None:
    if image is None or image.isNull():
        return None
    converted = image.convertToFormat(QImage.Format.Format_RGBA8888)
    width, height = converted.width(), converted.height()
    if width <= 0 or height <= 0:
        return None
    ptr = converted.bits()
    buffer = np.frombuffer(ptr, dtype=np.uint8, count=converted.sizeInBytes())
    try:
        rgba = buffer.reshape((height, converted.bytesPerLine() // 4, 4))[:, :width, :]
    except ValueError:
        return None
    return cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGR).copy()


def bgr_to_qimage(frame: np.ndarray) -> QImage:
    if frame is None or frame.size == 0:
        return QImage()
    if frame.ndim == 2:
        frame = cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
    height, width = frame.shape[:2]
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    rgb = np.ascontiguousarray(rgb)
    image = QImage(rgb.data, width, height, rgb.strides[0], QImage.Format.Format_RGB888)
    return image.copy()


def load_image_file(path: str | Path) -> np.ndarray | None:
    """Lee PNG/JPG con soporte de rutas no ASCII en Windows."""
    try:
        raw = np.fromfile(str(path), dtype=np.uint8)
    except OSError:
        return None
    if raw.size == 0:
        return None
    return cv2.imdecode(raw, cv2.IMREAD_COLOR)


def pixmap_from_data_url(data_url: str) -> QPixmap:
    if not data_url:
        return QPixmap()
    try:
        payload = data_url.split(",", 1)[-1]
        raw = base64.b64decode(payload)
    except (ValueError, TypeError):
        return QPixmap()
    pixmap = QPixmap()
    if not pixmap.loadFromData(raw):
        return QPixmap()
    return pixmap
