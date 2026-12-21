from evidence_meter.collection.service.snapshot import transitions_by_assignee


def test_counts_transitions_per_assignee_most_first():
    data = {
        "issues": [
            {"key": "DEMO-1", "assignee": "Alice", "transitions": [{}, {}]},
            {"key": "DEMO-2", "assignee": "Bob", "transitions": [{}, {}, {}]},
            {"key": "DEMO-3", "transitions": [{}]},
        ]
    }
    assert transitions_by_assignee(data) == {"Bob": 3, "Alice": 2, "unassigned": 1}
