"""Convert the locally installed Apache-2.0 DINOv2 Small to fixed-size ONNX."""
from pathlib import Path
import shutil
import sys
import tempfile

import torch
from transformers import AutoModel
from onnxruntime.quantization import quantize_dynamic, QuantType
from onnxruntime import InferenceSession
import numpy as np


class Encoder(torch.nn.Module):
    def __init__(self, path):
        super().__init__()
        self.model = AutoModel.from_pretrained(path, local_files_only=True, attn_implementation="eager")

    def forward(self, image):
        return self.model(pixel_values=image).last_hidden_state[:, 0]


def export(weights):
    destination = Path(__file__).resolve().parents[1] / "docs/assets/catalog"
    torch.set_num_threads(4)
    model = Encoder(weights).eval()
    x = torch.randn(1, 3, 224, 224)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        with torch.no_grad():
            torch.onnx.export(model, x, str(tmp / "raw.onnx"), input_names=["image"],
                              output_names=["embedding"], opset_version=17, dynamo=False)
            reference = model(x).numpy().ravel()
        quantize_dynamic(str(tmp / "raw.onnx"), str(tmp / "web.onnx"),
                         weight_type=QuantType.QUInt8, op_types_to_quantize=["MatMul", "Gemm"])
        session = InferenceSession(str(tmp / "web.onnx"), providers=["CPUExecutionProvider"])
        vector = session.run(None, {"image": x.numpy()})[0].ravel()
        agreement = np.dot(reference, vector) / np.linalg.norm(reference) / np.linalg.norm(vector)
        print("Embedding shape and cosine to original", vector.shape, agreement)
        assert vector.shape == (384,) and agreement > .85
        shutil.copyfile(tmp / "web.onnx", destination / "dinov2-small.onnx")
    shutil.copyfile(weights / "LICENSE", destination / "DINO-LICENSE.txt")


if __name__ == "__main__":
    export(Path(sys.argv[1]))
