"""CPU recognition for grayscale crops. Both profiles use the same PP-OCRv5 weights."""

import os
from functools import cache
from importlib.util import find_spec
from math import ceil
from pathlib import Path
from typing import NamedTuple

import cv2
import numpy as np

MODEL_NAME = 'en_PP-OCRv5_mobile_rec'

if os.environ.get('NOTARA_MODEL_DIR'):
    # Zero disables parallel regions, including on OpenCV's GCD backend.
    cv2.setNumThreads(0)


class Reading(NamedTuple):
    text: str
    confidence: float
    centers: tuple[float, ...] = ()  # Fractions of the unpadded network input width.


class _NotebookRecognizer:
    batch_size = 32

    def __init__(self):
        os.environ.setdefault('PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK', 'True')
        os.environ.setdefault('PADDLE_PDX_MODEL_SOURCE', 'BOS')
        from paddleocr import TextRecognition

        self.model = TextRecognition(model_name=MODEL_NAME, device='cpu', cpu_threads=2, enable_mkldnn=False)

    def read(self, crops, *, positions=False):
        images = [cv2.cvtColor(crop, cv2.COLOR_GRAY2BGR) for crop in crops]
        results = self.model.predict(input=images, batch_size=len(images), return_word_box=positions)
        for result in results:
            text = result['rec_text']
            centers = ()
            if positions:
                text, (steps, _, words, _) = text
                centers = tuple((col + .5) / steps for word in words for col in word)
            yield Reading(text, float(result['rec_score']), centers)


def _decode(scores, alphabet, width_ratio, positions):
    # Collapse adjacent repeats before removing the CTC blank: 5,blank,5 is '55'.
    ids = scores.argmax(axis=1)
    keep = ids != 0
    keep[1:] &= ids[1:] != ids[:-1]
    columns = np.flatnonzero(keep)
    if not columns.size:
        return Reading('', 0.)
    tokens = ids[columns]
    text = ''.join(alphabet[i] for i in tokens)
    confidence = float(scores[columns, tokens].mean())
    centers = ()
    if positions:
        steps = len(ids) * width_ratio
        centers = tuple((int(col) + .5) / steps for col in columns)
    return Reading(text, confidence, centers)


class _InferenceRecognizer:
    batch_size = 4

    def __init__(self, folder):
        import yaml

        for name in ('inference.yml', *self.model_files):
            if not (folder / name).is_file():
                raise FileNotFoundError(f'NOTARA_MODEL_DIR: {name} tidak ditemukan di {folder}.')
        spec = yaml.safe_load((folder / 'inference.yml').read_text(encoding='utf-8'))
        post = spec['PostProcess']
        if spec['Global']['model_name'] != MODEL_NAME or post['name'] != 'CTCLabelDecode':
            raise ValueError(f'NOTARA_MODEL_DIR harus berisi model {MODEL_NAME}.')
        self.alphabet = ['', *post['character_dict'], ' ']
        ops = spec['PreProcess']['transform_ops']
        _, self.height, self.width = next(op['RecResizeImg']['image_shape'] for op in ops if 'RecResizeImg' in op)

    def read(self, crops, *, positions=False):
        # Resize as PP-OCRv5 does, then broadcast one grayscale plane into BGR.
        ratios = [crop.shape[1] / crop.shape[0] for crop in crops]
        max_ratio = max(self.width / self.height, max(ratios))
        width = min(3200, int(self.height * max_ratio))
        batch = np.zeros((len(crops), 3, self.height, width), dtype=np.float32)
        for target, crop, ratio in zip(batch, crops, ratios):
            scaled = self.height * ratio
            size = min(3200, ceil(scaled) if scaled <= self.width else int(scaled))
            plane = target[0, :, :size]
            plane[:] = cv2.resize(crop, (size, self.height))
            plane /= 255
            plane -= .5
            plane *= 2
            target[1:, :, :size] = plane
        for result, ratio in zip(self._predict(batch), ratios, strict=True):
            yield _decode(result, self.alphabet, ratio / max_ratio, positions)


class _PaddleRecognizer(_InferenceRecognizer):
    model_files = ('inference.json', 'inference.pdiparams')

    def __init__(self, folder):
        super().__init__(folder)
        from paddle import inference

        config = inference.Config(*(str(folder / name) for name in self.model_files))
        config.disable_gpu()
        config.disable_mkldnn()
        config.set_cpu_math_library_num_threads(1)
        config.enable_new_ir()
        config.enable_new_executor()
        config.set_optimization_level(3)
        config.enable_memory_optim()
        config.disable_glog_info()
        self.predictor = inference.create_predictor(config)
        self.input = self.predictor.get_input_handle(self.predictor.get_input_names()[0])
        self.output = self.predictor.get_output_handle(self.predictor.get_output_names()[0])

    def _predict(self, batch):
        self.input.copy_from_cpu(batch)
        self.predictor.run()
        return self.output.copy_to_cpu()


class _OnnxRecognizer(_InferenceRecognizer):
    model_files = ('inference.onnx',)

    def __init__(self, folder):
        super().__init__(folder)
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(folder / 'inference.onnx'), options,
                                            providers=['CPUExecutionProvider'])
        self.input_name = self.session.get_inputs()[0].name

    def _predict(self, batch):
        return self.session.run(None, {self.input_name: batch})[0]


@cache
def get_model():
    folder = os.environ.get('NOTARA_MODEL_DIR')
    if folder:
        path = Path(folder).expanduser()
        if os.getenv('NOTARA_OCR_BACKEND') == 'onnx':
            return _OnnxRecognizer(path)
        return _PaddleRecognizer(path)
    if find_spec('paddleocr') is None:
        raise RuntimeError(f'Atur NOTARA_MODEL_DIR ke folder model {MODEL_NAME} untuk inferensi produksi.')
    return _NotebookRecognizer()
