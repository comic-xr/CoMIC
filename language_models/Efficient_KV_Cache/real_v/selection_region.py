import torch
from real_v.selection import select_real_v_kv


def select_region_aware_kv(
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
):
    """
    Experimental region-aware KV retention.

    Preserve the recent window and prioritize original-image
    positions among the older retained tokens.

    Assumes image tokens are flattened in row-major grid order.
    """

    _, kv_heads, seq_len, _ = key_states.shape

    if seq_len <= capacity:
        return select_real_v_kv(
            query_states, key_states, value_states,
            capacity=capacity, window_size=window_size
        )

    _, _, baseline_indices = select_real_v_kv(
        query_states, key_states, value_states,
        capacity=capacity, window_size=window_size
    )

    older_end = seq_len - window_size
    older_slots = capacity - window_size

    boundary = grid_cols * original_width / canvas_width

    def is_original(pos):
        if not (image_start <= pos <= image_end):
            return False
        col = (pos - image_start) % grid_cols
        return col + 1 <= boundary

    original_positions = [
        pos for pos in range(older_end)
        if is_original(pos)
    ]

    selected_per_head = []

    for head in range(kv_heads):
        baseline = baseline_indices[head].tolist()
        baseline_older = [
            pos for pos in baseline if pos < older_end
        ]

        selected_original = [
            pos for pos in baseline_older if is_original(pos)
        ]

        # Preserve baseline-selected original positions first.
        selected = list(selected_original)

        # Fill the original-region quota if necessary.
        if len(selected) < original_quota:
            selected_set = set(selected)
            candidates = [
                pos for pos in original_positions
                if pos not in selected_set
            ]

            # Initial deterministic control: spatially spaced positions.
            needed = min(
                original_quota - len(selected),
                len(candidates)
            )

            if needed:
                chosen = [
                    candidates[min(
                        len(candidates) - 1,
                        int((i + 0.5) * len(candidates) / needed)
                    )]
                    for i in range(needed)
                ]
                selected.extend(chosen)

        # Use remaining slots for baseline-selected positions.
        selected_set = set(selected)
        for pos in baseline_older:
            if len(selected) >= older_slots:
                break
            if pos not in selected_set:
                selected.append(pos)
                selected_set.add(pos)

        # Defensive fallback if slots remain.
        for pos in range(older_end):
            if len(selected) >= older_slots:
                break
            if pos not in selected_set:
                selected.append(pos)
                selected_set.add(pos)

        selected = sorted(selected[:older_slots])
        recent = list(range(older_end, seq_len))
        indices = torch.tensor(
            selected + recent,
            dtype=torch.long,
            device=key_states.device
        )
        selected_per_head.append(indices)

    indices = torch.stack(selected_per_head, dim=0)

    compressed_k = torch.cat([
        key_states[:, h:h+1, indices[h], :]
        for h in range(kv_heads)
    ], dim=1)

    compressed_v = torch.cat([
        value_states[:, h:h+1, indices[h], :]
        for h in range(kv_heads)
    ], dim=1)

    return compressed_k, compressed_v, indices
