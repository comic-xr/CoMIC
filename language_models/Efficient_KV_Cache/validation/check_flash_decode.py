import torch
from flash_attn import flash_attn_func

assert torch.cuda.is_available(), "GPU required"

torch.manual_seed(692)
device = "cuda"
dtype = torch.bfloat16

print("GPU:", torch.cuda.get_device_name(0), flush=True)

for length in (64, 65, 96):
    for trial in range(5):
        # Qwen2.5-VL: 16 query heads, 2 KV heads.
        q = torch.randn(
            1, 1, 16, 128, device=device, dtype=dtype
        ) * 0.2

        k = torch.randn(
            1, length, 2, 128, device=device, dtype=dtype
        ) * 0.2

        v = torch.randn(
            1, length, 2, 128, device=device, dtype=dtype
        ) * 0.2

        # FlashAttention uses bottom-right causal alignment.
        flash = flash_attn_func(
            q, k, v,
            dropout_p=0.0,
            causal=True
        )

        # Independent reference with grouped-query attention.
        q_ref = q.float().transpose(1, 2)
        k_ref = k.float().repeat_interleave(8, dim=2).transpose(1, 2)
        v_ref = v.float().repeat_interleave(8, dim=2).transpose(1, 2)

        scores = torch.matmul(
            q_ref, k_ref.transpose(-1, -2)
        ) / (128 ** 0.5)

        probs = torch.softmax(scores, dim=-1)
        reference = torch.matmul(probs, v_ref)
        reference = reference.transpose(1, 2)

        max_error = (
            flash.float() - reference
        ).abs().max().item()

        print(
            f"length={length}, trial={trial}, "
            f"max_error={max_error:.6f}",
            flush=True
        )

        assert max_error < 0.01, (
            f"Attention mismatch: {max_error}"
        )

print("ALL FLASH DECODING NUMERICAL TESTS PASSED", flush=True)
