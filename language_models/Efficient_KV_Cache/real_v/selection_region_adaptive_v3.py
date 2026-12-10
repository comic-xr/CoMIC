import math
import torch
import torch.nn.functional as F


def select_region_ranked_kv(
    query_states,
    key_states,
    value_states,
    image_start,
    image_end,
    original_width,
    canvas_width,
    grid_cols,
    capacity=64,
    window_size=32,
    original_quota=24,
    kernel_size=7,
):
    """
    Region-aware attention-ranked KV selection.

    Uses the same attention scoring as the baseline selector,
    but reserves a quota of older positions for the original image.
    """
    batch, query_heads, seq_len, head_dim = query_states.shape
    kv_heads = key_states.shape[1]

    assert batch == 1
    assert query_heads % kv_heads == 0
    assert key_states.shape == value_states.shape
    assert capacity > window_size > 0
    assert 0 <= original_quota <= capacity - window_size

    if seq_len <= capacity:
        indices = torch.arange(seq_len, device=key_states.device)
        return key_states, value_states, indices.repeat(kv_heads, 1)

    recent = window_size
    older_end = seq_len - recent
    older_slots = capacity - recent
    group_size = query_heads // kv_heads

    boundary = grid_cols * original_width / canvas_width

    positions = torch.arange(
        older_end, device=key_states.device
    )

    image_mask = (
        (positions >= image_start)
        & (positions <= image_end)
    )

    columns = (positions - image_start) % grid_cols
    original_mask = image_mask & (columns + 1 <= boundary)

    recent_indices = torch.arange(
        older_end, seq_len, device=key_states.device
    )

    selected_indices = []
    selected_keys = []
    selected_values = []

    for kv_head in range(kv_heads):
        q_start = kv_head * group_size
        q_end = q_start + group_size

        q = query_states[:, q_start:q_end, -recent:, :].float()
        k = key_states[:, kv_head:kv_head + 1, :, :].float()

        scores = torch.matmul(
            q, k.transpose(-1, -2)
        ) / math.sqrt(head_dim)

        causal = torch.tril(
            torch.ones(
                recent, recent,
                device=scores.device,
                dtype=torch.bool
            )
        )

        scores[..., -recent:] = scores[..., -recent:].masked_fill(
            ~causal, torch.finfo(scores.dtype).min
        )

        attention = torch.softmax(scores, dim=-1)

        importance = attention[..., :older_end].mean(dim=(1, 2))

        importance = F.max_pool1d(
            importance.unsqueeze(1),
            kernel_size=kernel_size,
            stride=1,
            padding=kernel_size // 2,
        ).squeeze(1)[0]

        original_candidates = torch.where(original_mask)[0]

        # Adaptive V3: attention-score-guided quota.
        original_scores = importance[original_candidates]
        other_scores = importance[~original_mask]

        ranked_original = torch.sort(
            original_scores, descending=True
        ).values

        ranked_other = torch.sort(
            other_scores, descending=True
        ).values

        adaptive_quota = original_quota

        if len(ranked_original) >= 28 and len(ranked_other) >= 12:

            # Compare the marginal tokens near the quota.
            original_strength = ranked_original[23].item()
            other_strength = ranked_other[7].item()

            ratio = original_strength / max(other_strength, 1e-12)

            if ratio >= 1.25:
                adaptive_quota = 28
            elif ratio <= 0.75:
                adaptive_quota = 20
            else:
                adaptive_quota = 24

        adaptive_quota = min(adaptive_quota, older_slots)

        quota = min(adaptive_quota, len(original_candidates))

        if quota:
            original_scores = importance[original_candidates]
            chosen_original = original_candidates[
                torch.topk(original_scores, k=quota).indices
            ]
        else:
            chosen_original = original_candidates

        available = torch.ones(
            older_end,
            dtype=torch.bool,
            device=key_states.device
        )
        available[chosen_original] = False

        remaining_candidates = torch.where(available)[0]
        remaining_count = older_slots - len(chosen_original)

        chosen_remaining = remaining_candidates[
            torch.topk(
                importance[remaining_candidates],
                k=remaining_count
            ).indices
        ]

        older_indices = torch.cat([
            chosen_original, chosen_remaining
        ]).sort().values

        indices = torch.cat([
            older_indices, recent_indices
        ])

        assert len(indices) == capacity
        assert torch.unique(indices).numel() == capacity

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
