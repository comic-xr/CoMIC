"""Tiny random Qwen2.5-VL + stub tokenizer, so tests run on CPU without downloads."""
import torch
from transformers import Qwen2_5_VLConfig, Qwen2_5_VLForConditionalGeneration
try:
    from transformers import Qwen2VLImageProcessor
except ImportError:
    from transformers.models.qwen2_vl.image_processing_qwen2_vl import Qwen2VLImageProcessor


class StubTok:
    eos_token_id = 2
    special = {"<|im_end|>": 2, "<|endoftext|>": 3, "<|im_start|>": 4}

    def encode(self, text, add_special_tokens=False):
        ids, i = [], 0
        while i < len(text):
            for s, v in self.special.items():
                if text.startswith(s, i):
                    ids.append(v); i += len(s); break
            else:
                ids.append(10 + (ord(text[i]) % 150)); i += 1
        return ids

    def decode(self, ids, skip_special_tokens=True):
        return "".join(chr(97 + (i % 26)) for i in ids)

    def convert_tokens_to_ids(self, t):
        return self.special.get(t, -1)


class StubProc:
    def __init__(self):
        self.tokenizer = StubTok()
        self.image_processor = Qwen2VLImageProcessor()


def tiny_model(seed=0):
    torch.manual_seed(seed)
    text = dict(hidden_size=128, intermediate_size=256, num_hidden_layers=3, num_attention_heads=4,
                num_key_value_heads=2, vocab_size=300, max_position_embeddings=4096,
                rope_scaling={"type": "mrope", "mrope_section": [4, 6, 6]},
                rope_parameters={"rope_type": "default", "rope_theta": 10000.0, "mrope_section": [4, 6, 6]})
    vision = dict(depth=2, hidden_size=64, out_hidden_size=128, num_heads=4, intermediate_size=128,
                  patch_size=14, spatial_merge_size=2, temporal_patch_size=2, window_size=112,
                  fullatt_block_indexes=[1], in_chans=3)
    cfg = Qwen2_5_VLConfig(text_config=text, vision_config=vision, image_token_id=290,
                           video_token_id=291, vision_start_token_id=292, vision_end_token_id=293)
    m = Qwen2_5_VLForConditionalGeneration(cfg).float().eval()
    return m, StubProc()
