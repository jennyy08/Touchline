import cv2
import numpy as np
from juggling.appearance import AppearanceBridge
from juggling.config import Config


def scene(x=60, y=60, blur=False, visible=True):
    image = np.full((200, 220, 3), 235, np.uint8)
    if visible:
        # Fixed textured object: correspondence, not color thresholding.
        texture = np.random.default_rng(42).integers(30, 220, (40, 40), dtype=np.uint8)
        texture = cv2.GaussianBlur(texture, (3, 3), 0)
        image[y:y+40, x:x+40] = texture[:, :, None]
        if blur:
            image = cv2.GaussianBlur(image, (3, 3), 0)
    return image


def seeded(conservative=False):
    bridge = AppearanceBridge(Config(), conservative=conservative)
    bridge.propose(0, scene(), [])
    bridge.accept(0, {'status': 'observed', 'source': 'detector', 'box': [60,60,100,100]})
    return bridge


def test_image_match_recovers_motion_and_blur_without_detector():
    proposal = seeded().propose(.033, scene(68, 75, blur=True), [])
    assert len(proposal) == 1
    assert proposal[0]['source'] == 'appearance'
    assert np.allclose(proposal[0]['box'], [68,75,108,115], atol=2)


def test_blank_frame_cannot_become_an_observation():
    assert seeded().propose(.033, scene(visible=False), []) == []


def test_appearance_cannot_extend_itself_indefinitely():
    bridge = seeded()
    for i in range(1, 8):
        t = i * .033
        proposal = bridge.propose(t, scene(), [])
        assert proposal
        bridge.accept(t, {'status': 'observed', 'source': 'appearance', 'box': proposal[0]['box']})
    assert bridge.propose(.27, scene(), []) == []


def test_long_frame_gap_requires_detector_reacquisition():
    assert seeded().propose(.2, scene(), []) == []


def test_good_detector_box_is_not_overridden():
    detections = [{'box': [68,75,108,115], 'score': .7}]
    assert seeded().propose(.033, scene(68,75), detections) == detections


def test_inflated_box_is_repaired_only_with_image_agreement():
    detections = [{'box': [65,70,115,135], 'score': .4}]
    result = seeded().propose(.033, scene(68,75), detections)
    assert result[0]['source'] == 'appearance'
    assert np.allclose(result[0]['box'], [68,75,108,115], atol=2)


def test_no_template_without_a_detector_anchor():
    assert AppearanceBridge(Config()).propose(0, scene(), []) == []


def test_same_background_color_with_different_texture_is_rejected():
    image = scene(visible=False)
    texture = np.random.default_rng(999).integers(30, 220, (40,40), dtype=np.uint8)
    image[60:100,60:100] = cv2.GaussianBlur(texture, (3,3), 0)[:, :, None]
    assert seeded().propose(.033, image, []) == []


def test_edge_observation_clears_template_until_interior_detector_returns():
    bridge = seeded()
    bridge.propose(.033, scene(0, 60), [])
    bridge.accept(.033, {'status': 'observed', 'source': 'detector', 'box': [0,60,40,100]})
    assert bridge.propose(.066, scene(10,60), []) == []
    bridge.accept(.066, {'status': 'observed', 'source': 'detector', 'box': [10,60,50,100]})
    assert bridge.propose(.099, scene(15,60), [])


def test_appearance_at_top_edge_cannot_seed_another_match():
    bridge = seeded()
    bridge.propose(.033, scene(60,0), [])
    bridge.accept(.033, {'status': 'observed', 'source': 'appearance', 'box': [60,0,100,40]})
    assert bridge.propose(.066, scene(60,10), []) == []


def test_parallel_motion_along_edge_preserves_image_evidence():
    bridge = AppearanceBridge(Config())
    bridge.propose(0, scene(177,60), [])
    bridge.accept(0, {'status':'observed','source':'detector','box':[177,60,217,100]})
    bridge.propose(.033, scene(178,70), [])
    bridge.accept(.033, {'status':'observed','source':'detector','box':[178,70,218,110]})
    proposal = bridge.propose(.066, scene(178,80), [])
    assert proposal and proposal[0]['source'] == 'appearance'
    assert np.allclose(proposal[0]['box'], [178,80,218,120], atol=2)


def test_diagonal_exit_does_not_reseed_background_template():
    bridge = AppearanceBridge(Config())
    bridge.propose(0, scene(8,60), [])
    bridge.accept(0, {'status':'observed','source':'detector','box':[8,60,48,100]})
    bridge.propose(.033, scene(0,90), [])
    bridge.accept(.033, {'status':'observed','source':'detector','box':[0,90,40,130]})
    assert bridge.propose(.066, scene(5,100), []) == []


def test_appearance_match_cannot_jump_to_distant_impostor():
    bridge = seeded(conservative=True)
    assert bridge.propose(.033, scene(110, 60), []) == []


def test_appearance_matches_keep_detector_anchored_template_size():
    bridge = seeded(conservative=True)
    first = bridge.propose(.033, scene(68, 60), [])[0]
    bridge.accept(.033, {'status': 'observed', 'source': 'appearance', 'box': first['box']})
    assert bridge.template.shape == (40, 40)
    second = bridge.propose(.066, scene(76, 60), [])[0]
    bridge.accept(.066, {'status': 'observed', 'source': 'appearance', 'box': second['box']})
    assert bridge.template.shape == (40, 40)


def test_conservative_bridge_does_not_resume_after_missing_match():
    bridge = seeded(conservative=True)
    assert bridge.propose(.033, scene(visible=False), []) == []
    assert bridge.propose(.067, scene(80, 60), []) == []


def test_existing_juggling_bridge_can_still_match_after_one_missing_frame():
    bridge = seeded()
    assert bridge.propose(.067, scene(68, 60), [])


def test_low_texture_hit_clears_old_template_instead_of_misaligning_it():
    bridge = seeded()
    bridge.propose(.033, scene(visible=False), [])
    bridge.accept(.033, {'status':'observed','source':'detector','box':[70,60,110,100]})
    assert bridge.propose(.066, scene(70,60), []) == []
