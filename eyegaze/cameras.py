"""Bounded capture buffer for the inward camera."""

import time
from collections import deque
from threading import Event, Lock, Thread

import cv2 as cv


class Camera:
    def __init__(self, index, size):
        self.index = index
        self.frames = deque(maxlen=5)
        self.lock = Lock()
        self.stop = Event()
        self.error = None
        self.cap = cv.VideoCapture(index)
        if not self.cap.isOpened():
            self.cap.release()
            raise RuntimeError(
                f"Cannot open camera {index}. Check permissions and camera index."
            )
        self.cap.set(cv.CAP_PROP_FRAME_WIDTH, size[0])
        self.cap.set(cv.CAP_PROP_FRAME_HEIGHT, size[1])
        self.cap.set(cv.CAP_PROP_BUFFERSIZE, 1)
        self.thread = Thread(target=self.read, daemon=True)
        self.thread.start()

    def read(self):
        try:
            while not self.stop.is_set():
                ok, frame = self.cap.read()
                at = time.monotonic()
                if not ok or frame is None:
                    self.error = f"Camera {self.index} stopped delivering frames."
                    break
                with self.lock:
                    self.frames.append((at, frame))
        except Exception as exc:
            self.error = str(exc)
        finally:
            self.cap.release()

    def get(self, closest=None):
        if self.error:
            raise RuntimeError(self.error)
        with self.lock:
            if not self.frames:
                return None
            if closest is None:
                return self.frames[-1]
            return min(self.frames, key=lambda pair: abs(pair[0] - closest))

    def close(self):
        self.stop.set()
        self.thread.join(0.5)
