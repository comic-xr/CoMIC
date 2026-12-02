"""Live demo: a VLM watches your webcam (or a video file) forever with bounded KV memory.

    python app.py --scores head_scores/Qwen2.5-VL-3B-Instruct_video_infsc.json
    python app.py --scores ... --video demo.mp4        # play a file as if it were live
    python app.py --scores ... --share                 # public link (e.g. from Colab)

Open the printed URL, press "Start stream", ask questions any time.
Drag "GPU memory limit" down while it runs to show the cache adapting live.
"""
import argparse
import threading
import time
from collections import deque

import gradio as gr
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

from streamkv import CacheConfig, StreamingVLM

MODE_LABELS = {
    "Full cache (no compression)": "full",
    "Uniform eviction (SnapKV-style)": "uniform",
    "REAL budgets": "real",
    "REAL budgets + mixed precision": "real_quant",
    "REAL budgets + precision + memory-adaptive (ours)": "real_stream",
}
INK, MUTED, OURS, FULL = "#1f2a37", "#8a94a3", "#0f7b6c", "#c2410c"


class LiveSession:
    def __init__(self, engine: StreamingVLM, video_path=None):
        self.eng = engine
        self.video_path = video_path
        self.lock = threading.Lock()
        self.latest = None            # newest webcam frame (PIL)
        self.display = None           # frame to show in video mode
        self.running = False
        self.fps = 1.0
        self.t_start = None
        self.history = deque(maxlen=2000)
        self.log = deque(maxlen=8)
        threading.Thread(target=self._worker, daemon=True).start()

    # ---------------------------------------------------------------- ingestion
    def _frames(self):
        if self.video_path:
            import cv2
            cap = cv2.VideoCapture(self.video_path)
            vid_fps = cap.get(cv2.CAP_PROP_FPS) or 30
            idx = 0
            while self.running:
                ok, fr = cap.read()
                if not ok:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0); continue    # loop the file
                idx += 1
                if idx % max(1, int(round(vid_fps / self.fps))):
                    continue
                img = Image.fromarray(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB))
                self.display = img
                yield img
        else:
            while self.running:
                if self.latest is not None:
                    img, self.latest = self.latest, None
                    yield img
                else:
                    time.sleep(0.02)

    def _worker(self):
        while True:
            if not self.running:
                time.sleep(0.1); continue
            next_t = time.time()
            for img in self._frames():
                wait = next_t - time.time()
                if wait > 0:
                    time.sleep(wait)
                next_t = time.time() + 1.0 / self.fps
                with self.lock:
                    st = self.eng.ingest_frame(img, timestamp=time.time() - self.t_start)
                self.history.append(dict(frame=st["frames"], kv=st["kv_mb"], full=st["full_kv_mb"],
                                         limit=self.eng.cache_cfg.max_kv_mb or np.nan))
                for e in self.eng.cache.events:
                    self.log.appendleft(e)
                self.eng.cache.events.clear()

    # ---------------------------------------------------------------- controls
    def start(self, mode_label, budget, limit, fps):
        with self.lock:
            cfg = CacheConfig(mode=MODE_LABELS[mode_label], budget_per_head=int(budget),
                              max_kv_mb=float(limit) if limit else None)
            self.eng.reset(cfg)
            self.history.clear(); self.log.clear()
        self.fps = float(fps)
        self.t_start = time.time()
        self.running = True
        return "Streaming. Ask a question whenever you like."

    def stop(self):
        self.running = False
        return "Stopped. The cache is kept, so you can still ask questions."

    def set_limit(self, limit):
        self.eng.cache_cfg.max_kv_mb = float(limit) if limit else None
        self.eng.cache.cfg.max_kv_mb = self.eng.cache_cfg.max_kv_mb

    def set_fps(self, fps):
        self.fps = float(fps)

    def ask(self, question):
        if not question.strip():
            return "Type a question first.", ""
        with self.lock:
            out = self.eng.ask(question, max_new_tokens=96)
        c = self.eng.cache
        kept = c.retained().sum().item() / max(c.logical_len * c.L * c.Hkv, 1)
        meta = (f"First token in {out['ttft_s']*1000:.0f} ms, {out['tok_per_s']:.1f} tokens/s. "
                f"Answered from {kept:.0%} of the {c.logical_len:,} tokens seen so far.")
        return out["answer"], meta

    # ---------------------------------------------------------------- views
    def stats_md(self):
        c = self.eng.cache
        if c.logical_len == 0:
            return "Press **Start stream** to begin."
        full, kv = c.full_kv_mb(), c.kv_mb()
        t = self.eng.timings
        return (f"**{self.eng.frames_seen} frames** watched, {c.logical_len:,} tokens seen  \n"
                f"KV cache: **{kv:,.1f} MB** (a full cache would be {full:,.1f} MB, "
                f"{full / max(kv, 1e-9):.1f}× more)  \n"
                f"Average budget per head: {c.budget:.0f} tokens  \n"
                f"Last frame took {t.get('frame_s', 0)*1000:.0f} ms ({t.get('frame_tokens', 0)} tokens)"
                + ("\n\n" + "\n".join(f"- {e}" for e in self.log) if self.log else ""))

    def memory_plot(self):
        fig, ax = plt.subplots(figsize=(6, 2.8), dpi=110)
        h = list(self.history)
        if h:
            x = [r["frame"] for r in h]
            ax.plot(x, [r["full"] for r in h], color=FULL, lw=1.6, ls="--", label="Full cache")
            ax.plot(x, [r["kv"] for r in h], color=OURS, lw=2.2, label="This run")
            lim = [r["limit"] for r in h]
            if not all(np.isnan(lim)):
                ax.plot(x, lim, color=MUTED, lw=1, ls=":", label="Memory limit")
            ax.legend(frameon=False, fontsize=8, loc="upper left")
        ax.set_xlabel("frames", color=INK); ax.set_ylabel("KV cache (MB)", color=INK)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.grid(alpha=.25)
        fig.tight_layout()
        return fig

    def heads_plot(self):
        c = self.eng.cache
        fig, axs = plt.subplots(1, 2, figsize=(6, 3.4), dpi=110)
        ret = c.retained().numpy()
        im = axs[0].imshow(ret, aspect="auto", cmap="YlGnBu")
        axs[0].set_title("Entries kept per head", fontsize=9, color=INK)
        fig.colorbar(im, ax=axs[0], fraction=.046)
        bits = c.bits.numpy()
        cmap = matplotlib.colors.ListedColormap(["#f2c14e", "#8ecae6", "#0f7b6c"])
        norm = matplotlib.colors.BoundaryNorm([0, 6, 12, 20], 3)
        im2 = axs[1].imshow(bits, aspect="auto", cmap=cmap, norm=norm)
        axs[1].set_title("Precision per head", fontsize=9, color=INK)
        cb = fig.colorbar(im2, ax=axs[1], fraction=.046, ticks=[3, 9, 16])
        cb.ax.set_yticklabels(["int4", "int8", "fp16"])
        for a in axs:
            a.set_xlabel("KV head", fontsize=8); a.set_ylabel("layer", fontsize=8)
            a.tick_params(labelsize=7)
        fig.tight_layout()
        return fig

    def tick(self):
        figs = (self.memory_plot(), self.heads_plot())
        out = (self.display if self.video_path else gr.update(), self.stats_md(), *figs)
        plt.close("all")
        return out


def build_ui(sess: LiveSession):
    theme = gr.themes.Base(primary_hue="teal", neutral_hue="slate",
                           font=[gr.themes.GoogleFont("IBM Plex Sans"), "system-ui", "sans-serif"])
    with gr.Blocks(title="Live video with bounded KV memory") as ui:
        gr.Markdown(f"## Live video, bounded memory\n{sess.eng.model_id or 'VLM'} keeps watching while the "
                    "KV cache stays within budget. Heads that reason well get more room and higher precision.")
        with gr.Row():
            with gr.Column(scale=5):
                if sess.video_path:
                    view = gr.Image(label="Video (played as a live stream)", interactive=False)
                else:
                    view = gr.Image(sources=["webcam"], streaming=True, type="pil", label="Webcam")
                    view.stream(lambda im: setattr(sess, "latest", im), inputs=view, outputs=None,
                                stream_every=0.25)
                with gr.Row():
                    mode = gr.Dropdown(list(MODE_LABELS), value=list(MODE_LABELS)[-1], label="Cache policy")
                    budget = gr.Slider(32, 2048, value=256, step=32, label="Tokens per head")
                with gr.Row():
                    limit = gr.Slider(0, 4096, value=0, step=16, label="GPU memory limit for KV (MB, 0 = none)")
                    fps = gr.Slider(0.25, 4, value=1, step=0.25, label="Frames per second")
                with gr.Row():
                    start = gr.Button("Start stream", variant="primary")
                    stop = gr.Button("Stop")
                status = gr.Markdown()
            with gr.Column(scale=5):
                q = gr.Textbox(label="Ask about the video", placeholder="What was I holding a minute ago?")
                ask = gr.Button("Ask", variant="primary")
                ans = gr.Textbox(label="Answer", lines=3, interactive=False)
                meta = gr.Markdown()
                stats = gr.Markdown()
                mem = gr.Plot(label="KV memory")
                heads = gr.Plot(label="Per-head budgets")

        start.click(sess.start, [mode, budget, limit, fps], status)
        stop.click(sess.stop, None, status)
        limit.release(sess.set_limit, limit, None)
        fps.release(sess.set_fps, fps, None)
        ask.click(sess.ask, q, [ans, meta])
        q.submit(sess.ask, q, [ans, meta])
        gr.Timer(1.0).tick(sess.tick, None, [view, stats, mem, heads])
    return ui, theme


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=None)
    ap.add_argument("--scores", default=None, help="INFsc json (without it, REAL modes fall back to uniform budgets)")
    ap.add_argument("--video", default=None)
    ap.add_argument("--share", action="store_true")
    ap.add_argument("--port", type=int, default=7860)
    args = ap.parse_args()
    eng = StreamingVLM(args.model, head_scores=args.scores)
    print(f"loaded {eng.model_id} on {eng.device} ({eng.dtype})")
    ui, theme = build_ui(LiveSession(eng, args.video))
    ui.queue().launch(share=args.share, server_port=args.port, theme=theme)


if __name__ == "__main__":
    main()
