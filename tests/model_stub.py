"""Synthetic provider for offline tests only. Never imported by the app."""

from unittest.mock import patch


def fixture_verdict(policy, facts):
    exceptional = facts["reason"] != "ordinary"
    if facts["delivery"] != "delivered":
        return "refuse_delivery"
    if facts["final_sale"]:
        return "review_conflict" if exceptional else "refuse_final"
    if facts["days"] is None or facts["days"] < 0:
        return "review"
    if facts["days"] > (90 if exceptional else 30):
        return "refuse_window"
    if facts["cumulative_paise"] > 500000:
        return "review_limit"
    return "quote_exception" if exceptional else "quote_standard"


def simulated_policy():
    return patch("refunds.policy.assess", new=fixture_verdict)
