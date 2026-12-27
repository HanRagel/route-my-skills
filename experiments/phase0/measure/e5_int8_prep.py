import sys, os
from huggingface_hub import hf_hub_download
from onnxruntime.quantization import quantize_dynamic, QuantType
d = sys.argv[1]
hf_hub_download("intfloat/multilingual-e5-small", "onnx/model_qint8_avx512_vnni.onnx", local_dir=d)
os.makedirs(os.path.join(d, "onnx_dyn"), exist_ok=True)
quantize_dynamic(os.path.join(d, "onnx", "model.onnx"), os.path.join(d, "onnx_dyn", "model_int8.onnx"), weight_type=QuantType.QInt8)
for root in ("onnx", "onnx_dyn"):
    for f in os.listdir(os.path.join(d, root)): print(root, f, round(os.path.getsize(os.path.join(d, root, f)) / 1e6), "MB")
