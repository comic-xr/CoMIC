"""Group-wise asymmetric integer quantization for KV rows.

Every cached entry (one token in one KV head) is a row of `head_dim` values.
We quantize each row independently in groups of `group_size` channels, so a row
can be evicted later just by index-selecting it -- no re-quantization, so no
error build-up while the stream runs for minutes.
"""
from dataclasses import dataclass
import torch


@dataclass
class QTensor:
    data: torch.Tensor    # uint8, [N, D] for 8-bit or [N, D//2] for 4-bit
    scale: torch.Tensor   # fp16, [N, D//group]
    zero: torch.Tensor    # fp16, [N, D//group]
    bits: int
    group: int

    @property
    def n(self) -> int:
        return self.data.shape[0]

    def nbytes(self) -> int:
        return sum(t.numel() * t.element_size() for t in (self.data, self.scale, self.zero))

    def select(self, idx: torch.Tensor) -> "QTensor":
        return QTensor(self.data[idx], self.scale[idx], self.zero[idx], self.bits, self.group)

    def cat(self, other: "QTensor") -> "QTensor":
        return QTensor(torch.cat([self.data, other.data]), torch.cat([self.scale, other.scale]),
                       torch.cat([self.zero, other.zero]), self.bits, self.group)


def quantize(x: torch.Tensor, bits: int, group: int = 32) -> QTensor:
    """x: [N, D] float -> QTensor."""
    n, d = x.shape
    g = min(group, d)
    assert d % g == 0, f"head_dim {d} not divisible by group {g}"
    xf = x.float().view(n, d // g, g)
    mn = xf.amin(-1, keepdim=True)
    mx = xf.amax(-1, keepdim=True)
    qmax = (1 << bits) - 1
    scale = ((mx - mn) / qmax).clamp_min(1e-6)
    q = ((xf - mn) / scale).round_().clamp_(0, qmax).to(torch.uint8).view(n, d)
    if bits == 4:
        q = q[:, 0::2] | (q[:, 1::2] << 4)
    elif bits != 8:
        raise ValueError("bits must be 4 or 8")
    return QTensor(q.contiguous(), scale.squeeze(-1).half(), mn.squeeze(-1).half(), bits, g)


def dequantize(qt: QTensor, dtype: torch.dtype) -> torch.Tensor:
    q = qt.data
    if qt.bits == 4:
        lo, hi = q & 0x0F, q >> 4
        q = torch.stack([lo, hi], dim=-1).flatten(1)
    n, d = q.shape
    g = qt.group
    x = q.view(n, d // g, g).float() * qt.scale.float().unsqueeze(-1) + qt.zero.float().unsqueeze(-1)
    return x.view(n, d).to(dtype)
