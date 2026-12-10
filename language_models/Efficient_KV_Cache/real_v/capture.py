import torch
from transformers.models.qwen2_5_vl import modeling_qwen2_5_vl as qwen


class REALVAttentionCapture:
    """
    Capture post-RoPE query and key tensors during Qwen prefill.
    Intended for one GPU inference experiment at a time.
    """

    def __init__(self):
        self.captured = {}
        self.original_forward = None

    def install(self):
        if self.original_forward is not None:
            return

        self.original_forward = qwen.apply_multimodal_rotary_pos_emb

        def capture_rotary(q, k, cos, sin, mrope_section):
            rotated_q, rotated_k = self.original_forward(
                q, k, cos, sin, mrope_section
            )

            # Capture the actual query/key tensors used after multimodal RoPE.
            if rotated_q.shape[-2] > 1:
                self.captured[len(self.captured)] = (
                    rotated_q.detach(),
                    rotated_k.detach(),
                )

            return rotated_q, rotated_k

        qwen.apply_multimodal_rotary_pos_emb = capture_rotary

    def uninstall(self):
        if self.original_forward is not None:
            qwen.apply_multimodal_rotary_pos_emb = self.original_forward
            self.original_forward = None

    def clear(self):
        self.captured.clear()
