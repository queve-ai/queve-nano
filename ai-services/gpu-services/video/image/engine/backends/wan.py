"""Wan2.2 TI2V-5B (text to video and image to video), with the reference code of Wan-AI pinned in
the image (docs/design/video-audio.md, 3.3), with three changes:

- its attention always calls FlashAttention (wan/modules/model.py imports flash_attention, which
  asserts that flash_attn is installed), which would have to be compiled in the image: it is
  replaced by scaled_dot_product_attention of PyTorch, with the mask of the padding of the text
  that FlashAttention got from k_lens;
- only the modules of TI2V are imported: the package wan/__init__.py also imports Speech2Video
  and Animate, which need other dependencies;
- where each clip has its own process (ENGINE_UNLOAD) and the text encoder is on the CPU, it is let go as soon as it has
  read the texts of the clip (OneClipEncoder).

The weights are the snapshot of Wan-AI/Wan2.2-TI2V-5B in the Hugging Face cache (ENGINE_MODEL_WAN)."""

from __future__ import annotations

import copy
import gc
import sys
import types
from pathlib import Path

from queve_common.engines import EngineError, tqdm_progress


def text_dtype(dtype: str, on_cpu: bool) -> str:
    """The precision of the text encoder: that of the transformer (its weights are in bf16), but on the CPU, where fp16 is slow
    or missing, fp32, which takes twice the memory of the machine."""
    return "float32" if on_cpu and dtype == "float16" else dtype


def import_wan(code_dir: str):
    """The package `wan` without its __init__.py: a bare package whose path is the code."""
    if "wan" not in sys.modules:
        package = types.ModuleType("wan")
        package.__path__ = [str(Path(code_dir) / "wan")]
        sys.modules["wan"] = package
    import wan.modules.model as model_module
    import wan.textimage2video as ti2v_module
    from wan.configs.wan_ti2v_5B import ti2v_5B
    from wan.utils.utils import save_video
    return model_module, ti2v_module, ti2v_5B, save_video


def sdpa_attention(compute_dtype):
    """A replacement of wan.modules.attention.flash_attention with the same arguments."""
    import torch
    import torch.nn.functional as F

    half = (torch.float16, torch.bfloat16)

    def attention(q, k, v, q_lens=None, k_lens=None, dropout_p=0.0, softmax_scale=None, q_scale=None,
                  causal=False, window_size=(-1, -1), deterministic=False, dtype=None, version=None):
        out_dtype = q.dtype
        target = q.dtype if q.dtype in half else compute_dtype
        if q_scale is not None:
            q = q * q_scale
        # [B, L, N, C] -> [B, N, L, C]
        q, k, v = (x.to(target).transpose(1, 2) for x in (q, k, v))
        mask = None
        if k_lens is not None:
            lk = k.size(2)
            lens = k_lens.to(k.device)
            if bool((lens < lk).any()):
                mask = (torch.arange(lk, device=k.device)[None, :] < lens[:, None])[:, None, None, :]
        out = F.scaled_dot_product_attention(q, k, v, attn_mask=mask, dropout_p=dropout_p, is_causal=causal,
                                             scale=softmax_scale)
        return out.transpose(1, 2).contiguous().to(out_dtype)

    return attention


class OneClipEncoder:
    """The text encoder of a process that makes a single clip: Wan calls it twice, for the description and for the negative one,
    before the first step, and keeps it until the end. Its 11 GB are let go after the second: at the end of the clip the
    transformer comes back from the GPU to the memory of the machine, which does not hold both."""

    TEXTS = 2

    def __init__(self, encoder):
        self.encoder, self.left = encoder, self.TEXTS

    def __call__(self, texts, device):
        read = self.encoder(texts, device)
        self.left -= 1
        if self.left == 0:
            self.encoder.model = None
            gc.collect()
        return read


class WanVideo:
    task = "video"

    def __init__(self, settings):
        import torch

        model_dir = settings.models.get("wan")
        if not model_dir or not Path(model_dir).is_dir():
            raise RuntimeError(f"the weights of Wan2.2 are not at {model_dir!r} (ENGINE_MODEL_WAN)")
        dtype = getattr(torch, settings.dtype)
        model_module, self.module, config, self.save_video = import_wan(settings.options["wan_code"])
        model_module.flash_attention = sdpa_attention(dtype)
        self.config = copy.deepcopy(config)
        self.config.param_dtype = dtype
        t5_cpu = settings.options["wan_t5_cpu"]
        self.config.t5_dtype = getattr(torch, text_dtype(settings.dtype, t5_cpu))
        self.offload = settings.options["wan_offload_model"]
        self.pipeline = self.module.WanTI2V(config=self.config, checkpoint_dir=model_dir, device_id=0, rank=0,
                                            t5_cpu=t5_cpu, convert_model_dtype=True)
        if t5_cpu and settings.unload:
            self.pipeline.text_encoder = OneClipEncoder(self.pipeline.text_encoder)

    def generate(self, request: dict, out_dir: Path, progress) -> dict:
        import torch

        image = None
        if request.get("image_path"):
            from PIL import Image
            image = Image.open(request["image_path"]).convert("RGB")
        w, h, frames, fps = request["width"], request["height"], request["frames"], request["fps"]
        with tqdm_progress(self.module, progress):
            video = self.pipeline.generate(
                request["prompt"], img=image, size=(w, h), max_area=w * h, frame_num=frames,
                shift=float(request.get("shift") or self.config.sample_shift), sample_solver="unipc",
                sampling_steps=int(request["steps"]),
                guide_scale=float(request.get("guide_scale") or self.config.sample_guide_scale),
                n_prompt=request.get("negative_prompt", ""), seed=int(request["seed"]), offload_model=self.offload)
        # NaN or a black clip is a failure of the model, not of the request.
        if video is None or not bool(torch.isfinite(video).all()) or float(video.float().std()) < 1e-3:
            raise EngineError("nan", "the model produced NaN or black frames")
        out = out_dir / "video.mp4"
        self.save_video(tensor=video[None], save_file=str(out), fps=fps, nrow=1, normalize=True, value_range=(-1, 1))
        if not out.exists() or out.stat().st_size == 0:   # save_video only logs its errors
            raise RuntimeError("the video could not be written")
        frames_out = int(video.shape[1])
        del video
        torch.cuda.empty_cache()
        return {"file": out.name, "seconds": round(frames_out / fps, 3), "width": w, "height": h,
                "frames": frames_out, "seed": request["seed"]}
