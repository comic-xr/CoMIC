import math
import torch
import torch.nn.functional as F


def select_real_v_kv(
    query_states,
    key_states,
    value_states,
    capacity=512,
    window_size=32,
    kernel_size=7,
):
    """
    REAL-inspired attention-based KV selection for grouped-query attention.

    Input shapes:
      query_states: [B, query_heads, sequence, head_dim]
      key_states:   [B, kv_heads, sequence, head_dim]
      value_states: [B, kv_heads, sequence, head_dim]

    Returns compressed K/V tensors and retained indices per KV head.
    """
    batch, query_heads, seq_len, head_dim = query_states.shape
    kv_heads = key_states.shape[1]

    assert batch == 1, "Initial prototype supports batch size 1"
    assert query_heads % kv_heads == 0
    assert key_states.shape == value_states.shape
    assert key_states.shape[2] == seq_len
    assert window_size > 0
    assert capacity > window_size

    if seq_len <= capacity:
        indices = torch.arange(seq_len, device=key_states.device)
        return key_states, value_states, indices.repeat(kv_heads, 1)

    group_size = query_heads // kv_heads
    recent = min(window_size, seq_len)
    older_count = seq_len - recent
    keep_older = min(capacity - recent, older_count)

    selected_keys = []
    selected_values = []
    selected_indices = []

    for kv_head in range(kv_heads):
        q_start = kv_head * group_size
        q_end = q_start + group_size

        q = query_states[:, q_start:q_end, -recent:, :].float()
        k = key_states[:, kv_head:kv_head + 1, :, :].float()

        scores = torch.matmul(
            q, k.transpose(-1, -2)
        ) / math.sqrt(head_dim)

        causal = torch.tril(
            torch.ones(recent, recent, device=scores.device, dtype=torch.bool)
        )
        scores[..., -recent:] = scores[..., -recent:].masked_fill(
            ~causal, torch.finfo(scores.dtype).min
        )

        attention = torch.softmax(scores, dim=-1)
        importance = attention[..., :older_count].mean(dim=(1, 2))

        importance = F.max_pool1d(
            importance.unsqueeze(1),
            kernel_size=kernel_size,
            stride=1,
            padding=kernel_size // 2,
        ).squeeze(1)

        top_indices = torch.topk(
            importance[0], k=keep_older
        ).indices.sort().values

        recent_indices = torch.arange(
            older_count, seq_len, device=key_states.device
        )

        indices = torch.cat([top_indices, recent_indices])

        selected_indices.append(indices)
        selected_keys.append(
            key_states[:, kv_head:kv_head + 1, indices, :]
        )
        selected_values.append(
            value_states[:, kv_head:kv_head + 1, indices, :]
        )

    compressed_k = torch.cat(selected_keys, dim=1)
    compressed_v = torch.cat(selected_values, dim=1)
    indices = torch.stack(selected_indices, dim=0)

    return compressed_k, compressed_v, indices
