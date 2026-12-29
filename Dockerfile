FROM python:3.11-slim-bookworm AS base
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libstdc++6 \
    && rm -rf /var/lib/apt/lists/*

# Optional offline model export. BuildKit skips this branch for the web image.
FROM base AS converter
RUN pip install --no-cache-dir --only-binary=:all: paddlepaddle==3.3.1 paddle2onnx==2.1.0 \
    onnxruntime==1.32.0 onnx-graphsurgeon==0.6.1 sympy==1.14.0
RUN --network=none --mount=type=bind,from=ocr,target=/model \
    mkdir /export && cp /model/inference.yml /export/ \
    && paddle2onnx --model_dir /model --model_filename inference.json \
       --params_filename inference.pdiparams --opset_version 17 --save_file /export/inference.onnx

FROM scratch AS model
COPY --from=converter /export/ /

FROM base AS dependencies
COPY requirements-core.txt requirements-server.txt ./
RUN pip install --no-cache-dir --no-compile --only-binary=:all: --prefix=/install \
        -r requirements-server.txt onnxruntime==1.32.0 \
    && export PYTHONPATH=/install/lib/python3.11/site-packages \
    && pip check \
    && find "$PYTHONPATH" -type d \( -name tests -o -name __pycache__ \) -prune -exec rm -rf {} + \
    && rm -rf "$PYTHONPATH/numpy/_core/include" "$PYTHONPATH/cv2/include"

FROM base AS runtime
COPY --from=dependencies /install/ /usr/local/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/opt/notara/src \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    MALLOC_ARENA_MAX=2 \
    NOTARA_OCR_BACKEND=onnx \
    NOTARA_MODEL_DIR=/models/en_PP-OCRv5_mobile_rec \
    ARIAL_TTF=/fonts/Arial.ttf

WORKDIR /opt/notara
RUN groupadd --gid 10001 notara \
    && useradd --uid 10001 --gid notara --create-home --shell /usr/sbin/nologin notara

COPY src/notation_detection/ src/notation_detection/
COPY app/ app/
COPY assets/ assets/
COPY gunicorn.conf.py ./
USER notara
ENV HOME=/home/notara
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/', timeout=3).close()"]
CMD ["gunicorn", "--config", "gunicorn.conf.py", "app:create_app()"]
