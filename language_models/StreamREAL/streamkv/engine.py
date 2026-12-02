"""Streaming inference engine for Qwen2-VL / Qwen2.5-VL.

We reuse the model's weights but run the language model's decoder loop
ourselves. That gives us full control over three things HF does not support
for a never-ending stream:

* per-head, variable-length KV storage (REAL budgets + mixed precision),
* M-RoPE positions that keep counting from the *true* stream position after
  eviction (HF would derive positions from the shrunken cache length),
* hooks to record per-head attention on chosen frames (for INFsc calibration).

It also means the code does not depend on transformers' Cache internals,
which changed several times between versions (the reason the original REAL
code is pinned to transformers 4.37).
"""
from __future__ import annotations

import time
from typing import Dict, List, Optional, Sequence, Tuple

import torch
import torch.nn.functional as F

from .cache import CacheConfig, StreamingKVCache, load_head_scores

DEFAULT_SYSTEM = ("You are a helpful assistant watching a live video stream. Frames arrive in order, "
                  "each tagged with its timestamp. Answer questions about what you have seen briefly and precisely.")


def pick_model_for_gpu() -> str:
    if not torch.cuda.is_available():
        return "Qwen/Qwen2-VL-2B-Instruct"
    gb = torch.cuda.get_device_properties(0).total_memory / 2**30
    if gb >= 22:
        return "Qwen/Qwen2.5-VL-7B-Instruct"
    if gb >= 11:
        return "Qwen/Qwen2.5-VL-3B-Instruct"
    return "Qwen/Qwen2-VL-2B-Instruct"


def pick_dtype(device: torch.device) -> torch.dtype:
    if device.type != "cuda":
        return torch.float32
    return torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16


def _rotate_half(x):
    x1, x2 = x.chunk(2, dim=-1)
    return torch.cat((-x2, x1), dim=-1)


class Recorder:
    """Accumulates per-(layer, query-head) attention mass on token ranges during decoding."""

    def __init__(self, spans: Dict[str, List[Tuple[int, int]]], num_layers: int, num_q_heads: int):
        self.spans = spans
        self.mass = {r: torch.zeros(num_layers, num_q_heads) for r in spans}
        self.steps = 0


class StreamingVLM:
    def __init__(self, model_id: Optional[str] = None, cache_cfg: Optional[CacheConfig] = None,
                 head_scores: Optional[str] = None, device: Optional[str] = None,
                 frame_size: Tuple[int, int] = (448, 252), system_prompt: str = DEFAULT_SYSTEM,
                 model=None, processor=None, dtype: Optional[torch.dtype] = None):
        self.device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        self.dtype = dtype or pick_dtype(self.device)
        self.model_id = model_id or (None if model is not None else pick_model_for_gpu())
        if model is None:
            from transformers import AutoProcessor
            try:
                from transformers import AutoModelForImageTextToText as AutoVLM
            except ImportError:  # older transformers
                from transformers import AutoModelForVision2Seq as AutoVLM
            model = AutoVLM.from_pretrained(self.model_id, torch_dtype=self.dtype,
                                            attn_implementation="sdpa").to(self.device)
            processor = AutoProcessor.from_pretrained(self.model_id)
        self.model = model.eval()
        self.processor = processor
        self.tokenizer = getattr(processor, "tokenizer", processor)
        self.frame_size = frame_size
        self.system_prompt = system_prompt
        self._bind_modules()
        self.cache_cfg = cache_cfg or CacheConfig()
        self.head_scores_path = head_scores
        self.head_scores = (load_head_scores(head_scores, self.L, self.Hq) if head_scores else None)
        self.recorder: Optional[Recorder] = None
        self.reset()

    # ------------------------------------------------------------------ setup
    def _bind_modules(self):
        m = self.model
        inner = getattr(m, "model", m)
        self.visual = getattr(m, "visual", None) or getattr(inner, "visual")
        text = getattr(inner, "language_model", inner)
        self.layers = text.layers
        self.embed = text.embed_tokens
        self.norm = text.norm
        self.lm_head = m.lm_head
        tcfg = getattr(m.config, "text_config", m.config)
        self.L = tcfg.num_hidden_layers
        self.Hq = tcfg.num_attention_heads
        self.Hkv = tcfg.num_key_value_heads
        self.D = getattr(tcfg, "head_dim", None) or tcfg.hidden_size // self.Hq
        rope = getattr(tcfg, "rope_parameters", None) or getattr(tcfg, "rope_scaling", None) or {}
        self.mrope_section = list(rope.get("mrope_section", [16, 24, 24]))
        self.inv_freq = text.rotary_emb.inv_freq.float().to(self.device)
        self.rope_scale = float(getattr(text.rotary_emb, "attention_scaling", 1.0))
        cfg = m.config
        self.image_token_id = cfg.image_token_id
        self.vs_id = cfg.vision_start_token_id
        self.ve_id = cfg.vision_end_token_id
        self.merge = cfg.vision_config.spatial_merge_size
        self.vis_dtype = next(self.visual.parameters()).dtype
        tok = self.tokenizer
        self.stop_ids = set()
        for t in ("<|im_end|>", "<|endoftext|>"):
            try:
                i = tok.convert_tokens_to_ids(t)
                if isinstance(i, int) and i >= 0:
                    self.stop_ids.add(i)
            except Exception:
                pass
        if getattr(tok, "eos_token_id", None) is not None:
            self.stop_ids.add(tok.eos_token_id)

    def reset(self, cache_cfg: Optional[CacheConfig] = None):
        if cache_cfg is not None:
            self.cache_cfg = cache_cfg
        self.cache = StreamingKVCache(self.cache_cfg, self.L, self.Hkv, self.Hq, self.D,
                                      self.device, self.dtype, self.head_scores)
        self.frames_seen = 0
        self.frame_spans: List[Tuple[int, int, float]] = []   # (start_tok, end_tok, timestamp)
        self.timings: Dict[str, float] = {}
        self._started = False

    # ------------------------------------------------------------------ rope
    def _rope(self, pos: torch.Tensor):
        """pos: [3, n] long -> cos, sin: [n, D] (M-RoPE, identical to Qwen2-VL)."""
        freqs = pos.to(self.device).float()[:, :, None] * self.inv_freq[None, None, :]   # [3, n, D/2]
        chunks = freqs.split(self.mrope_section, dim=-1)
        freqs = torch.cat([c[i % 3] for i, c in enumerate(chunks)], dim=-1)               # [n, D/2]
        emb = torch.cat([freqs, freqs], dim=-1)
        return (emb.cos() * self.rope_scale).to(self.dtype), (emb.sin() * self.rope_scale).to(self.dtype)

    def _text_pos(self, n: int) -> torch.Tensor:
        p = torch.arange(self.cache.next_pos, self.cache.next_pos + n).view(1, -1).expand(3, -1)
        self.cache.next_pos += n
        return p

    def _image_pos(self, gh: int, gw: int) -> torch.Tensor:
        s = self.cache.next_pos
        hh = torch.arange(gh).view(-1, 1).expand(gh, gw).flatten()
        ww = torch.arange(gw).view(1, -1).expand(gh, gw).flatten()
        tt = torch.zeros_like(hh)
        self.cache.next_pos = s + max(gh, gw)
        return torch.stack([tt, hh, ww]) + s

    # ------------------------------------------------------------------ core forward
    @torch.no_grad()
    def _forward(self, embeds: torch.Tensor, pos: torch.Tensor, protect: bool = False,
                 observe: bool = True) -> torch.Tensor:
        """embeds: [n, hidden]; pos: [3, n]. Appends to the cache, returns final hidden states."""
        n = embeds.shape[0]
        c = self.cache
        tok = torch.arange(c.logical_len, c.logical_len + n, device=self.device)
        cos, sin = self._rope(pos)
        h = embeds.to(self.dtype)
        for l, layer in enumerate(self.layers):
            at = layer.self_attn
            x = layer.input_layernorm(h)
            q = at.q_proj(x).view(n, self.Hq, self.D).transpose(0, 1)
            k = at.k_proj(x).view(n, self.Hkv, self.D).transpose(0, 1)
            v = at.v_proj(x).view(n, self.Hkv, self.D).transpose(0, 1)
            q = q * cos + _rotate_half(q) * sin
            k = k * cos + _rotate_half(k) * sin
            c.layers[l].append(k, v, tok, protect)
            K, V, lens = c.layers[l].padded()
            o = self._attend(l, q, K, V, lens, observe)
            h = h + at.o_proj(o)
            h = h + layer.mlp(layer.post_attention_layernorm(h))
        c.logical_len += n
        return self.norm(h)

    def _attend(self, l, q, K, V, lens, observe):
        Hkv, Lmax, D = K.shape
        n = q.shape[1]
        g = self.Hq // Hkv
        qg = q.view(Hkv, g, n, D)
        j = torch.arange(Lmax, device=self.device)
        i = torch.arange(n, device=self.device)
        mask = j.view(1, 1, -1) <= (lens.view(-1, 1, 1) - n + i.view(1, -1, 1))     # [Hkv, n, Lmax]
        Ke = K[:, None].expand(Hkv, g, Lmax, D)
        Ve = V[:, None].expand(Hkv, g, Lmax, D)
        out = F.scaled_dot_product_attention(qg, Ke, Ve, attn_mask=mask[:, None])
        out = out.reshape(self.Hq, n, D).transpose(0, 1).reshape(n, self.Hq * D)

        need_obs = observe and self.cache.cfg.evicts
        if need_obs or self.recorder is not None:
            w = min(self.cache.cfg.window, n) if need_obs else 1
            logits = (qg[:, :, -w:].float() @ K.float().transpose(-1, -2).unsqueeze(1)) * (D ** -0.5)
            logits = logits.masked_fill(~mask[:, None, -w:], float("-inf"))
            p = logits.softmax(-1)                                                    # [Hkv, g, w, Lmax]
            heads = self.cache.layers[l].heads
            if need_obs:
                s = p.sum((1, 2))                                                     # [Hkv, Lmax]
                for hh, hs in enumerate(heads):
                    hs.update_scores(s[hh, : int(lens[hh])], self.cache.cfg.score_decay)
            if self.recorder is not None:
                self._record(l, p[:, :, -1], lens, heads)
        return out

    def _record(self, l, p, lens, heads):
        """p: [Hkv, g, Lmax] attention of the newest query."""
        rec = self.recorder
        g = p.shape[1]
        for hh, hs in enumerate(heads):
            toks = hs.tokens()
            ph = p[hh, :, : int(lens[hh])]
            for role, ranges in rec.spans.items():
                m = torch.zeros_like(toks, dtype=torch.bool)
                for a, b in ranges:
                    m |= (toks >= a) & (toks < b)
                rec.mass[role][l, hh * g:(hh + 1) * g] += ph[:, m].sum(-1).cpu()

    # ------------------------------------------------------------------ inputs
    def _embed_ids(self, ids: Sequence[int]) -> torch.Tensor:
        return self.embed(torch.tensor(list(ids), device=self.device, dtype=torch.long))

    def _encode_text(self, text: str) -> List[int]:
        return self.tokenizer.encode(text, add_special_tokens=False)

    def _vision(self, image):
        img = image.convert("RGB")
        if self.frame_size:
            img = img.resize(self.frame_size)
        out = self.processor.image_processor(images=[img], return_tensors="pt")
        pv = out["pixel_values"].to(self.device, self.vis_dtype)
        grid = out["image_grid_thw"].to(self.device)
        feats = self.visual(pv, grid_thw=grid)
        if not torch.is_tensor(feats):
            feats = feats.pooler_output if getattr(feats, "pooler_output", None) is not None else feats[0]
        t, gh, gw = [int(x) for x in grid[0]]
        return feats.to(self.dtype), gh // self.merge, gw // self.merge

    def start(self):
        """Feed the system prompt; these tokens are attention sinks and are never evicted."""
        text = (f"<|im_start|>system\n{self.system_prompt}<|im_end|>\n<|im_start|>user\n"
                "Live video begins.")
        ids = self._encode_text(text)
        self._forward(self._embed_ids(ids), self._text_pos(len(ids)), protect=True, observe=False)
        self._started = True

    @torch.no_grad()
    def ingest_frame(self, image, timestamp: Optional[float] = None, vision=None) -> Dict:
        """Append one frame. `vision` lets tests pass precomputed (feats, gh, gw)."""
        if not self._started:
            self.start()
        t0 = time.perf_counter()
        ts = self.frames_seen if timestamp is None else timestamp
        pre = self._encode_text(f"\n[{ts:.1f}s] ") + [self.vs_id]
        feats, gh, gw = vision if vision is not None else self._vision(image)
        t_vis = time.perf_counter() - t0
        start_tok = self.cache.logical_len
        emb = torch.cat([self._embed_ids(pre), feats, self._embed_ids([self.ve_id])])
        pos = torch.cat([self._text_pos(len(pre)), self._image_pos(gh, gw), self._text_pos(1)], dim=1)
        self._forward(emb, pos, observe=True)
        self.frame_spans.append((start_tok, self.cache.logical_len, ts))
        self.cache.step()
        if self.device.type == "cuda":
            torch.cuda.synchronize()
        self.frames_seen += 1
        self.timings = dict(vision_s=t_vis, frame_s=time.perf_counter() - t0, frame_tokens=gh * gw + len(pre) + 1)
        return self.stats()

    @torch.no_grad()
    def ask(self, question: str, max_new_tokens: int = 64, recorder: Optional[Recorder] = None,
            keep_in_cache: bool = False) -> Dict:
        """Answer from the cache. By default the Q&A is rolled back so the stream continues cleanly."""
        if not self._started:
            self.start()
        mark = self.cache.mark()
        self.recorder = recorder
        t0 = time.perf_counter()
        ids = self._encode_text(f"\nQuestion: {question}<|im_end|>\n<|im_start|>assistant\n")
        h = self._forward(self._embed_ids(ids), self._text_pos(len(ids)), observe=False)
        out: List[int] = []
        ttft = None
        for _ in range(max_new_tokens):
            nxt = int(self.lm_head(h[-1:]).float().argmax(-1))
            if ttft is None:
                ttft = time.perf_counter() - t0
            if nxt in self.stop_ids:
                break
            out.append(nxt)
            h = self._forward(self._embed_ids([nxt]), self._text_pos(1), observe=False)
            if recorder is not None:
                recorder.steps += 1
        total = time.perf_counter() - t0
        self.recorder = None
        if not keep_in_cache:
            self.cache.rollback(mark)
        text = self.tokenizer.decode(out, skip_special_tokens=True).strip()
        return dict(answer=text, ttft_s=ttft or total, total_s=total, new_tokens=len(out),
                    tok_per_s=len(out) / max(total - (ttft or 0), 1e-6))

    # ------------------------------------------------------------------ stats
    def stats(self) -> Dict:
        s = self.cache.stats()
        s.update(frames=self.frames_seen, **self.timings)
        if self.device.type == "cuda":
            s["gpu_alloc_mb"] = torch.cuda.memory_allocated(self.device) / 2**20
            s["gpu_free_mb"] = torch.cuda.mem_get_info(self.device)[0] / 2**20
        return s
