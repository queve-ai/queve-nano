"""The tools of the watermarks (docs/design/content-marking.md, 3.2), put in a folder: the weights of TrustMark and of
AudioSeal, each file from its publisher and checked by its SHA-256, those of AudioSeal turned into ONNX, so that what
marks needs neither PyTorch nor its 800 MB. Only at the build of the images (their stage `watermark`) and in the cache of
the machine that measures or tests with the real tools (scripts/watermark.sh):

    python weights.py <folder> [image] [image-check] [speech] [speech-check]

It stands alone, for the stage that runs it to depend on this file and on nothing else of the package: the standard
library, and for AudioSeal numpy and onnx (requirements-watermark-build.txt). audiowmark, the tool of the music, is a
program apart, built from its sources (worker/Dockerfile).

The licences (checked on 22/12/2026, code and weights): TrustMark, MIT, which «covers both the code in this repo and the
model files» (its README); AudioSeal, MIT, code and weights (its README, 02/04/2024, and the card of its model).
"""

from __future__ import annotations

import hashlib
import io
import os
import pickle
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

TRUSTMARK = "https://cai-watermark.adobe.net/watermarking/trustmark-models"
# The revision of facebook/audioseal on Hugging Face (AudioSeal 0.2, 09/12/2025).
AUDIOSEAL = "https://huggingface.co/facebook/audioseal/resolve/3c19eba53390776cf2cc9ed5f6c9ac67ce72ecba"
# What marks or checks each medium: its file in the folder, where it comes from, its sum and what turns it into ONNX.
TOOLS = {
    "image": ("trustmark-encoder-P.onnx", f"{TRUSTMARK}/encoder_P.onnx",
              "053441c9c9f05fc158ccba71c610d9d58fcd2c82d1912bf0ffcee988cf2f74c8", None),
    "image-check": ("trustmark-decoder-P.onnx", f"{TRUSTMARK}/decoder_P.onnx",
                    "be6d7c33f8a7b376f179e75f3f7c58ff816a9ac7bb6d37fd0a729a635f624c35", None),
    "speech": ("audioseal-generator.onnx", f"{AUDIOSEAL}/generator_streaming.pth",
               "f5eb3076c1748940578993edd18ecd4fbdbc387fe7613a77f420af921d83eb74", "generator"),
    "speech-check": ("audioseal-detector.onnx", f"{AUDIOSEAL}/detector_streaming.pth",
                     "b78b017411b661d77b1e37402b00af6ce5319bfba9a69590489c8bcd0e657e4c", "detector"),
}


def download(url: str, digest: str) -> bytes:
    with urllib.request.urlopen(url, timeout=300) as answer:
        data = answer.read()
    found = hashlib.sha256(data).hexdigest()
    if found != digest:
        raise SystemExit(f"{url}: its SHA-256 is {found}, not {digest}")
    return data


def install(folder: Path, names: list[str]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        file, url, digest, turned = TOOLS[name]
        target = folder / file
        if target.is_file():
            continue
        data = download(url, digest)
        if turned:
            data = to_onnx(read_checkpoint(data), turned)
        # Whole or not at all: another process may be installing the same.
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as out:
            out.write(data)
        os.chmod(out.name, 0o644)
        os.replace(out.name, target)
        print(f"{target} ({len(data) // 1_000_000} MB)", flush=True)


# -- The checkpoint of PyTorch, without PyTorch ------------------------------------------------------------------------

def read_checkpoint(data: bytes) -> dict:
    """The tensors of a checkpoint of PyTorch (a ZIP with a pickle and the bytes of each tensor), by name, as numpy
    arrays. Nothing of the pickle runs: only what makes a tensor is known, and any other class is an empty one."""
    import numpy as np

    kinds = {"FloatStorage": np.float32, "DoubleStorage": np.float64, "LongStorage": np.int64, "IntStorage": np.int32,
             "BoolStorage": np.bool_}
    archive = zipfile.ZipFile(io.BytesIO(data))
    index = next(n for n in archive.namelist() if n.endswith("/data.pkl"))
    root = index[:-len("data.pkl")]

    class Ignored:
        def __init__(self, *args, **kwargs):
            pass

        def __setstate__(self, state):
            pass

        def __setitem__(self, key, value):
            pass

        def append(self, item):
            pass

        def extend(self, items):
            pass

    def tensor(storage, offset, size, stride, *rest):
        return np.lib.stride_tricks.as_strided(storage[offset:], size, [s * storage.itemsize for s in stride]).copy()

    class Reader(pickle.Unpickler):
        def find_class(self, module, name):
            if (module, name) == ("torch._utils", "_rebuild_tensor_v2"):
                return tensor
            if (module, name) == ("collections", "OrderedDict"):
                return dict
            if module == "torch" and name in kinds:
                return kinds[name]
            return Ignored

        def persistent_load(self, said):
            return np.frombuffer(archive.read(f"{root}data/{said[2]}"), said[1])

    return Reader(io.BytesIO(archive.read(index))).load()["model"]


# -- AudioSeal as a graph of ONNX --------------------------------------------------------------------------------------
#
# The networks of AudioSeal (src/audioseal/libs/moshi/modules/seanet.py of the project, MIT) written as a graph: a SEANet
# encoder of four blocks with strides 2, 4, 5 and 8 (a frame, 320 samples) and two layers of LSTM; the generator adds the
# message to what it gives and decodes it back to samples, and the detector says for each sample whether it is marked
# and the 16 bits. Both are causal: the history of every convolution and of the LSTM goes in and out as a state, so that
# an audio marked in pieces is the same, sample by sample, as marked whole.

HIDDEN = 512
STRIDES = (2, 4, 5, 8)
FRAME = 320


class Graph:
    def __init__(self, weights: dict):
        self.weights = weights
        self.nodes, self.constants, self.states, self.next = [], {}, [], []
        self.count = 0

    def name(self) -> str:
        self.count += 1
        return f"v{self.count}"

    def constant(self, value) -> str:
        import numpy as np

        name = self.name()
        self.constants[name] = np.ascontiguousarray(value)
        return name

    def ints(self, *values: int) -> str:
        import numpy as np

        return self.constant(np.array(values, dtype=np.int64))

    def op(self, kind: str, inputs: list[str], outputs: int = 1, **attributes):
        from onnx import helper

        names = [self.name() for _ in range(outputs)]
        self.nodes.append(helper.make_node(kind, inputs, names, **attributes))
        return names[0] if outputs == 1 else names

    def weight(self, key: str):
        """The weight of a convolution from its two factors (weight_norm, in its old names or its new ones)."""
        import numpy as np

        w = self.weights
        if f"{key}.weight_g" in w:
            g, v = w[f"{key}.weight_g"], w[f"{key}.weight_v"]
        else:
            g, v = (w[f"{key}.parametrizations.weight.original{i}"] for i in (0, 1))
        return (v * (g / np.sqrt((v ** 2).sum(axis=(1, 2), keepdims=True)))).astype(np.float32)

    def state(self, *shape: int) -> str:
        name = f"state{len(self.states)}"
        self.states.append((name, shape))
        return name

    def tail(self, x: str, length: int) -> str:
        return self.op("Slice", [x, self.ints(-length), self.ints(2 ** 62), self.ints(2)])

    def conv(self, x: str, key: str, stride: int = 1) -> str:
        weight = self.weight(key)
        history = weight.shape[2] - stride
        if history:
            x = self.op("Concat", [self.state(1, weight.shape[1], history), x], axis=2)
            self.next.append(self.tail(x, history))
        return self.op("Conv", [x, self.constant(weight), self.constant(self.weights[f"{key}.bias"])], strides=[stride],
                       kernel_shape=[weight.shape[2]])

    def transposed(self, x: str, key: str, stride: int) -> str:
        weight = self.weight(key)
        rest = weight.shape[2] - stride
        y = self.op("ConvTranspose", [x, self.constant(weight)], strides=[stride], kernel_shape=[weight.shape[2]])
        length = self.op("Slice", [self.op("Shape", [y]), self.ints(2), self.ints(3)])
        pads = self.op("Concat", [self.ints(0, 0, 0, 0, 0), self.op("Sub", [length, self.ints(rest)])], axis=0)
        y = self.op("Add", [y, self.op("Pad", [self.state(1, weight.shape[1], rest), pads])])
        self.next.append(self.tail(y, rest))
        y = self.op("Slice", [y, self.ints(0), self.ints(-rest), self.ints(2)])
        return self.op("Add", [y, self.constant(self.weights[f"{key}.bias"][None, :, None])])

    def lstm(self, x: str, key: str) -> str:
        import numpy as np

        def gates(value):         # PyTorch: input, forget, cell, output; ONNX: input, output, forget, cell
            return np.concatenate([value[g * HIDDEN:(g + 1) * HIDDEN] for g in (0, 3, 1, 2)])

        x = y = self.op("Transpose", [x], perm=[2, 0, 1])
        for layer in (0, 1):
            w, r, bw, br = (gates(self.weights[f"{key}.{part}_l{layer}"])
                            for part in ("weight_ih", "weight_hh", "bias_ih", "bias_hh"))
            h, c = self.state(1, 1, HIDDEN), self.state(1, 1, HIDDEN)
            y, *left = self.op("LSTM", [y, self.constant(w[None]), self.constant(r[None]),
                                        self.constant(np.concatenate([bw, br])[None]), "", h, c], 3, hidden_size=HIDDEN)
            self.next += left
            y = self.op("Squeeze", [y, self.ints(1)])
        return self.op("Transpose", [self.op("Add", [x, y])], perm=[1, 2, 0])

    def elu(self, x: str) -> str:
        return self.op("Elu", [x])

    def block(self, x: str, key: str) -> str:
        y = self.conv(self.elu(x), f"{key}.block.1.conv.conv")
        return self.op("Add", [x, self.conv(self.elu(y), f"{key}.block.3.conv.conv")])

    def encoder(self, x: str, key: str) -> str:
        x = self.conv(x, f"{key}.0.conv.conv")
        for at, stride in zip((1, 4, 7, 10), STRIDES):
            x = self.conv(self.elu(self.block(x, f"{key}.{at}")), f"{key}.{at + 2}.conv.conv", stride)
        return self.conv(self.elu(self.lstm(x, f"{key}.13.lstm")), f"{key}.15.conv.conv")

    def decoder(self, x: str, key: str) -> str:
        x = self.lstm(self.conv(x, f"{key}.0.conv.conv"), f"{key}.1.lstm")
        for at, stride in zip((3, 6, 9, 12), reversed(STRIDES)):
            x = self.block(self.transposed(self.elu(x), f"{key}.{at}.convtr.convtr", stride), f"{key}.{at + 1}")
        return self.conv(self.elu(x), f"{key}.15.conv.conv")


def to_onnx(weights: dict, kind: str) -> bytes:
    """The generator (audio [1, 1, n], message [16], the states -> the mark [1, 1, n], the next states), or the detector
    (audio, the states, which a whole window gives as zeros -> [1, 18, n]: not marked, marked and the 16 bits)."""
    import numpy as np
    import onnx
    from onnx import TensorProto, helper, numpy_helper

    g = Graph(weights)
    inputs = [helper.make_tensor_value_info("audio", TensorProto.FLOAT, [1, 1, "n"])]
    if kind == "generator":
        inputs.append(helper.make_tensor_value_info("message", TensorProto.INT64, [16]))
        hidden = g.encoder("audio", "encoder.model")
        # Each bit is one of two vectors, and the message, their sum on every frame.
        table = g.constant(weights["msg_processor.msg_processor.weight"])
        rows = g.op("Gather", [table, g.op("Add", ["message", g.constant(np.arange(0, 32, 2, dtype=np.int64))])])
        message = g.op("Unsqueeze", [g.op("ReduceSum", [rows, g.ints(0)], keepdims=0), g.ints(0, 2)])
        result, shape = g.decoder(g.op("Add", [hidden, message]), "decoder.model"), [1, 1, "n"]
    else:
        hidden = g.encoder("audio", "detector.0.model")
        spread = g.op("ConvTranspose", [hidden, g.constant(weights["detector.0.reverse_convolution.weight"]),
                                        g.constant(weights["detector.0.reverse_convolution.bias"])],
                      strides=[FRAME], kernel_shape=[FRAME])
        result, shape = g.op("Conv", [spread, g.constant(weights["detector.1.weight"]),
                                      g.constant(weights["detector.1.bias"])], kernel_shape=[1]), [1, 18, "n"]
    g.nodes.append(helper.make_node("Identity", [result], ["result"]))
    outputs = [helper.make_tensor_value_info("result", TensorProto.FLOAT, shape)]
    for (name, size), value in zip(g.states, g.next, strict=True):
        inputs.append(helper.make_tensor_value_info(name, TensorProto.FLOAT, size))
        outputs.append(helper.make_tensor_value_info(f"next_{name}", TensorProto.FLOAT, size))
        g.nodes.append(helper.make_node("Identity", [value], [f"next_{name}"]))
    model = helper.make_model(
        helper.make_graph(g.nodes, f"audioseal-{kind}", inputs, outputs,
                          [numpy_helper.from_array(v, n) for n, v in g.constants.items()]),
        opset_imports=[helper.make_opsetid("", 17)], ir_version=8)
    onnx.checker.check_model(model)
    return model.SerializeToString()


if __name__ == "__main__":
    if len(sys.argv) < 2 or not set(sys.argv[2:]) <= set(TOOLS):
        sys.exit(f"usage: weights.py <folder> [{'] ['.join(TOOLS)}]")
    install(Path(sys.argv[1]), sys.argv[2:] or list(TOOLS))
