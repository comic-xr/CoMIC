import os, sys, json, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import torch
from PIL import Image
from streamkv import CacheConfig, StreamingVLM
from streamkv.quant import quantize, dequantize
from tests.tiny import tiny_model

torch.set_grad_enabled(False)


def make_img(seed):
    g = torch.Generator().manual_seed(seed)
    return Image.fromarray((torch.rand(84, 112, 3, generator=g) * 255).byte().numpy())


def test_quant():
    x = torch.randn(50, 32)
    for b, tol in ((8, 0.03), (4, 0.5)):
        err = (dequantize(quantize(x, b), torch.float32) - x).abs().max().item()
        assert err < tol, (b, err)


def test_matches_hf_forward():
    """Our decoder loop + M-RoPE must reproduce HF logits exactly (full cache)."""
    m, proc = tiny_model()
    eng = StreamingVLM(model=m, processor=proc, device="cpu", dtype=torch.float32,
                       frame_size=(112, 84), cache_cfg=CacheConfig(mode="full"))
    eng.start()
    img = make_img(1)
    eng.ingest_frame(img, timestamp=0.0)
    q_ids = eng._encode_text("\nQuestion: hi<|im_end|>\n<|im_start|>assistant\n")
    h = eng._forward(eng._embed_ids(q_ids), eng._text_pos(len(q_ids)), observe=False)
    ours = eng.lm_head(h[-1:]).float()

    # same sequence through HF
    sys_ids = eng._encode_text(f"<|im_start|>system\n{eng.system_prompt}<|im_end|>\n<|im_start|>user\nLive video begins.")
    pre = eng._encode_text("\n[0.0s] ")
    out = proc.image_processor(images=[img.resize((112, 84))], return_tensors="pt")
    n_img = int(out["image_grid_thw"].prod()) // 4
    ids = sys_ids + pre + [292] + [290] * n_img + [293] + q_ids
    input_ids = torch.tensor([ids])
    mm = (input_ids == 290).int()
    hf = m(input_ids=input_ids, pixel_values=out["pixel_values"], image_grid_thw=out["image_grid_thw"],
           mm_token_type_ids=mm, attention_mask=torch.ones_like(input_ids)).logits[:, -1].float()
    diff = (hf - ours).abs().max().item()
    print("max |logit diff| vs HF:", diff)
    assert diff < 1e-3, diff


def run_stream(mode, n_frames=12, budget=24, scores=None, **kw):
    m, proc = tiny_model()
    cfg = CacheConfig(mode=mode, budget_per_head=budget, window=8, **kw)
    eng = StreamingVLM(model=m, processor=proc, device="cpu", dtype=torch.float32,
                       frame_size=(112, 84), cache_cfg=cfg, head_scores=scores)
    for i in range(n_frames):
        st = eng.ingest_frame(make_img(i), timestamp=i * 0.5)
    mark = eng.cache.mark(); kv_before = eng.cache.kv_mb()
    ans = eng.ask("what?", max_new_tokens=5)
    assert eng.cache.mark() == mark and abs(eng.cache.kv_mb() - kv_before) < 1e-9, "rollback failed"
    return eng, st, ans


def write_scores(path, L=3, H=4):
    torch.manual_seed(3)
    json.dump({f"{l}-{h}": [float(torch.rand(1))] for l in range(L) for h in range(H)}, open(path, "w"))


def test_modes_memory():
    with tempfile.TemporaryDirectory() as d:
        sp = os.path.join(d, "s.json"); write_scores(sp)
        res = {}
        for mode in ("full", "uniform", "real", "real_quant", "real_stream"):
            eng, st, ans = run_stream(mode, scores=sp if mode.startswith("real") else None)
            res[mode] = st
            print(f"{mode:12s} kv={st['kv_mb']*1024:8.1f} KB  full={st['full_kv_mb']*1024:8.1f} KB  "
                  f"kept={st['retained_total']:5d}  ans={ans['answer']!r}")
        assert res["uniform"]["kv_mb"] < res["full"]["kv_mb"]
        assert res["real_quant"]["kv_mb"] < res["real"]["kv_mb"]
        # REAL gives different budgets to different heads, uniform does not
        assert len(set(sum(res["real"]["capacity"], []))) > 1
        assert len(set(sum(res["uniform"]["capacity"], []))) == 1


def test_adaptive_controller_shrinks():
    with tempfile.TemporaryDirectory() as d:
        sp = os.path.join(d, "s.json"); write_scores(sp)
        eng, st, _ = run_stream("real_stream", n_frames=16, budget=64, scores=sp, max_kv_mb=0.36, min_budget=4)
        print("adaptive:", st["kv_mb"] * 1024, "KB, budget", st["budget"], eng.cache.events[-3:])
        assert st["budget"] < 64
        assert st["kv_mb"] <= 0.36 * 1.05


def test_recorder():
    from streamkv.engine import Recorder
    m, proc = tiny_model()
    eng = StreamingVLM(model=m, processor=proc, device="cpu", dtype=torch.float32,
                       frame_size=(112, 84), cache_cfg=CacheConfig(mode="full"))
    for i in range(4):
        eng.ingest_frame(make_img(i))
    a, b, _ = eng.frame_spans[1]
    rec = Recorder({"answer": [(a, b)]}, eng.L, eng.Hq)
    eng.ask("x", max_new_tokens=3, recorder=rec)
    assert rec.mass["answer"].sum() > 0


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            print("==", name); fn()
    print("ALL TESTS PASSED")
