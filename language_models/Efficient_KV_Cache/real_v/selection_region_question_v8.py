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
    scoring_window=32,
    question_positions=None,
    score_mode="mean",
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
    score_recent = min(scoring_window, seq_len)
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

        q = query_states[:, q_start:q_end, -score_recent:, :].float()
        k = key_states[:, kv_head:kv_head + 1, :, :].float()

        scores = torch.matmul(
            q, k.transpose(-1, -2)
        ) / math.sqrt(head_dim)

        causal = torch.tril(
            torch.ones(
                score_recent, score_recent,
                device=scores.device,
                dtype=torch.bool
            )
        )

        scores[..., -score_recent:] = scores[..., -score_recent:].masked_fill(
            ~causal, torch.finfo(scores.dtype).min
        )

        attention = torch.softmax(scores, dim=-1)

        recent_importance = attention[..., :older_end].mean(dim=(1, 2))

        assert question_positions is not None
        assert len(question_positions) > 0

        qpos = torch.as_tensor(
            question_positions,
            device=key_states.device,
            dtype=torch.long
        )

        assert qpos.min().item() > image_end
        assert qpos.max().item() < seq_len

        question_q = query_states[
            :, q_start:q_end, qpos, :
        ].float()

        question_scores = torch.matmul(
            question_q, k.transpose(-1, -2)
        ) / math.sqrt(head_dim)

        key_positions = torch.arange(
            seq_len, device=key_states.device
        )

        question_causal = (
            key_positions.unsqueeze(0)
            <= qpos.unsqueeze(1)
        )

        question_scores = question_scores.masked_fill(
            ~question_causal,
            torch.finfo(question_scores.dtype).min
        )

        question_attention = torch.softmax(
            question_scores, dim=-1
        )[..., :older_end]

        if score_mode == "mean":
            importance = question_attention.mean(dim=(1, 2))

        elif score_mode == "max":
            importance = question_attention.amax(dim=(1, 2))

        elif score_mode == "hybrid":
            question_importance = question_attention.mean(dim=(1, 2))

            question_importance = question_importance / (
                question_importance.sum(dim=-1, keepdim=True) + 1e-12
            )

            recent_importance = recent_importance / (
                recent_importance.sum(dim=-1, keepdim=True) + 1e-12
            )

            importance = (
                0.5 * question_importance
                + 0.5 * recent_importance
            )

        elif score_mode in ("v8a", "v8b", "v8c"):

            qmax = question_attention.amax(dim=(1, 2))
            qmean = question_attention.mean(dim=(1, 2))

            def norm(x):
                return x / (
                    x.sum(dim=-1, keepdim=True) + 1e-12
                )

            weights = {
                "v8a": (0.50, 0.25, 0.25),
                "v8b": (0.60, 0.20, 0.20),
                "v8c": (0.40, 0.30, 0.30)
            }

            a, b, c = weights[score_mode]

            importance = (
                a * norm(qmax)
                + b * norm(qmean)
                + c * norm(recent_importance)
            )

        else:
            raise ValueError(f"Unknown score mode: {score_mode}")


        importance = F.max_pool1d(
            importance.unsqueeze(1),
            kernel_size=kernel_size,
            stride=1,
            padding=kernel_size // 2,
        ).squeeze(1)[0]

        original_candidates = torch.where(original_mask)[0]

        quota = min(original_quota, len(original_candidates))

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
