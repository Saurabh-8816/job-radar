"""Who a notice is for, on titles seen on live sites."""

import pytest

from radar import audience as A

TODAY, RECENT = "2026-12-13", "2026-10-29"


@pytest.mark.parametrize("title, body, field", [
    ("Advertisement for Engagement of Contractual Nurse, Paramedical Dialysis Technician", "", "nurse"),
    ("Walk in Interview for the post of Electrician", "", "trade"),
    ("MPPGCL Vacancy 2026 - 36 Electrician, Fitter and More Posts", "", "trade"),
    ("DAVV Vacancy 2026 - 2 Visiting Faculty Posts", "", "teach"),
    ("अतिथि व्याख्याता हेतु विज्ञापन", "", "teach"),
    ("Engagement of Consultant (IT) in O/o Central Registrar of Cooperative Societies", "", "it"),
    ("Recruitment for various posts", "Essential: GNM with registration in the Nursing Council", "nurse"),
])
def test_field_is_recognised(title, body, field):
    named, inside = A.fields(title, body)
    assert field in named + inside


@pytest.mark.parametrize("title, body, field", [
    ("How to make it in a new job", "", "it"),                                  # "it" is not IT
    ("Recruitment of Drivers", "candidates must pass a medical examination", "med"),
    ("JRF in Pharmaceutical Engineering", "", "nurse"),
    ("Advertisement for Non-Faculty Posts on Deputation", "", "teach"),
    ("Principal Scientist, ICAR", "", "teach"),
    ("Walk-in for the post of Data Entry Operator", "", "trade"),
])
def test_field_is_not_guessed_from_loose_words(title, body, field):
    named, inside = A.fields(title, body)
    assert field not in named + inside


def test_a_bank_or_insurer_without_a_named_post_counts_as_banking():
    assert A.fields("Advertisement", "", "Punjab and Sind Bank")[0] == ["bank"]
    assert A.fields("Advertisement", "", "Employees' State Insurance Corporation")[0] == []


@pytest.mark.parametrize("title, body, level", [
    ("Peon", "Candidate must have passed Class 8 pass", 1),
    ("Office Attendant", "Essential: 10th pass from a recognised board", 2),
    ("Accounts Officer", "B.Com. Matriculation certificate as proof of date of birth", 5),   # not a 10th-pass job
    ("Lecturer", "Post Graduate degree in the subject", 6),                                  # not "graduate"
    ("Junior Research Fellow", "", 6),                                                       # advert unreadable
    ("12 Posts: JRF, Peon and more", "10th pass", 2),                                        # many posts: the lowest
    ("Notice", "", 0),
])
def test_lowest_qualification(title, body, level):
    assert A.level(title, body) == level


@pytest.mark.parametrize("title, deadline, seen, expected", [
    ("Walk in Interview for the post of Plumber", "2026-12-16", "2026-12-10", True),
    ("Video Editor", "2026-12-20", "2026-12-10", True),                       # a last date is enough
    ("Walk in Interview for the post of Plumber", "2026-12-12", "2026-12-10", False),    # closed
    ("Advertisement for Senior Residents", None, "2026-12-01", True),
    ("Advertisement for Senior Residents", None, "2026-08-01", False),        # too old to still be open
    ("Exhibition on Vibhajan Vibhishika", None, "2026-12-10", False),
    ("Programme of Interview to be held from 01/12/2026", None, "2026-12-10", False),
    ("Faculty Staff Students Directory", None, "2026-12-10", False),
    ("CAREERS", None, "2026-12-10", False),                                   # a menu link
    ("Tender for supply of meals", "2026-12-20", "2026-12-10", False),
    ("District Survey Report, Gaurela", "2026-12-20", "2026-12-10", False),
])
def test_only_real_openings_count(title, deadline, seen, expected):
    assert A.is_opening(title, deadline, seen, TODAY, RECENT) is expected


def test_posts_for_serving_or_retired_staff_are_marked():
    assert A.limited_to("Filling up the post of DGM by deputation/absorption") == "serving"
    assert A.limited_to("Applications from retired Central Govt. officers") == "retired"
    assert A.limited_to("Recruitment of Nurses") == ""


def test_titles_are_tidied_for_reading():
    assert A.clean_title("564 Advertisement No: AIIMS/02") == "Advertisement No: AIIMS/02"
    assert A.clean_title("100 Posts of Clerk") == "100 Posts of Clerk"          # a count, not a row number
    assert A.clean_title("NDVSU Vacancy 2026 - 1 Laboratory Assistant Posts NDVSU Laboratory Assistant Vacancy 2026") \
        == "NDVSU Vacancy 2026 - 1 Laboratory Assistant Posts"
    assert A.is_vague("Click here for more info") and A.is_vague("डाउनलोड करें (pdf) ( 2800.73 KB)")
    assert not A.is_vague("Recruitment of Nurses")
