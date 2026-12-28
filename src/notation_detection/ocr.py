"""One CPU recognizer shared by digit, lyric and triplet inference."""

import os
from functools import cache

MODEL_NAME = 'en_PP-OCRv5_mobile_rec'


@cache
def get_model():
    # PaddleX reads these settings during import. Keep non-OCR stages lightweight.
    os.environ.setdefault('PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK', 'True')
    os.environ.setdefault('PADDLE_PDX_MODEL_SOURCE', 'BOS')
    from paddleocr import TextRecognition

    return TextRecognition(model_name=MODEL_NAME, device='cpu', cpu_threads=2, enable_mkldnn=False)
