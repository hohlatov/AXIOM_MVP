
from app.geometry_grader import grade_geometry, extract_requirements


def ai_geometry(points=None, segments=None, angles=None, constraints=None):
    return {
        "ai": {
            "points": points or [],
            "segments": segments or [],
            "angles": angles or [],
            "constraints": constraints or [],
            "triangles": [],
        }
    }


def test_circle_chord_core_facts():
    ref = {
        "type": "geometry_solution_diagram",
        "shape": "circle_chord_central_angle",
        "annotations": [
            {"angle": "AOB", "angle_deg": 60},
            {"segment": "AB", "label": "?"},
            {"construction": "OM_perpendicular_AB"},
        ],
    }
    student = ai_geometry(
        points=[{"label":"A"},{"label":"O"},{"label":"B"},{"label":"M"}],
        segments=[
            {"name":"AB"}, {"name":"AM"}, {"name":"BM"}, {"name":"OM"}
        ],
        angles=[{"name":"∠AOB","vertex":"O","measure":"60"}],
        constraints=[{"type":"perpendicular","objects":["AB","OM"]}],
    )
    r = grade_geometry(ref, student)
    assert r.status == "correct"
    assert r.coverage >= .8


def test_regular_polygon_without_equal_angle_marks_reports_missing_fact():
    ref = {
        "construction": ["AC", "BD"],
        "annotations": [
            {"equal_segments": [["AB","BC"],["BC","CD"]]},
            {"equal_angles": ["ABC","BCD"]},
        ],
    }
    student = ai_geometry(
        segments=[{"name":"AC"},{"name":"BD"},{"name":"AB"},{"name":"BC"},{"name":"CD"}],
        constraints=[
            {"type":"equal_length","objects":["AB","BC","CD"]}
        ],
    )
    r = grade_geometry(ref, student)
    assert r.coverage > .5
    assert any("равенство углов" in x.lower() for x in r.missing)


def test_center_perpendicular_side():
    ref = {
        "construction":["OA","OB","OM"],
        "midpoint":"M",
        "annotations":[
            {"equal_segments":[["AM","MB"]]},
            {"right_angle":{"vertex":"M","segments":["OM","AB"]}},
        ],
    }
    student = ai_geometry(
        points=[{"label":"A"},{"label":"B"},{"label":"O"},{"label":"M"}],
        segments=[
            {"name":"AO"},{"name":"BO"},{"name":"MO"},{"name":"AM"},{"name":"BM"},{"name":"AB"}
        ],
        angles=[{"name":"∠OMB","vertex":"M","right_angle":True}],
        constraints=[{"type":"equal_length","objects":["AM","BM"]}],
    )
    r = grade_geometry(ref, student)
    assert r.status == "correct"


def test_missing_geometry_is_incorrect():
    ref = {"construction":["AB"],"annotations":[{"right_angles":["A"]}]}
    r = grade_geometry(ref, None)
    assert r.status == "incorrect"
    assert r.coverage == 0


def test_segment_length():
    ref = {"annotations":[{"segment":"BC","length":6}]}
    student = ai_geometry(segments=[{"name":"BC","length":"6"}])
    r = grade_geometry(ref, student)
    assert r.status == "correct"


def test_equal_angle_group_is_checked():
    ref = {
        "annotations": [
            {"equal_angles": ["ABC", "BCD"]}
        ]
    }
    student = ai_geometry(
        constraints=[
            {"type":"equal_angle","objects":["ABC","BCD"],"mark_count":1}
        ]
    )
    r = grade_geometry(ref, student)
    assert r.status == "correct"
    assert r.coverage == 1.0


def test_wrong_equal_angle_group_is_missing():
    ref = {
        "annotations": [
            {"equal_angles": ["ABC", "BCD"]}
        ]
    }
    student = ai_geometry(
        constraints=[
            {"type":"equal_angle","objects":["ABC","CDE"],"mark_count":1}
        ]
    )
    r = grade_geometry(ref, student)
    assert r.status == "incorrect"
    assert r.coverage == 0.0
