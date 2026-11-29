from pathlib import Path

from greenlight_mcp.models import ChoreFrequency, ChoreType
from greenlight_mcp.parser import parse_chore_file, parse_csv_content, parse_json_content

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_parse_csv_basic():
    csv_data = """title,description,amount,frequency,days,child_name
Make Bed,Make bed neatly,0.50,daily,,Lex
Clean Room,Vacuum floor,$3.00,weekly,Saturday,Zee
"""
    chores, errors = parse_csv_content(csv_data)
    assert len(errors) == 0
    assert len(chores) == 2

    assert chores[0].title == "Make Bed"
    assert chores[0].amount == 0.50
    assert chores[0].frequency == ChoreFrequency.DAILY
    assert chores[0].child_name == "Lex"

    assert chores[1].title == "Clean Room"
    assert chores[1].amount == 3.00
    assert chores[1].frequency == ChoreFrequency.WEEKLY
    assert chores[1].days == ["saturday"]
    assert chores[1].child_name == "Zee"


def test_parse_csv_header_variations_and_day_canonicalization():
    csv_data = """chore,notes,reward,repeat,weekdays,kid
Wash Dishes,After dinner,2.5,week,Mon|Wed|Fri,Lex
Mow Lawn,Front yard,15,once,,Vladito
"""
    chores, errors = parse_csv_content(csv_data)
    assert len(errors) == 0
    assert len(chores) == 2

    assert chores[0].title == "Wash Dishes"
    assert chores[0].description == "After dinner"
    assert chores[0].amount == 2.50
    assert chores[0].frequency == ChoreFrequency.WEEKLY
    assert chores[0].days == ["monday", "wednesday", "friday"]
    assert chores[0].child_name == "Lex"

    assert chores[1].title == "Mow Lawn"
    assert chores[1].amount == 15.00
    assert chores[1].frequency == ChoreFrequency.ONCE
    assert chores[1].child_name == "Vladito"


def test_frequency_not_clobbered_by_type_column_regression():
    """Regression test for BUG-01: ensure 'type' column maps to chore_type and never overwrites 'frequency'."""
    json_path = REPO_ROOT / "data" / "greenlight_v1.json"
    csv_path = REPO_ROOT / "data" / "greenlight_v1.csv"

    json_chores, json_errors = parse_chore_file(json_path)
    assert json_errors == []
    assert len(json_chores) >= 18
    assert any(c.frequency == ChoreFrequency.DAILY for c in json_chores)
    assert any(c.frequency == ChoreFrequency.WEEKLY for c in json_chores)
    assert all(c.frequency != ChoreFrequency.ONCE for c in json_chores)
    assert any(c.chore_type == ChoreType.PAY_PER_CHORE for c in json_chores)
    assert any(c.chore_type == ChoreType.ALLOWANCE for c in json_chores)

    csv_chores, csv_errors = parse_chore_file(csv_path)
    assert csv_errors == []
    assert len(csv_chores) >= 20
    assert any(c.chore_type == ChoreType.ROUTINE for c in csv_chores)
    assert all(c.frequency in (ChoreFrequency.DAILY, ChoreFrequency.WEEKLY) for c in csv_chores)


def test_parse_json_list_and_dict_wrapper():
    json_list = """[
        {"title": "Trash", "amount": 1.0, "frequency": "weekly", "days": ["tuesday"], "child_name": "Zee"},
        {"title": "Homework", "amount": 0.0, "frequency": "daily", "child_name": "Lex"}
    ]"""
    chores, errors = parse_json_content(json_list)
    assert len(errors) == 0
    assert len(chores) == 2
    assert chores[0].days == ["tuesday"]
    assert chores[1].frequency == ChoreFrequency.DAILY

    json_wrapper = """{
        "chores": [
            {"chore": "Feed Cat", "reward": "$1.50", "freq": "daily", "kid": "Vladito", "type": "pay_per_chore"}
        ]
    }"""
    w_chores, w_errors = parse_json_content(json_wrapper)
    assert len(w_errors) == 0
    assert len(w_chores) == 1
    assert w_chores[0].frequency == ChoreFrequency.DAILY
    assert w_chores[0].chore_type == ChoreType.PAY_PER_CHORE


def test_parse_csv_invalid_rows():
    csv_data = """title,amount,frequency,days,due_date
Valid Chore,1.00,daily,,
,2.00,daily,,
Bad Freq,1.00,every_century,,
Bad Day,1.00,weekly,Funday,
Bad Date,1.00,once,,not-a-date
"""
    chores, errors = parse_csv_content(csv_data)
    assert len(chores) == 1
    assert len(errors) == 4
    assert [e["row"] for e in errors] == [3, 4, 5, 6]
