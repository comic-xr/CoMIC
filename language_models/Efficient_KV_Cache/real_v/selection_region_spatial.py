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

        quota = min(original_quota, len(original_candidates))

        if quota:
            # Spatial diversity: distribute the protected quota across
            # six horizontal image bands.
            num_bands = 6
            image_rows = (original_candidates - image_start) // grid_cols
            total_rows = max(1, (image_end - image_start + 1) // grid_cols)
            bands = torch.clamp(
                image_rows * num_bands // total_rows,
                max=num_bands - 1
            )
            chosen_parts = []
            for band in range(num_bands):
                candidates = original_candidates[bands == band]
                band_quota = min(
                    len(candidates),
                    quota // num_bands + (band < quota % num_bands)
                )
                if band_quota:
                    chosen_parts.append(
                        candidates[torch.topk(
                            importance[candidates], k=band_quota
                        ).indices]
                    )
            chosen_original = torch.cat(chosen_parts)
            # Fill any unused quota with the highest-scoring original tokens.
            if len(chosen_original) < quota:
                unused = original_candidates[
                    ~torch.isin(original_candidates, chosen_original)
                ]
                extra = unused[torch.topk(
                    importance[unused],
                    k=quota - len(chosen_original)
                ).indices]
                chosen_original = torch.cat([chosen_original, extra])
        else:
            chosen_original = original_candidates[:0]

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
