from __future__ import annotations

from decimal import Decimal
import json
import unittest

from rentguard.costs import (
    CostInputError,
    CostLine,
    CostProfile,
    calculate_cost,
    cost_profile_from_lease,
    to_cost_breakdown,
)
from rentguard.schemas import CostBreakdown, FeeCategory, FeeItem, LeaseProfile


def line(label, category, amount, *ids, due=None):
    return CostLine(label, category, amount, ids, due)


class CostTests(unittest.TestCase):
    def test_hidden_fees_example_and_refundable_deposit(self):
        result = calculate_cost(CostProfile(12, (
            line("Base rent", "rent", "2,800", "lease-p1", due=True),
            line("Facility fee", "recurring_fee", "75", "lease-p1", due=True),
            line("Pet fee", "recurring_fee", "50", "lease-p1", due=True),
            line("Pet onboarding fee", "one_time_fee", "100", "lease-p1", due=True),
            line("Security deposit", "refundable_charge", "2800", "lease-p1", due=True),
            line("Utilities", "utility", None, "lease-p1"),
        ), fixed_monthly_throughout_term=True))
        self.assertEqual(result.known_monthly_cost, Decimal("2925.00"))
        self.assertEqual(result.known_nonrefundable_term_cost, Decimal("35200.00"))
        self.assertEqual(result.known_move_in_cash, Decimal("5825.00"))
        self.assertEqual([x.reason for x in result.unresolved_lines], ["unknown_amount"])
        self.assertTrue(result.monthly_is_partial)
        self.assertTrue(result.term_is_partial)
        self.assertTrue(result.move_in_is_partial)
        self.assertEqual(json.loads(json.dumps(result.as_dict()))["known_monthly_cost"], "2925.00")

    def test_identical_duplicate_is_counted_once_and_merges_sources(self):
        result = calculate_cost(CostProfile(12, (
            line("Base rent", "rent", "2800", "lease"),
            line("Facility fee", "recurring_fee", "75", "lease"),
            line(" facility   FEE ", "recurring_fee", "$75.00", "addendum"),
        )))
        self.assertEqual(result.known_monthly_cost, Decimal("2875.00"))
        fee = [item for item in result.counted_lines if item.category == "recurring_fee"][0]
        self.assertEqual(fee.evidence_ids, ("lease", "addendum"))

    def test_conflicting_amount_is_excluded_and_reported(self):
        result = calculate_cost(CostProfile(12, (
            line("Base rent", "rent", "2800", "lease"),
            line("Facility fee", "recurring_fee", "75", "listing"),
            line("Facility fee", "recurring_fee", "95", "addendum"),
        )))
        self.assertEqual(result.known_monthly_cost, Decimal("2800.00"))
        self.assertTrue(result.monthly_is_partial)
        self.assertEqual(result.unresolved_lines[0].reason, "conflicting_amount")
        self.assertEqual(result.unresolved_lines[0].evidence_ids, ("listing", "addendum"))

    def test_missing_rent_or_term_does_not_produce_misleading_total(self):
        missing_rent = calculate_cost(CostProfile(12, (line("Facility fee", "recurring_fee", "75", "lease"),)))
        self.assertIsNone(missing_rent.known_monthly_cost)
        self.assertIsNone(missing_rent.known_nonrefundable_term_cost)
        missing_term = calculate_cost(CostProfile(None, (line("Base rent", "rent", "2800", "lease"),)))
        self.assertEqual(missing_term.known_monthly_cost, Decimal("2800.00"))
        self.assertIsNone(missing_term.known_nonrefundable_term_cost)

    def test_move_in_requires_explicit_timing(self):
        result = calculate_cost(CostProfile(12, (line("Base rent", "rent", "2800", "lease"),)))
        self.assertIsNone(result.known_move_in_cash)
        self.assertTrue(result.move_in_is_partial)

    def test_unknown_move_in_obligation_does_not_render_zero_subtotal(self):
        result = calculate_cost(CostProfile(12, (
            line("Late fee", "one_time_fee", "5", "lease", due=False),
            line("Base rent", "rent", None, "lease"),
            line("Security deposit", "refundable_charge", None, "lease"),
        )))
        self.assertIsNone(result.known_move_in_cash)
        self.assertTrue(result.move_in_is_partial)

    def test_explicit_zero_or_fully_resolved_not_due_can_render_zero(self):
        explicit_zero = calculate_cost(CostProfile(12, (
            line("Move-in fee", "one_time_fee", "0", "lease", due=True),
        )))
        self.assertEqual(explicit_zero.known_move_in_cash, Decimal("0.00"))

        nothing_due = calculate_cost(CostProfile(12, (
            line("Required inspection fee", "one_time_fee", "5", "lease", due=False),
        )))
        self.assertEqual(nothing_due.known_move_in_cash, Decimal("0.00"))

    def test_unverified_or_variable_monthly_schedule_blocks_term_total(self):
        for fixed in (None, False):
            with self.subTest(fixed=fixed):
                result = calculate_cost(CostProfile(12, (
                    line("Base rent", "rent", "2800", "lease", due=True),
                ), fixed_monthly_throughout_term=fixed))
                self.assertEqual(result.known_monthly_cost, Decimal("2800.00"))
                self.assertIsNone(result.known_nonrefundable_term_cost)
                self.assertEqual(result.term_total_unavailable_reason, "monthly_schedule_not_verified")

    def test_triggered_and_renewal_fees_do_not_inflate_initial_term(self):
        calculated = calculate_cost(CostProfile(12, (
            line("Base rent", "rent", "2400", "rent", due=True),
            line("Move-in fee", "one_time_fee", "100", "move-in", due=True),
            line("Returned check charge", "one_time_fee", "75", "check", due=False),
            line("Renewal fee", "one_time_fee", "150", "renewal"),
        ), fixed_monthly_throughout_term=True))
        self.assertEqual(calculated.known_nonrefundable_term_cost, Decimal("28900.00"))
        self.assertFalse(calculated.term_is_partial)
        report = to_cost_breakdown(calculated)
        self.assertEqual({fee.name for fee in report.one_time_fees},
                         {"Move-in fee"})
        self.assertEqual({fee.name for fee in report.potential_fees},
                         {"Returned check charge", "Renewal fee"})
        self.assertTrue(any("excluded" in note for note in report.assumptions))

    def test_conflicting_due_date_is_excluded(self):
        result = calculate_cost(CostProfile(12, (
            line("Base rent", "rent", "2800", "lease", due=True),
            line("Broker fee", "one_time_fee", "200", "lease", due=True),
            line("Broker fee", "one_time_fee", "200", "addendum", due=False),
        ), fixed_monthly_throughout_term=True))
        self.assertEqual(result.known_nonrefundable_term_cost, Decimal("33600.00"))
        self.assertEqual(result.unresolved_lines[0].reason, "conflicting_due_date")

    def test_bad_money_or_missing_source_is_rejected(self):
        bad = [
            line("Base rent", "rent", 2800.01, "lease"),
            line("Base rent", "rent", "-1", "lease"),
            line("Base rent", "rent", "100.001", "lease"),
            line("Base rent", "rent", "2800"),
            CostLine("Base rent", "rent", "2800", "lease"),
        ]
        for item in bad:
            with self.subTest(item=item), self.assertRaises(CostInputError):
                calculate_cost(CostProfile(12, (item,)))

    def test_shared_breakdown_preserves_known_values_and_unresolved_fee(self):
        calculated = calculate_cost(CostProfile(12, (
            line("Base rent", "rent", "2800", "rent", due=True),
            line("Facility fee", "recurring_fee", "75", "facility", due=True),
            line("Utilities", "utility", None, "utilities"),
        ), fixed_monthly_throughout_term=True))
        report = to_cost_breakdown(calculated)
        self.assertIsInstance(report, CostBreakdown)
        self.assertEqual(report.known_monthly_total, Decimal("2875.00"))
        self.assertEqual(report.known_move_in_cash, Decimal("2875.00"))
        self.assertFalse(report.complete)
        self.assertEqual(report.unknown_fees[0].name, "Utilities")
        self.assertEqual(set(report.evidence_ids), {"rent", "facility", "utilities"})

    def test_shared_breakdown_preserves_unknown_totals_as_null(self):
        calculated = calculate_cost(CostProfile(12, (
            line("Base rent", "rent", "2800", "rent"),
        )))
        report = to_cost_breakdown(calculated)
        self.assertEqual(report.known_monthly_total, Decimal("2800.00"))
        self.assertIsNone(report.known_move_in_cash)
        self.assertTrue(report.move_in_is_partial)
        self.assertFalse(report.complete)

    def test_lease_adapter_preserves_timing_and_unknown_fee(self):
        profile, unknown = cost_profile_from_lease(LeaseProfile(
            rent=Decimal("2800"),
            rent_evidence_ids=["rent"],
            rent_due_at_move_in=True,
            term_months=12,
            fixed_monthly_throughout_term=True,
            fees=[
                FeeItem(applicability="required",
                    name="Facility fee",
                    amount=Decimal("75"),
                    category=FeeCategory.MONTHLY,
                    evidence_ids=["fee"],
                    due_at_move_in=True,
                ),
                FeeItem(applicability="required",
                    name="Utilities",
                    amount=None,
                    category=FeeCategory.UNKNOWN,
                    evidence_ids=["utilities"],
                ),
            ],
        ))
        self.assertEqual([line.category for line in profile.lines], ["rent", "recurring_fee"])
        self.assertTrue(all(line.due_at_move_in for line in profile.lines))
        self.assertEqual([item.name for item in unknown], ["Utilities"])
        report = to_cost_breakdown(calculate_cost(profile), unknown)
        self.assertEqual(report.known_monthly_total, Decimal("2875.00"))
        self.assertFalse(report.complete)
        self.assertEqual(report.unknown_fees[0].evidence_ids, ["utilities"])

    def test_unknown_adapter_fee_suppresses_ambiguous_zero_move_in(self):
        profile = CostProfile(12, (
            line("Late fee", "one_time_fee", "5", "late", due=False),
        ))
        unknown = [FeeItem(applicability="required",
            name="Security deposit",
            amount=None,
            category=FeeCategory.UNKNOWN,
            evidence_ids=["deposit"],
        )]
        report = to_cost_breakdown(calculate_cost(profile), unknown)
        self.assertIsNone(report.known_move_in_cash)
        self.assertTrue(report.move_in_is_partial)


if __name__ == "__main__":
    unittest.main()
