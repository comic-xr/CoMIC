"""Streaming KV cache with three ideas combined:

1. Behaviour-aware budgets (REAL, Algorithm 1): every KV head gets its own
   token budget, proportional to its INFerence score (INFsc) measured on
   *visual* needles.
2. Behaviour-aware precision: high-INFsc heads stay fp16, middle heads int8,
   low heads int4 (only entries older than the recent window are quantized).
3. Memory-adaptive budgets: a controller watches KV memory (and real free
   GPU memory) after every frame and shrinks / grows the global budget.

Unlike the original REAL code (which compresses once after the prompt), this
cache is compressed again after *every* incoming frame, so memory stays flat
however long the video runs.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import torch
import torch.nn.functional as F

from .quant import QTensor, dequantize, quantize

MODES = ("full", "uniform", "real", "real_quant", "real_stream")


@dataclass
class CacheConfig:
    mode: str = "real_stream"          # see MODES
    budget_per_head: int = 512         # b: average tokens kept per KV head (excl. window)
    window: int = 64                   # recent entries always kept fp16 (also the observation window)
    beta: float = 2.0                  # REAL's only hyper-parameter: size of the shared pool
    temp: float = 1.0                  # exponent on INFsc before allocation
    kernel_size: int = 7               # max-pool over scores (SnapKV style)
    score_decay: float = 0.9           # memory of importance across frames
    fp16_frac: float = 0.25            # top-INFsc heads kept in fp16
    int8_frac: float = 0.35            # next heads int8, the rest int4
    quant_group: int = 32
    # memory controller
    max_kv_mb: Optional[float] = None  # KV memory limit (MB); None = only real GPU memory
    reserve_mb: float = 1024.0         # free GPU memory to always leave untouched
    min_budget: int = 32
    max_budget: int = 8192

    @property
    def evicts(self) -> bool:
        return self.mode != "full"

    @property
    def behaviour_aware(self) -> bool:
        return self.mode in ("real", "real_quant", "real_stream")

    @property
    def quantizes(self) -> bool:
        return self.mode in ("real_quant", "real_stream")

    @property
    def adaptive(self) -> bool:
        return self.mode == "real_stream"


# --------------------------------------------------------------------------- #
#  One KV head
# --------------------------------------------------------------------------- #
class HeadStore:
    """Entries are kept in time order as [quantized block ; fp16 block]."""

    def __init__(self, head_dim: int, device, dtype):
        self.d, self.device, self.dtype = head_dim, device, dtype
        e = lambda *s, dt=dtype: torch.empty(*s, device=device, dtype=dt)
        self.k_fp, self.v_fp = e(0, head_dim), e(0, head_dim)
        self.tok_fp = e(0, dt=torch.long)
        self.prot_fp = e(0, dt=torch.bool)
        self.score_fp = e(0, dt=torch.float32)
        self.kq: Optional[QTensor] = None
        self.vq: Optional[QTensor] = None
        self.tok_q = e(0, dt=torch.long)
        self.score_q = e(0, dt=torch.float32)
        self.bits = 16

    # ---- sizes ----
    @property
    def n_q(self) -> int:
        return 0 if self.kq is None else self.kq.n

    @property
    def n(self) -> int:
        return self.n_q + self.k_fp.shape[0]

    def nbytes(self) -> int:
        b = (self.k_fp.numel() + self.v_fp.numel()) * self.k_fp.element_size()
        if self.kq is not None:
            b += self.kq.nbytes() + self.vq.nbytes()
        return b

    # ---- views ----
    def dense(self):
        if self.kq is None:
            return self.k_fp, self.v_fp
        return (torch.cat([dequantize(self.kq, self.dtype), self.k_fp]),
                torch.cat([dequantize(self.vq, self.dtype), self.v_fp]))

    def tokens(self) -> torch.Tensor:
        return torch.cat([self.tok_q, self.tok_fp])

    def scores(self) -> torch.Tensor:
        return torch.cat([self.score_q, self.score_fp])

    # ---- mutation ----
    def append(self, k, v, tok, prot: bool):
        self.k_fp = torch.cat([self.k_fp, k])
        self.v_fp = torch.cat([self.v_fp, v])
        self.tok_fp = torch.cat([self.tok_fp, tok])
        self.prot_fp = torch.cat([self.prot_fp, torch.full_like(tok, prot, dtype=torch.bool)])
        self.score_fp = torch.cat([self.score_fp, torch.zeros(tok.shape[0], device=self.device)])

    def update_scores(self, new: torch.Tensor, decay: float):
        nq = self.n_q
        self.score_q = torch.maximum(self.score_q * decay, new[:nq])
        self.score_fp = torch.maximum(self.score_fp * decay, new[nq:])

    def truncate_tail(self, m: int):
        if m <= 0:
            return
        assert m <= self.k_fp.shape[0], "rollback crosses the quantized block"
        for name in ("k_fp", "v_fp", "tok_fp", "prot_fp", "score_fp"):
            setattr(self, name, getattr(self, name)[:-m])

    def _keep(self, keep: torch.Tensor):
        """keep: sorted indices into the combined [q ; fp] order."""
        nq = self.n_q
        kq_idx = keep[keep < nq]
        kf_idx = keep[keep >= nq] - nq
        if self.kq is not None:
            self.kq, self.vq = self.kq.select(kq_idx), self.vq.select(kq_idx)
            self.tok_q, self.score_q = self.tok_q[kq_idx], self.score_q[kq_idx]
            if self.kq.n == 0:
                self.kq = self.vq = None
        for name in ("k_fp", "v_fp", "tok_fp", "prot_fp", "score_fp"):
            setattr(self, name, getattr(self, name)[kf_idx])

    def evict(self, capacity: int, window: int, kernel: int):
        n = self.n
        n_fp = self.k_fp.shape[0]
        prot = torch.cat([torch.zeros(self.n_q, dtype=torch.bool, device=self.device), self.prot_fp])
        recent = torch.zeros(n, dtype=torch.bool, device=self.device)
        recent[max(0, n - window):] = True  # newest entries live at the fp tail
        forced = prot | recent
        cand = (~forced).nonzero().squeeze(-1)
        if cand.numel() <= capacity:
            return
        s = self.scores()
        if kernel > 1 and n > kernel:
            s = F.max_pool1d(s.view(1, 1, -1), kernel, stride=1, padding=kernel // 2).view(-1)[:n]
        top = cand[s[cand].topk(max(capacity, 0)).indices]
        keep = torch.cat([forced.nonzero().squeeze(-1), top]).sort().values
        self._keep(keep)

    def quantize_old(self, window: int, group: int):
        """Move fp entries older than the window (and not protected) into the int block."""
        if self.bits >= 16:
            return
        n_fp = self.k_fp.shape[0]
        movable = torch.zeros(n_fp, dtype=torch.bool, device=self.device)
        movable[: max(0, n_fp - window)] = True
        movable &= ~self.prot_fp
        idx = movable.nonzero().squeeze(-1)
        if idx.numel() == 0:
            return
        stay = (~movable).nonzero().squeeze(-1)
        kq, vq = quantize(self.k_fp[idx], self.bits, group), quantize(self.v_fp[idx], self.bits, group)
        if self.kq is None:
            self.kq, self.vq = kq, vq
        else:
            self.kq, self.vq = self.kq.cat(kq), self.vq.cat(vq)
        self.tok_q = torch.cat([self.tok_q, self.tok_fp[idx]])
        self.score_q = torch.cat([self.score_q, self.score_fp[idx]])
        for name in ("k_fp", "v_fp", "tok_fp", "prot_fp", "score_fp"):
            setattr(self, name, getattr(self, name)[stay])

    def set_bits(self, bits: int, group: int):
        if bits == self.bits:
            return
        if self.kq is not None:
            k, v = dequantize(self.kq, self.dtype), dequantize(self.vq, self.dtype)
            if bits >= 16:  # promote back to fp16: put in front of the fp block
                self.k_fp, self.v_fp = torch.cat([k, self.k_fp]), torch.cat([v, self.v_fp])
                self.tok_fp = torch.cat([self.tok_q, self.tok_fp])
                self.score_fp = torch.cat([self.score_q, self.score_fp])
                self.prot_fp = torch.cat([torch.zeros_like(self.tok_q, dtype=torch.bool), self.prot_fp])
                self.kq = self.vq = None
                self.tok_q = self.tok_q[:0]
                self.score_q = self.score_q[:0]
            else:
                self.kq, self.vq = quantize(k, bits, group), quantize(v, bits, group)
        self.bits = bits


# --------------------------------------------------------------------------- #
#  One layer = list of KV heads
# --------------------------------------------------------------------------- #
class LayerCache:
    def __init__(self, n_kv: int, head_dim: int, device, dtype):
        self.heads = [HeadStore(head_dim, device, dtype) for _ in range(n_kv)]

    def append(self, k: torch.Tensor, v: torch.Tensor, tok: torch.Tensor, prot: bool):
        """k, v: [Hkv, q, D]."""
        for h, hs in enumerate(self.heads):
            hs.append(k[h], v[h], tok, prot)

    def padded(self):
        """-> K, V: [Hkv, Lmax, D] (zero padded), lens: [Hkv] long."""
        ks, vs = zip(*(hs.dense() for hs in self.heads))
        lens = torch.tensor([x.shape[0] for x in ks], device=ks[0].device)
        if all(x.shape[0] == ks[0].shape[0] for x in ks):
            return torch.stack(ks), torch.stack(vs), lens
        pad = lambda xs: torch.nn.utils.rnn.pad_sequence(list(xs), batch_first=True)
        return pad(ks), pad(vs), lens


# --------------------------------------------------------------------------- #
#  Whole model
# --------------------------------------------------------------------------- #
def load_head_scores(path: str, num_layers: int, num_q_heads: int) -> torch.Tensor:
    """Accepts {"L-H": [scores...]} (REAL repo format) or {"scores": [[...]]}."""
    with open(path) as f:
        data = json.load(f)
    if "scores" in data:
        t = torch.tensor(data["scores"], dtype=torch.float32)
    else:
        t = torch.zeros(num_layers, num_q_heads)
        for key, vals in data.items():
            if "-" not in key:
                continue
            l, h = map(int, key.split("-"))
            t[l, h] = float(sum(vals) / max(len(vals), 1)) if isinstance(vals, list) else float(vals)
    assert t.shape == (num_layers, num_q_heads), f"head score shape {tuple(t.shape)} != {(num_layers, num_q_heads)}"
    return t


class StreamingKVCache:
    def __init__(self, cfg: CacheConfig, num_layers: int, num_kv_heads: int, num_q_heads: int,
                 head_dim: int, device, dtype, head_scores: Optional[torch.Tensor] = None):
        assert cfg.mode in MODES, f"mode must be one of {MODES}"
        self.cfg = cfg
        self.L, self.Hkv, self.Hq, self.D = num_layers, num_kv_heads, num_q_heads, head_dim
        self.device, self.dtype = device, dtype
        self.layers = [LayerCache(num_kv_heads, head_dim, device, dtype) for _ in range(num_layers)]
        self.logical_len = 0          # tokens ever seen
        self.next_pos = 0             # next M-RoPE position
        self.budget = float(cfg.budget_per_head)
        self.target_budget = float(cfg.budget_per_head)
        self.pressure = 0             # 0: normal precision tiers, 1: squeezed
        self.events: List[str] = []
        if head_scores is not None:
            g = num_q_heads // num_kv_heads
            self.kv_scores = head_scores.float().view(num_layers, num_kv_heads, g).mean(-1).clamp_min(0)
        else:
            self.kv_scores = None
        self.capacity = torch.full((num_layers, num_kv_heads), cfg.budget_per_head, dtype=torch.long)
        self.bits = torch.full((num_layers, num_kv_heads), 16, dtype=torch.long)
        self.allocate()

    # ----------------------------------------------------------------- budgets
    def allocate(self):
        cfg, n_heads = self.cfg, self.L * self.Hkv
        b = max(self.budget, 1.0)
        if cfg.behaviour_aware and self.kv_scores is not None:
            sa = self.kv_scores.pow(cfg.temp)
            sa = sa + 0.01 * sa / (sa.sum(1, keepdim=True) + 1e-9)       # same smoothing as REAL repo
            norm = sa / (sa.sum() + 1e-9)
            base = b * (1 - 1 / cfg.beta)                                 # Algorithm 1, line 1
            pool = (b / cfg.beta) * n_heads                               # Algorithm 1, line 2
            cap = base + pool * norm                                      # lines 3-4
            self.capacity = (cap.clamp_min(0) + 0.5).long()               # line 5
        else:
            self.capacity = torch.full((self.L, self.Hkv), int(round(b)), dtype=torch.long)

        bits = torch.full((self.L, self.Hkv), 16, dtype=torch.long)
        if cfg.quantizes:
            scores = self.kv_scores if self.kv_scores is not None else torch.ones(self.L, self.Hkv)
            order = scores.flatten().argsort(descending=True)
            f16, f8 = cfg.fp16_frac, cfg.int8_frac
            if self.pressure:                                             # squeeze precision under pressure
                f16, f8 = f16 / 2, f8 / 2
            n16, n8 = int(round(f16 * n_heads)), int(round(f8 * n_heads))
            flat = bits.flatten()
            flat[order[n16:n16 + n8]] = 8
            flat[order[n16 + n8:]] = 4
            bits = flat.view(self.L, self.Hkv)
        self.bits = bits
        for l, layer in enumerate(self.layers):
            for h, hs in enumerate(layer.heads):
                hs.set_bits(int(bits[l, h]), cfg.quant_group)

    # ----------------------------------------------------------------- stream ops
    def compress(self):
        if not self.cfg.evicts:
            return
        w, k, g = self.cfg.window, self.cfg.kernel_size, self.cfg.quant_group
        for l, layer in enumerate(self.layers):
            for h, hs in enumerate(layer.heads):
                hs.evict(int(self.capacity[l, h]), w, k)
                hs.quantize_old(w, g)

    def step(self):
        """Call after every ingested frame: evict, quantize, then adapt the budget."""
        self.compress()
        if self.cfg.adaptive:
            self._controller()

    def _limit_mb(self) -> Optional[float]:
        lim = self.cfg.max_kv_mb
        if torch.device(self.device).type == "cuda":
            free, _ = torch.cuda.mem_get_info(self.device)
            gpu_lim = self.kv_mb() + (free / 2**20 - self.cfg.reserve_mb)
            lim = gpu_lim if lim is None else min(lim, gpu_lim)
        return lim

    def _controller(self):
        lim = self._limit_mb()
        if lim is None:
            return
        cur = self.kv_mb()
        cfg = self.cfg
        if cur > 0.95 * lim:
            if self.budget > cfg.min_budget:
                new = max(cfg.min_budget, self.budget * min(0.85, 0.9 * lim / max(cur, 1e-6)))
                self.events.append(f"memory {cur:.0f}/{lim:.0f} MB: budget {self.budget:.0f} -> {new:.0f}")
                self.budget = new
            elif self.pressure == 0 and cfg.quantizes:
                self.pressure = 1
                self.events.append("budget at minimum: lowering precision tiers")
            self.allocate()
            self.compress()
        elif cur < 0.6 * lim and self.budget < self.target_budget:
            new = min(self.target_budget, self.budget * 1.1 + 1)
            self.events.append(f"memory {cur:.0f}/{lim:.0f} MB: budget {self.budget:.0f} -> {new:.0f}")
            self.budget = new
            if self.pressure and self.budget > 2 * cfg.min_budget:
                self.pressure = 0
            self.allocate()

    def set_target_budget(self, b: int):
        self.target_budget = float(b)
        self.budget = float(b)
        self.allocate()

    # ----------------------------------------------------------------- rollback
    def mark(self):
        return (self.logical_len, self.next_pos)

    def rollback(self, mark):
        m = self.logical_len - mark[0]
        for layer in self.layers:
            for hs in layer.heads:
                hs.truncate_tail(m)
        self.logical_len, self.next_pos = mark

    # ----------------------------------------------------------------- stats
    def nbytes(self) -> int:
        return sum(hs.nbytes() for layer in self.layers for hs in layer.heads)

    def kv_mb(self) -> float:
        return self.nbytes() / 2**20

    def full_kv_mb(self) -> float:
        el = torch.finfo(self.dtype).bits // 8
        return self.logical_len * self.L * self.Hkv * self.D * 2 * el / 2**20

    def retained(self) -> torch.Tensor:
        return torch.tensor([[hs.n for hs in layer.heads] for layer in self.layers])

    def stats(self) -> Dict:
        ret = self.retained()
        return dict(mode=self.cfg.mode, tokens_seen=self.logical_len, kv_mb=self.kv_mb(),
                    full_kv_mb=self.full_kv_mb(), budget=self.budget, pressure=self.pressure,
                    retained_total=int(ret.sum()), retained=ret.tolist(),
                    capacity=self.capacity.tolist(), bits=self.bits.tolist())
