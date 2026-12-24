"""Camera coordinates use right, down, forward."""

import cv2 as cv
import numpy as np


def rotation(vector):
    return cv.Rodrigues(np.asarray(vector, dtype=float).reshape(3))[0]


def blend(a, b, weight):
    """Short arc interpolation on SO(3), without averaging Euler angles."""
    return a @ rotation(cv.Rodrigues(a.T @ b)[0] * weight)
