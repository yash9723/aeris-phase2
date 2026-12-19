"""R2.4: flow arrows show crowd movement relative to the ground, not drone drift."""
import cv2
import numpy as np
import pytest

from vision_worker import flow_arrows


@pytest.mark.req("R2.4")
def test_arrows_follow_the_moving_group_and_ignore_camera_drift():
    rng = np.random.default_rng(0)
    base = cv2.GaussianBlur(rng.integers(0, 255, (108 + 20, 192 + 20), dtype=np.uint8), (3, 3), 0)
    prev = base[10:118, 10:202].copy()
    nxt = base[7:115, 10:202].copy()                    # whole frame drifts 3 px (drone)
    nxt[:54, :64] = base[7:61, 4:68]                    # top-left group also walks 6 px right
    arrows, _ = flow_arrows(prev, nxt)
    group = [a for a in arrows if a[0] < 1 / 3 and a[1] < 0.5]
    rest = [a for a in arrows if not (a[0] < 1 / 3 and a[1] < 0.5)]
    assert group and rest
    assert all(dx * 192 > 3 for _, _, dx, _ in group)                      # walking right, ~6 px
    assert all(abs(dx * 192) < 1.5 and abs(dy * 108) < 1.5 for _, _, dx, dy in rest)  # drift removed
