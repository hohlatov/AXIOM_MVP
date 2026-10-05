
import math

from app.graph_grader import grade_graph


def test_exact_parabola_matches():
    ref = {
        "functions":[{"expression":"(x-(2))^2+(4)"}],
        "key_points":[{"x":2,"y":4,"kind":"vertex"}],
    }
    student = {
        "curves":[{"type":"parabola","a":1,"b":-4,"c":8}],
        "points":[],
    }
    r = grade_graph(ref, student)
    assert r.status == "correct"
    assert r.similarity >= 0.9


def test_wrong_parabola_detected():
    ref = {"functions":[{"expression":"x^2+1"}],"key_points":[{"x":0,"y":1,"kind":"vertex"}]}
    student = {"curves":[{"type":"parabola","a":1,"b":0,"c":5}]}
    r = grade_graph(ref, student)
    assert r.status != "correct"
    assert r.similarity < 0.9


def test_hyperbola_and_open_exclusion():
    ref = {
        "functions":[{"expression":"2/x","domain_exclusions":[0,1]}],
        "key_points":[{"x":1,"y":2,"kind":"open"}],
    }
    student = {
        "curves":[
            {"type":"hyperbola","a":2,"h":0,"k":0},
            {"type":"piecewise","branches":[
                {"kind":"constant","y":100,"xMin":1,"xMax":1,"leftClosed":False,"rightClosed":False}
            ]}
        ]
    }
    r = grade_graph(ref, student)
    # x=0 is asymptote, x=1 must be open; model marks x=1 open but not x=0.
    assert r.domain_match is False


def test_piecewise_three_linear_branches():
    ref = {
        "functions":[
            {"expression":"x-0+2","restriction":"x<0"},
            {"expression":"-x+2","restriction":"0<=x<=2"},
            {"expression":"x-2+0","restriction":"x>2"},
        ],
        "key_points":[
            {"x":0,"y":2,"kind":"closed_for_middle_open_for_left"},
            {"x":2,"y":0,"kind":"closed_for_middle_open_for_right"},
        ],
    }
    student = {
        "curves":[{
            "type":"piecewise",
            "branches":[
                {"kind":"ray","a":1,"b":2,"originX":0,"direction":"left","originClosed":False},
                {"kind":"line","a":-1,"b":2,"xMin":0,"xMax":2,"leftClosed":True,"rightClosed":True},
                {"kind":"ray","a":1,"b":-2,"originX":2,"direction":"right","originClosed":False},
            ]
        }]
    }
    r = grade_graph(ref, student)
    assert r.status == "correct"
    assert r.branch_count_match is True


def test_absolute_quadratic_as_single_parabolic_object_is_not_exact():
    ref = {"functions":[{"expression":"abs((x-(0))^2-4)"}]}
    student = {"curves":[{"type":"parabola","a":1,"b":0,"c":-4}]}
    r = grade_graph(ref, student)
    assert r.status != "correct"


def test_student_curve_gap_is_respected():
    ref={"functions":[{"expression":"x^2"}]}
    student={"curves":[{"type":"parabola","a":1,"b":0,"c":0,"gaps":[[-2,2]]}]}
    result=grade_graph(ref,student)
    assert result.status != "correct"

def test_top_level_open_point_marks_domain_exclusion():
    ref = {"functions":[{"expression":"2/x","domain_exclusions":[0]}]}
    student = {"curves":[{"type":"hyperbola","a":2,"h":0,"k":0}], "points":[{"x":0,"y":0,"closed":False}]}
    r = grade_graph(ref, student)
    assert r.domain_match is True
