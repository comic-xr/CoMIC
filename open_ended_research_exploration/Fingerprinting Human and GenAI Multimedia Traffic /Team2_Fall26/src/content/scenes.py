import numpy as np

from src.common.errors import ProjectError

WORDS = [
    "network", "bandwidth", "latency", "packet", "stream", "codec", "frame", "bitrate",
    "glasses", "camera", "wireless", "session", "adaptive", "quality", "buffer", "jitter",
    "capacity", "endpoint", "signal", "payload", "timestamp", "sequence", "measure", "report",
]


def vertical_gradient(height, width, top, bottom):
    ramp = np.linspace(0.0, 1.0, height)[:, None, None]
    top = np.array(top, dtype=np.float32)[None, None, :]
    bottom = np.array(bottom, dtype=np.float32)[None, None, :]
    column = top * (1 - ramp) + bottom * ramp
    return np.repeat(column, width, axis=1).astype(np.uint8)


class LowMotionScene:
    def __init__(self, cv2, width, height, fps, seed):
        self.cv2 = cv2
        self.width = width
        self.height = height
        self.fps = fps
        self.background = vertical_gradient(height, width, (120, 110, 100), (70, 60, 55))
        shoulders_center = (width // 2, int(height * 1.02))
        cv2.ellipse(
            self.background,
            shoulders_center,
            (int(width * 0.30), int(height * 0.38)),
            0,
            180,
            360,
            (60, 70, 140),
            -1,
            cv2.LINE_AA,
        )

    def render(self, index):
        cv2 = self.cv2
        frame = self.background.copy()
        seconds = index / self.fps
        center_x = int(self.width / 2 + 3 * np.sin(2 * np.pi * seconds / 6.0))
        center_y = int(self.height * 0.45 + 4 * np.sin(2 * np.pi * seconds / 4.0))
        face = (int(self.width * 0.12), int(self.height * 0.26))
        cv2.ellipse(frame, (center_x, center_y), face, 0, 0, 360, (150, 175, 215), -1, cv2.LINE_AA)
        cv2.ellipse(
            frame,
            (center_x, center_y - int(face[1] * 0.55)),
            (int(face[0] * 1.05), int(face[1] * 0.55)),
            0,
            180,
            360,
            (30, 35, 45),
            -1,
            cv2.LINE_AA,
        )
        blink = (seconds % 4.0) < 0.15
        eye_height = 2 if blink else int(face[1] * 0.08)
        for side in (-1, 1):
            cv2.ellipse(
                frame,
                (center_x + side * int(face[0] * 0.4), center_y - int(face[1] * 0.1)),
                (int(face[0] * 0.14), max(1, eye_height)),
                0,
                0,
                360,
                (40, 40, 40),
                -1,
                cv2.LINE_AA,
            )
        mouth_open = int(2 + 5 * (0.5 + 0.5 * np.sin(2 * np.pi * seconds * 1.7)))
        cv2.ellipse(
            frame,
            (center_x, center_y + int(face[1] * 0.45)),
            (int(face[0] * 0.3), mouth_open),
            0,
            0,
            360,
            (60, 60, 150),
            -1,
            cv2.LINE_AA,
        )
        return frame


class HighMotionScene:
    def __init__(self, cv2, width, height, fps, seed):
        self.cv2 = cv2
        self.width = width
        self.height = height
        self.fps = fps
        self.seed = seed
        rng = np.random.default_rng(seed)
        noise = rng.integers(0, 256, size=(height, width, 3), dtype=np.uint8)
        noise = cv2.GaussianBlur(noise, (0, 0), 2.0)
        yy, xx = np.mgrid[0:height, 0:width]
        checker = (((yy // 24) + (xx // 24)) % 2 * 90).astype(np.uint8)[:, :, None]
        self.texture = cv2.add(noise, np.repeat(checker, 3, axis=2))
        count = 40
        self.positions = rng.uniform([0, 0], [width, height], size=(count, 2))
        self.velocities = rng.uniform(-14, 14, size=(count, 2))
        self.sizes = rng.integers(14, 60, size=count)
        self.colors = rng.integers(40, 256, size=(count, 3))
        self.kinds = rng.integers(0, 3, size=count)

    def shape_position(self, index, shape):
        raw = self.positions[shape] + self.velocities[shape] * index
        span = np.array([self.width, self.height], dtype=np.float64)
        wrapped = np.mod(raw, 2 * span)
        return np.where(wrapped > span, 2 * span - wrapped, wrapped)

    def render(self, index):
        cv2 = self.cv2
        frame = np.roll(self.texture, (index * 3, index * 7), axis=(0, 1)).copy()
        for shape in range(len(self.sizes)):
            x, y = self.shape_position(index, shape)
            color = tuple(int(c) for c in self.colors[shape])
            size = int(self.sizes[shape])
            kind = int(self.kinds[shape])
            if kind == 0:
                cv2.circle(frame, (int(x), int(y)), size, color, -1, cv2.LINE_AA)
            elif kind == 1:
                cv2.rectangle(frame, (int(x) - size, int(y) - size), (int(x) + size, int(y) + size), color, -1)
            else:
                angle = index * 0.15 + shape
                points = np.array(
                    [
                        [x + size * np.cos(angle + k * 2.094), y + size * np.sin(angle + k * 2.094)]
                        for k in range(3)
                    ],
                    dtype=np.int32,
                )
                cv2.fillPoly(frame, [points], color, cv2.LINE_AA)
        center = (self.width // 2, self.height // 2)
        for ring in range(1, 9):
            angle = index * 4 + ring * 20
            radius = ring * min(self.width, self.height) // 20
            end = (
                int(center[0] + radius * np.cos(np.radians(angle))),
                int(center[1] + radius * np.sin(np.radians(angle))),
            )
            cv2.line(frame, center, end, (255, 255, 255), 2, cv2.LINE_AA)
            cv2.circle(frame, center, radius, (0, 0, 0), 1, cv2.LINE_AA)
        rng = np.random.default_rng(self.seed + index + 1)
        band_height = self.height // 6
        grain = rng.integers(0, 80, size=(band_height, self.width, 3), dtype=np.uint8)
        frame[-band_height:, :, :] = cv2.add(frame[-band_height:, :, :], grain)
        return frame


class ScreenContentScene:
    def __init__(self, cv2, width, height, fps, seed, slide_seconds=5.0):
        self.cv2 = cv2
        self.width = width
        self.height = height
        self.fps = fps
        self.slide_seconds = slide_seconds
        self.rng = np.random.default_rng(seed)
        self.slide_height = int(height * 0.6)
        self.pane_height = height - self.slide_height
        self.line_height = max(18, height // 28)
        self.scale = self.line_height / 36.0
        self.scroll_lines = 400
        self.scroll_canvas = self.build_scroll_canvas()
        self.scroll_pixels_per_second = self.line_height * 3
        self.slide_cache = {}

    def sentence(self, length):
        picks = self.rng.integers(0, len(WORDS), size=length)
        return " ".join(WORDS[i] for i in picks)

    def build_scroll_canvas(self):
        cv2 = self.cv2
        canvas = np.full((self.scroll_lines * self.line_height, self.width, 3), 255, dtype=np.uint8)
        for line in range(self.scroll_lines):
            text = "{:03d}  {}".format(line, self.sentence(9))
            cv2.putText(
                canvas,
                text,
                (20, (line + 1) * self.line_height - 6),
                cv2.FONT_HERSHEY_SIMPLEX,
                self.scale,
                (20, 20, 20),
                1,
                cv2.LINE_AA,
            )
        return canvas

    def build_slide(self, slide_number):
        cv2 = self.cv2
        slide = np.full((self.slide_height, self.width, 3), 245, dtype=np.uint8)
        local = np.random.default_rng(1000 + slide_number)
        cv2.rectangle(slide, (0, 0), (self.width, self.line_height * 2), (120, 60, 20), -1)
        cv2.putText(
            slide,
            "Slide {} - {}".format(slide_number + 1, WORDS[int(local.integers(0, len(WORDS)))].title()),
            (20, int(self.line_height * 1.4)),
            cv2.FONT_HERSHEY_SIMPLEX,
            self.scale * 1.6,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )
        for bullet in range(5):
            words = " ".join(WORDS[int(i)] for i in local.integers(0, len(WORDS), size=6))
            y = self.line_height * (4 + bullet * 2)
            cv2.circle(slide, (30, y - 6), 5, (120, 60, 20), -1, cv2.LINE_AA)
            cv2.putText(slide, words, (50, y), cv2.FONT_HERSHEY_SIMPLEX, self.scale * 1.2, (30, 30, 30), 1, cv2.LINE_AA)
        left = int(self.width * 0.55)
        for row in range(5):
            for col in range(4):
                x0 = left + col * int(self.width * 0.1)
                y0 = self.line_height * (3 + row * 2)
                cv2.rectangle(slide, (x0, y0), (x0 + int(self.width * 0.1), y0 + self.line_height * 2), (160, 160, 160), 1)
                cv2.putText(
                    slide,
                    str(int(local.integers(0, 9999))),
                    (x0 + 8, y0 + int(self.line_height * 1.3)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    self.scale,
                    (60, 60, 60),
                    1,
                    cv2.LINE_AA,
                )
        return slide

    def render(self, index):
        seconds = index / self.fps
        slide_number = int(seconds // self.slide_seconds)
        if slide_number not in self.slide_cache:
            self.slide_cache = {slide_number: self.build_slide(slide_number)}
        offset = int(seconds * self.scroll_pixels_per_second) % (self.scroll_canvas.shape[0] - self.pane_height)
        pane = self.scroll_canvas[offset : offset + self.pane_height]
        frame = np.vstack([self.slide_cache[slide_number], pane])
        self.cv2.line(frame, (0, self.slide_height), (self.width, self.slide_height), (0, 0, 0), 2)
        return frame


SCENE_CLASSES = {
    "low_motion": LowMotionScene,
    "high_motion": HighMotionScene,
    "screen_content": ScreenContentScene,
}


def build_scene(cv2, category, width, height, fps, seed):
    if category not in SCENE_CLASSES:
        raise ProjectError(
            "Unknown content category '{}'. Choose from: {}".format(category, ", ".join(SCENE_CLASSES))
        )
    return SCENE_CLASSES[category](cv2, width, height, fps, seed)
