from app.exam import check_short_answer


def test_exact_fraction_matches_rounded_stored_answer():
    for answer, stored in (("15/14", "1.071"), ("1,071", "1.071"), ("72/7", "10.285"), ("1/6", "0.166667")):
        assert check_short_answer(answer, stored)
    for answer, stored in (("16/14", "1.071"), ("126/1000", "0.125"), ("70/99", "0.7")):
        assert not check_short_answer(answer, stored)


def test_roots_and_roundings():
    for answer, stored in (("3√3", "5.196152"), ("√27", "5.196152"), (r"3\sqrt{3}", "5.196152"), ("5,2", "5.196152"), ("5,196", "5.196152"),
                           ("√108", "6√3"), ("6*sqrt(3)", "6√3")):
        assert check_short_answer(answer, stored), (answer, stored)
    for answer, stored in (("3√2", "5.196152"), ("5,19", "5.196152"), ("5", "5.196152"), ("10,39", "6√3"), ("√4", "2"), ("√(", "5.196152")):
        assert not check_short_answer(answer, stored), (answer, stored)
