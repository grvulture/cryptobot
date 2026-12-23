import unittest

from backend.research.decision_log import OrderState, OrderStatus, RESEARCH_ONLY


class TestOrderStates(unittest.TestCase):
    def test_research_only_flag(self):
        self.assertTrue(RESEARCH_ONLY)

    def test_distinct_statuses(self):
        statuses = {s.value for s in OrderStatus}
        self.assertEqual(
            statuses,
            {"submitted", "partial", "filled", "rejected", "cancelled", "unknown"},
        )

    def test_unknown_fill_outcome_modelled(self):
        o = OrderState(order_id="o1", intent_id="i1", status=OrderStatus.UNKNOWN, unknown_reason="no fill callback")
        self.assertEqual(o.status, OrderStatus.UNKNOWN)
        self.assertEqual(o.filled_quantity, 0.0)

    def test_partial_vs_filled(self):
        partial = OrderState(order_id="o2", intent_id="i2", status=OrderStatus.PARTIAL, filled_quantity=0.4)
        filled = OrderState(order_id="o3", intent_id="i3", status=OrderStatus.FILLED, filled_quantity=1.0)
        self.assertNotEqual(partial.status, filled.status)
        self.assertLess(partial.filled_quantity, filled.filled_quantity)

    def test_no_transition_validation_in_research_model(self):
        # Research-only: statuses can be assigned freely; no transition rules are enforced.
        o = OrderState(order_id="o4", intent_id="i4", status=OrderStatus.FILLED)
        o.status = OrderStatus.REJECTED
        self.assertEqual(o.status, OrderStatus.REJECTED)

    def test_duplicate_fill_quantities_not_reconciled(self):
        # Research-only: duplicate fills are not deduplicated or reconciled here.
        o = OrderState(order_id="o5", intent_id="i5", status=OrderStatus.PARTIAL, filled_quantity=1.5)
        self.assertGreater(o.filled_quantity, 1.0)


if __name__ == "__main__":
    unittest.main()
