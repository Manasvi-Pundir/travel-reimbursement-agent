import json
import sys


POLICY_LIMITS = {
    ("hotel", "junior"): 4000,
    ("hotel", "senior"): 7000,
    ("meals", "junior"): 800,
    ("meals", "senior"): 1500,
    ("taxi", "junior"): 600,
    ("taxi", "senior"): 1200,
    ("flight", "junior"): None,
    ("flight", "senior"): None,
}

EXCLUDED = {"alcohol", "minibar", "laundry", "entertainment", "flight_business"}
RECEIPT_THRESHOLD = 500


def grade_band(grade):
    if grade in ("P4", "P5", "P6"):
        return "senior"
    return "junior"


def retrieve_policy(category, grade):
    if category in EXCLUDED:
        return {
            "allowed": False,
            "limit": 0,
            "ref": "POL-4"
        }

    limit = POLICY_LIMITS.get(
        (category, grade_band(grade))
    )

    if limit == "UNKNOWN" or limit is None and (category, grade_band(grade)) not in POLICY_LIMITS:
        return {
            "allowed": None,
            "limit": None,
            "ref": "POL-5",
            "note": "category not listed -> manual review"
        }

    return {
        "allowed": True,
        "limit": limit,
        "ref": "POL-1"
    }


def validate_receipt(item, travel_window):
    receipt = item.get("receipt", {})
    reasons = []

    if item["amount"] > RECEIPT_THRESHOLD and not receipt.get("present"):
        reasons.append("receipt missing above INR 500 (POL-2)")

    if receipt.get("present"):
        if receipt.get("amount") != item["amount"]:
            reasons.append("receipt amount mismatch (POL-2)")

    if not (
        travel_window["from"]
        <= item["date"]
        <= travel_window["to"]
    ):
        reasons.append(
            "expense date outside travel window (POL-2/POL-5)"
        )

    return {
        "ok": not reasons,
        "reasons": reasons
    }


def check_duplicate(item, history):
    key = (
        item.get("receipt", {}).get("vendor"),
        item["date"],
        item["amount"]
    )
    return key in history


def approval_matrix(total):
    if total <= 10000:
        return "AUTO"

    if total <= 50000:
        return "LINE_MANAGER"

    return "FINANCE_HEAD"


def decide_item(item, policy, receipt_check):
    amount = item["amount"]

    if not receipt_check["ok"]:
        return {
            "decision": "MANUAL_REVIEW",
            "approved_amount": 0,
            "policy_ref": "POL-5",
            "reason": "; ".join(receipt_check["reasons"])
        }

    if policy["allowed"] is False:
        return {
            "decision": "REJECT",
            "approved_amount": 0,
            "policy_ref": policy["ref"],
            "reason": f"{item['category']} is not reimbursable"
        }

    if policy["allowed"] is None:
        return {
            "decision": "MANUAL_REVIEW",
            "approved_amount": 0,
            "policy_ref": policy["ref"],
            "reason": f"{item['category']} not listed in policy"
        }

    limit = policy["limit"]

    if limit is None:
        return {
            "decision": "APPROVE",
            "approved_amount": amount,
            "policy_ref": policy["ref"],
            "reason": f"{item['category']} reimbursed at actuals"
        }

    if amount <= limit:
        return {
            "decision": "APPROVE",
            "approved_amount": amount,
            "policy_ref": policy["ref"],
            "reason": (
                f"within {item['category']} limit of INR {limit}"
            )
        }

    if amount <= 2 * limit:
        return {
            "decision": "PARTIAL",
            "approved_amount": limit,
            "policy_ref": policy["ref"],
            "reason": (
                f"claimed INR {amount} exceeds "
                f"{item['category']} limit of INR {limit}; "
                f"approved up to limit"
            )
        }

    return {
        "decision": "MANUAL_REVIEW",
        "approved_amount": 0,
        "policy_ref": "POL-5",
        "reason": (
            f"claimed INR {amount} is more than 2x the "
            f"{item['category']} limit of INR {limit}"
        )
    }


def process_claim(claim, history=None):
    if history is None:
        history = []

    grade = claim["employee"]["grade"]
    window = claim["travel_window"]

    decisions = []
    audit = []

    for item in claim["items"]:
        policy = retrieve_policy(
            item["category"],
            grade
        )

        audit.append({
            "tool": "retrieve_policy",
            "input": {
                "category": item["category"],
                "grade": grade
            },
            "output": policy
        })

        receipt_check = validate_receipt(
            item,
            window
        )

        audit.append({
            "tool": "validate_receipt",
            "input": {
                "category": item["category"],
                "amount": item["amount"]
            },
            "output": receipt_check
        })

        duplicate = check_duplicate(
            item,
            history
        )

        audit.append({
            "tool": "check_duplicate",
            "input": {
                "category": item["category"],
                "date": item["date"]
            },
            "output": duplicate
        })

        if duplicate:
            decision = {
                "decision": "MANUAL_REVIEW",
                "approved_amount": 0,
                "policy_ref": "POL-5",
                "reason": "duplicate of an expense already claimed"
            }
        else:
            decision = decide_item(
                item,
                policy,
                receipt_check
            )

            audit.append({
                "tool": "decide_item",
                "input": {
                    "category": item["category"],
                    "amount": item["amount"]
                },
                "output": decision
            })

        history.append((
            item.get("receipt", {}).get("vendor"),
            item["date"],
            item["amount"]
        ))

        decisions.append({
            "category": item["category"],
            "claimed_amount": item["amount"],
            **decision
        })

    outcomes = [item["decision"] for item in decisions]

    if "MANUAL_REVIEW" in outcomes:
        claim_decision = "MANUAL_REVIEW"
    elif all(x == "APPROVE" for x in outcomes):
        claim_decision = "APPROVE"
    elif all(x == "REJECT" for x in outcomes):
        claim_decision = "REJECT"
    else:
        claim_decision = "PARTIAL"

    total_claimed = sum(
        item["claimed_amount"]
        for item in decisions
    )

    total_approved = sum(
        item["approved_amount"]
        for item in decisions
    )

    approver = approval_matrix(total_approved)

    audit.append({
        "tool": "approval_matrix",
        "input": {
            "total": total_approved
        },
        "output": approver
    })

    return {
        "claim_id": claim["claim_id"],
        "decision": claim_decision,
        "approver_required": approver,
        "total_claimed": total_claimed,
        "total_approved": total_approved,
        "items": decisions,
        "audit": audit
    }


if __name__ == "__main__":
    with open(sys.argv[1]) as f:
        claims = json.load(f)

    history = []

    for claim in claims:
        result = process_claim(claim, history)
        print(json.dumps(result, indent=2))
