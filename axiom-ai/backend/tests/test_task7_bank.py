import json
from pathlib import Path


def task7_variants():
    data=json.loads((Path(__file__).parents[1]/"data"/"tasks_1-25.json").read_text(encoding="utf-8"))
    return [x for x in data if x.get("task_number")==7]


def test_variant_27_correct_answer_is_c():
    variants=task7_variants()
    assert len(variants)==29
    v=variants[26]
    assert v["points"][1] == [0.09,"C"]
    assert v["options"][2] == "C"
    assert v["answer"] == 3


def test_coordinate_variants_have_readable_scale():
    variants=task7_variants()
    for index in [1,2,3,4,5,6,7,8,9,10,11,12,23,27,28,29]:
        v=variants[index-1]
        assert v.get("axis_marks"), f"variant {index} has no scale"
    assert 0 in variants[8]["axis_marks"]  # variant 9
    assert 0 in variants[9]["axis_marks"]  # variant 10
    assert 1 in variants[22]["axis_marks"] # variant 23
