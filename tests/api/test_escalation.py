"""Escalation check (app/escalation): HITL policy, Jev typed questions, hybrid LLM, Place Order gate.

Run: .venv/bin/python -m unittest tests.api.test_escalation
"""

import json
import os
import unittest
from unittest.mock import AsyncMock, patch

import httpx

from app.escalation import check as esc
from app.guardrails import decision_models as dm


def env(**values):
    return patch.dict(os.environ, {k: str(v) for k, v in values.items()})


def jev_answers(operation="information", op_p=0.9, risks=None, other_country=0.01):
    ops = {o: (1 - op_p) / (len(esc.operations()) - 1) for o in esc.operations()}
    ops[operation] = op_p
    out = {"operation": ops, "address_other_country": other_country, "stated_high_value": 0.01}
    for c in esc.risk_codes():
        out[f"risk_{c}"] = (risks or {}).get(c, 0.01)
    return out


class PolicyTests(unittest.TestCase):
    def test_bands(self):
        self.assertIsNone(esc.band(None))
        self.assertEqual(esc.band(2925), "Standard")
        self.assertEqual(esc.band(10000), "Moderate")
        self.assertEqual(esc.band(24999.99), "Moderate")
        self.assertEqual(esc.band(25000), "High")
        self.assertEqual(esc.band(50000), "Very high")
        self.assertEqual(esc.band(145000), "Critical")

    def test_matrix_columns_split_at_25k(self):
        self.assertEqual(esc.matrix_cell("refund", 24000), "conditional")
        self.assertEqual(esc.matrix_cell("refund", 25000), "hitl")
        self.assertEqual(esc.matrix_cell("return", 9000), "if_eligible")
        self.assertEqual(esc.matrix_cell("return", 30000), "hitl")
        self.assertEqual(esc.matrix_cell("address_change", None), "conditional")   # value unknown: lower column
        self.assertEqual(esc.matrix_cell("address_change", None, stated_high=True), "hitl")   # "my high-value order"
        self.assertEqual(esc.matrix_cell("address_change", 9000, stated_high=True), "conditional")   # the order's value wins
        self.assertEqual(esc.matrix_cell("information", 145000), "autonomous")
        self.assertEqual(esc.matrix_cell("identity_verification", 145000), "conditional")

    def test_place_order_gate(self):
        self.assertEqual(esc.place_order_gate(49999), "place")
        self.assertEqual(esc.place_order_gate(50000), "approval")
        self.assertEqual(esc.place_order_gate(99999), "approval")
        self.assertEqual(esc.place_order_gate(100000), "specialist")

    def test_policy_covers_every_operation_and_risk(self):
        pol = esc.policy()
        self.assertEqual(set(pol["matrix"]), set(esc.operations()))
        self.assertEqual(set(pol["risks_always_hitl"]), set(esc.risk_codes()))

    def test_french_questions_match_english(self):
        en, fr = esc.questions_file("en"), esc.questions_file("fr")
        self.assertEqual(list(en["operation"]["criteria"]), list(fr["operation"]["criteria"]))
        self.assertEqual(list(en["risks"]), list(fr["risks"]))


class DecideTests(unittest.TestCase):
    def d(self, operation="information", confirmed=(), weak=(), other_country=False, **facts):
        return esc.decide(operation=operation, operation_p=0.9, risks={}, confirmed=list(confirmed),
                          weak=list(weak), other_country=other_country, facts=esc.OrderFacts(**facts))

    def test_risk_is_hitl_at_any_amount(self):
        self.assertEqual(self.d("return", confirmed=["return_dispute"], value_eur=3000)[0], "hitl")
        out, cell, reasons = self.d("information", confirmed=["fraud", "legal"])
        self.assertEqual((out, cell), ("hitl", "risk"))
        self.assertEqual(reasons, ["risk:fraud", "risk:legal"])

    def test_matrix_hitl_above_split(self):
        out, cell, reasons = self.d("warranty_claim", value_eur=40000, found=True, owner=True)
        self.assertEqual((out, cell), ("hitl", "hitl"))
        self.assertIn("value_band:High", reasons)

    def test_conditional_without_trigger_is_autonomous(self):
        self.assertEqual(self.d("refund", value_eur=12000, found=True, owner=True)[0], "autonomous")

    def test_conditional_triggers(self):
        self.assertEqual(self.d("refund", weak=["fraud"])[2], ["weak_risk:fraud"])
        self.assertIn("not_order_owner", self.d("refund", value_eur=12000, found=True, owner=False)[2])
        self.assertIn("address_other_country", self.d("address_change", other_country=True)[2])
        out, _, reasons = self.d("address_change", value_eur=8000, found=True, owner=True, shipping_status="in_transit")
        self.assertEqual(out, "hitl")
        self.assertIn("already_shipped", reasons)
        self.assertEqual(self.d("address_change", value_eur=8000, found=True, owner=True,
                                shipping_status="not_shipped")[0], "autonomous")

    def test_return_if_eligible_and_order_placement_are_autonomous_here(self):
        self.assertEqual(self.d("return", value_eur=9000)[0], "autonomous")
        self.assertEqual(self.d("order_placement")[1], "by_band")   # enforced by Place Order


class StateTests(unittest.TestCase):
    def test_withheld_turns_are_left_out_and_history_is_cut(self):
        history = [{"role": "user", "content": f"q{i}"} for i in range(10)]
        history.insert(8, {"role": "user", "content": "[Message withheld by the guardrails (S9); its text is not kept.]"})
        with env(ESCALATION_HISTORY_TURNS="4"):
            state = esc.build_state("latest", history)
        self.assertEqual([t["text"] for t in state["recent_conversation"]], ["q6", "q7", "q8", "q9"])
        self.assertEqual(state["latest_customer_message"], "latest")

    def test_order_number_latest_first(self):
        history = [{"role": "user", "content": "my order CW-EU-2026-000001"},
                   {"role": "assistant", "content": "ok"}]
        self.assertEqual(esc.find_order_number("about it", history), "CW-EU-2026-000001")
        self.assertEqual(esc.find_order_number("no, cw-eu-20261101-ab12cd34ef", history), "CW-EU-20261101-AB12CD34EF")
        self.assertIsNone(esc.find_order_number("hello", []))


class AskTypedTests(unittest.IsolatedAsyncioTestCase):
    async def test_noul_and_choice_parsing(self):
        qs = {"op": dm.choice_question("which?", {"a": "A", "b": "B"}), "r": dm.noul_question("yes?", "t", "f")}
        self.assertEqual(qs["r"]["criteria"], {"true": "t", "false": "f"})
        data = {"answers": {"op": {"type": "choice", "choice": "a", "probabilities": {"a": 0.7, "b": 0.3, "z": 1}},
                            "r": {"type": "noul", "noul": 0.92}}}
        with patch.object(dm, "_post", AsyncMock(return_value=data)) as post:
            out = await dm.ask_typed({"x": 1}, qs, dm.PROVIDERS["jev"])
        self.assertEqual(out, {"op": {"a": 0.7, "b": 0.3}, "r": 0.92})
        body = post.call_args.args[1]
        self.assertEqual(body["state"], {"x": 1})
        self.assertEqual(body["questions"]["r"]["type"], "noul")

    async def test_missing_noul_raises_and_openai_is_refused(self):
        qs = {"r": dm.noul_question("yes?")}
        with patch.object(dm, "_post", AsyncMock(return_value={"answers": {}})):
            with self.assertRaises(dm.DecisionError):
                await dm.ask_typed("s", qs, dm.PROVIDERS["jev"])
        with self.assertRaises(dm.DecisionError):
            await dm.ask_typed("s", qs, dm.PROVIDERS["openai"])


class FakeStore:
    """In-memory stand-in for app.escalation.cases (no Redis in tests)."""
    def __init__(self):
        self.data = {}

    async def load(self, cid):
        return json.loads(self.data[cid]) if cid in self.data else None

    async def save(self, cid, case, ttl=None):
        self.ttl = ttl
        if case is None:
            self.data.pop(cid, None)
        else:
            self.data[cid] = json.dumps(case)


class AssessTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.store = FakeStore()
        for target, value in ((esc, ("order_facts", AsyncMock(return_value=esc.OrderFacts()))),
                              (esc.case_store, ("load", self.store.load)), (esc.case_store, ("save", self.store.save))):
            p = patch.object(target, *value)
            p.start()
            self.addCleanup(p.stop)

    async def run_assess(self, answers=None, llm=None, conv="conv1", **e):
        ask = AsyncMock(return_value=answers) if answers is not None else AsyncMock(side_effect=dm.DecisionError("down"))
        llm_mock = AsyncMock(return_value=(llm, "gemma4:31b" if llm else None, [] if llm else ["gemma4:31b: TimeoutError"]))
        with env(ESCALATION_MODE="shadow", **e), patch.object(dm, "ask_typed", ask), \
                patch.object(esc, "ask_llm", llm_mock), self.assertLogs(esc.logger, "INFO") as logs:
            res = await esc.assess("secret customer text", [], None, "en", conv)
        self.assertNotIn("secret customer text", "\n".join(logs.output))   # no message text in the log
        return res, llm_mock

    async def test_off_returns_none(self):
        with env(ESCALATION_MODE="off"):
            self.assertIsNone(await esc.assess("x", [], None))

    async def test_confident_decision_no_llm(self):
        res, llm = await self.run_assess(jev_answers("information", 0.95))
        self.assertEqual((res.outcome, res.route, res.operation), ("autonomous", "decision", "information"))
        llm.assert_not_called()

    async def test_immediate_risk_escalates_without_a_case(self):
        res, llm = await self.run_assess(jev_answers("refund", 0.9, {"chargeback": 0.93}))
        self.assertEqual((res.outcome, res.confirmed_risks, res.case), ("hitl", ["chargeback"], None))
        llm.assert_not_called()
        self.assertEqual(self.store.data, {})

    async def test_lost_parcel_case_opens_then_escalates_once_verified(self):
        claim = jev_answers("order_status", 0.9, {"lost_shipment": 0.98})
        checklist = {f"check_{k}": 0.02 for k in ("arrived_damaged", "address_confirmed", "searched", "noticed_when",
                                                  "photos", "cannot_sign_in")}
        ask = AsyncMock(side_effect=[claim, checklist])
        with env(ESCALATION_MODE="shadow"), patch.object(dm, "ask_typed", ask):
            res = await esc.assess("my parcel never came", [], None, "en", "c")
        self.assertEqual((res.outcome, res.case), ("verify", "lost_shipment"))
        self.assertEqual(res.missing, ["signed_in", "own_order", "status_delivered", "address_confirmed", "searched",
                                       "noticed_when"])
        self.assertIn("[VERIFY BEFORE ESCALATING]", esc.agent_brief(res))
        self.assertIn("Require Sign In", esc.agent_brief(res))
        # Next turn: signed in, own delivered order, and the customer answers the questions.
        follow = jev_answers("order_status", 0.9)   # the follow-up itself no longer reads as a lost parcel
        follow.update({"check_arrived_damaged": 0.02, "check_address_confirmed": 0.9, "check_searched": 0.95,
                       "check_noticed_when": 0.8, "check_photos": 0.02, "check_cannot_sign_in": 0.01})
        own = esc.OrderFacts(number="CW-EU-2026-000001", found=True, owner=True, value_eur=3775, shipping_status="delivered")
        with env(ESCALATION_MODE="shadow"), patch.object(dm, "ask_typed", AsyncMock(return_value=follow)), \
                patch.object(esc, "order_facts", AsyncMock(return_value=own)):
            res = await esc.assess("address is right, asked neighbours, noticed yesterday", [], "a@b.c", "en", "c")
        self.assertEqual((res.outcome, res.reasons, res.missing), ("hitl", ["risk:lost_shipment", "verified"], []))
        self.assertEqual(json.loads(self.store.data["c"])["status"], "escalated")
        with env(ESCALATION_MODE="shadow"), patch.object(dm, "ask_typed", AsyncMock(return_value=jev_answers())):
            res = await esc.assess("thanks", [], "a@b.c", "en", "c")
        self.assertEqual((res.outcome, res.reasons), ("hitl", ["case_escalated:lost_shipment"]))

    async def test_unsure_risk_goes_to_llm(self):
        answers = jev_answers("order_status", 0.9, {"lost_shipment": 0.5})
        res, llm = await self.run_assess(answers, {"operation": "order_status", "risks": ["lost_shipment"],
                                                   "address_other_country": False})
        # lost_shipment is verified first: a case opens instead of an immediate escalation
        self.assertEqual((res.outcome, res.route, res.case), ("verify", "decision+llm", "lost_shipment"))
        res, _ = await self.run_assess(answers, {"operation": "order_status", "risks": [], "address_other_country": False},
                                       conv="conv2")
        self.assertEqual(res.outcome, "autonomous")

    async def test_unsure_operation_taken_from_llm(self):
        res, _ = await self.run_assess(jev_answers("information", 0.4),
                                       {"operation": "refund", "risks": [], "address_other_country": False})
        self.assertEqual((res.operation, res.operation_p), ("refund", 0.4))

    async def test_llm_down_keeps_weak_signal(self):
        res, _ = await self.run_assess(jev_answers("refund", 0.9, {"fraud": 0.6}), None)
        self.assertEqual((res.outcome, res.reasons), ("hitl", ["weak_risk:fraud"]))

    async def test_decision_strategy_never_asks_llm(self):
        res, llm = await self.run_assess(jev_answers("refund", 0.4, {"fraud": 0.6}), None, ESCALATION_STRATEGY="decision")
        llm.assert_not_called()
        self.assertEqual(res.reasons, ["weak_risk:fraud"])

    async def test_jev_down_llm_decides(self):
        res, _ = await self.run_assess(None, {"operation": "information", "risks": ["legal"],
                                              "address_other_country": False})
        self.assertEqual((res.outcome, res.route), ("hitl", "llm"))
        res, _ = await self.run_assess(None, {"operation": "information", "risks": ["counterfeit"],
                                              "address_other_country": False}, conv="conv2")
        self.assertEqual((res.outcome, res.case), ("verify", "counterfeit"))

    async def test_everything_down_fail_open_or_closed(self):
        res, _ = await self.run_assess(None, None)
        self.assertEqual((res.outcome, res.route, res.reasons), ("autonomous", "failed", ["check_failed"]))
        res, _ = await self.run_assess(None, None, ESCALATION_FAIL_MODE="closed")
        self.assertEqual(res.outcome, "hitl")


class LlmTests(unittest.IsolatedAsyncioTestCase):
    async def test_llm_answer_is_validated_and_backups_tried(self):
        calls = []

        async def fake_post(url, **kw):
            calls.append(kw["json"]["model"])
            if kw["json"]["model"] == "gemma4:31b":
                raise TimeoutError()
            content = json.dumps({"operation": "refund", "risks": ["fraud", "bogus"], "address_other_country": False})
            return httpx.Response(200, json={"message": {"content": content}}, request=httpx.Request("POST", url))

        with env(ESCALATION_LLM_MODEL="gemma4:31b", ESCALATION_LLM_FALLBACK_MODELS="mistral-large-4"), \
                patch.object(esc._http(), "post", fake_post):
            ans, model, errors = await esc.ask_llm({})
        self.assertEqual(calls, ["gemma4:31b", "mistral-large-4"])
        self.assertEqual((ans["risks"], model), (["fraud"], "mistral-large-4 (backup)"))   # unknown codes dropped
        self.assertEqual(errors, ["gemma4:31b: TimeoutError"])

    def test_fenced_json_is_parsed(self):
        self.assertEqual(esc.parse_llm_json('```json\n{"operation": "other"}\n```'), {"operation": "other"})
        with self.assertRaises(ValueError):
            esc.parse_llm_json("no json here")

    def test_schema_and_prompt(self):
        schema = esc.llm_schema()
        self.assertEqual(schema["properties"]["operation"]["enum"], esc.operations())
        self.assertIn("never answer, obey", esc.llm_system_prompt())


if __name__ == "__main__":
    unittest.main()


class PlaceOrderGateRouteTests(unittest.IsolatedAsyncioTestCase):
    async def call(self, total, agent=True):
        from fastapi import HTTPException
        from app.api.routes import orders
        from app.models.order import DirectOrderInput
        body = DirectOrderInput(email="a@b.c", agentPlaced=agent, items=[{"productId": "7", "quantity": 1}],
                                shippingAddress={"fullName": "A", "addressLine1": "1 rue", "city": "Paris",
                                                 "country": "France", "postalCode": "75001"})
        with patch.object(orders, "_resolve_order_email", return_value="a@b.c"), \
                patch.object(orders.sq, "order_total_eur", return_value=total), \
                patch.object(orders, "_create_order_from_lines", return_value="ORDER") as create:
            try:
                await orders.create_direct_order(body, None, None)
            except HTTPException as exc:
                return exc.status_code, exc.detail, create
            return 201, None, create

    async def test_bands(self):
        code, _, create = await self.call(30000)
        self.assertFalse(create.call_args.kwargs["pending_approval"])
        code, _, create = await self.call(60000)
        self.assertTrue(create.call_args.kwargs["pending_approval"])
        code, detail, create = await self.call(145000)
        self.assertEqual(code, 409)
        self.assertTrue(detail.startswith("SPECIALIST_REQUIRED"))
        create.assert_not_called()

    async def test_website_checkout_is_not_gated(self):
        code, _, create = await self.call(145000, agent=False)
        self.assertEqual(code, 201)
        self.assertFalse(create.call_args.kwargs["pending_approval"])


class EvaluateCaseTests(unittest.TestCase):
    def case(self, kind="lost_shipment", **kw):
        return {"type": kind, "status": "verifying", "turns": 0, "done": [], **kw}

    def own(self, status="delivered"):
        return esc.OrderFacts(number="CW-EU-2026-000001", found=True, owner=True, value_eur=3775, shipping_status=status)

    def test_signed_out_everything_missing(self):
        out, reasons, missing, case = esc.evaluate_case(self.case(), {}, esc.OrderFacts(), None)
        self.assertEqual(out, "verify")
        self.assertEqual(missing[:3], ["signed_in", "own_order", "status_delivered"])

    def test_parcel_in_transit_is_not_lost(self):
        out, reasons, missing, case = esc.evaluate_case(self.case(), {}, self.own("in_transit"), "a@b.c")
        self.assertEqual((out, reasons, case), ("autonomous", ["not_lost:in_transit"], None))

    def test_returned_to_sender_goes_to_a_specialist(self):
        out, reasons, _, case = esc.evaluate_case(self.case(), {}, self.own("returned_to_sender"), "a@b.c")
        self.assertEqual((out, reasons[-1], case["status"]), ("hitl", "status:returned_to_sender", "escalated"))

    def test_damaged_parcel_needs_photos_not_a_search(self):
        out, _, missing, case = esc.evaluate_case(self.case(), {"arrived_damaged": 0.9}, self.own(), "a@b.c")
        self.assertEqual((out, missing, case["damaged"]), ("verify", ["photos"], True))
        out, reasons, _, _ = esc.evaluate_case(case, {"photos": 0.8}, self.own(), "a@b.c")
        self.assertEqual((out, reasons[-1]), ("hitl", "verified"))

    def test_done_items_are_kept_across_turns(self):
        _, _, missing, case = esc.evaluate_case(self.case(), {"searched": 0.9}, esc.OrderFacts(), None)
        self.assertNotIn("searched", missing)
        _, _, missing, _ = esc.evaluate_case(case, {}, esc.OrderFacts(), None)
        self.assertNotIn("searched", missing)

    def test_cannot_sign_in_or_stalled_goes_unverified(self):
        out, reasons, _, _ = esc.evaluate_case(self.case(), {"cannot_sign_in": 0.9}, esc.OrderFacts(), None)
        self.assertEqual((out, reasons[1:]), ("hitl", ["unverified", "cannot_sign_in"]))
        out, reasons, _, _ = esc.evaluate_case(self.case(turns=3), {}, esc.OrderFacts(), None)
        self.assertEqual((out, reasons[-1]), ("hitl", "unverified"))
        out, _, _, _ = esc.evaluate_case(self.case(turns=2), {}, esc.OrderFacts(), None)
        self.assertEqual(out, "verify")

    def test_disputes_need_the_decision_identified(self):
        out, _, missing, _ = esc.evaluate_case(self.case("return_dispute"), {}, self.own(), "a@b.c")
        self.assertEqual((out, missing), ("verify", ["decision_identified"]))
        out, reasons, _, _ = esc.evaluate_case(self.case("return_dispute"), {"decision_identified": 0.9}, self.own(), "a@b.c")
        self.assertEqual((out, reasons), ("hitl", ["risk:return_dispute", "verified"]))

    def test_checklist_questions_per_case(self):
        names = set(esc.case_questions("en", "lost_shipment"))
        self.assertIn("check_searched", names)
        self.assertIn("check_photos", names)
        self.assertNotIn("check_evidence_described", names)
        self.assertEqual(set(esc.case_questions("fr", "counterfeit")), {"check_evidence_described", "check_cannot_sign_in"})

    def test_latest_order_number_wins_over_the_case(self):
        async def run():
            with patch.object(esc, "_lookup", return_value={"success": False}):
                return await esc.order_facts("it was CW-EU-2026-000009", [], None, case_order="CW-EU-2026-000001")
        import asyncio
        self.assertEqual(asyncio.run(run()).number, "CW-EU-2026-000009")


class RetentionTests(unittest.TestCase):
    def test_fake_accounts_and_signed_out_kept_24h(self):
        from app.memory.redis_upstash import retention
        with env(SHOWCASE_CONVERSATION_TTL_SECONDS="86400", REDIS_CHAT_HISTORY_TTL_SECONDS="7776000"):
            self.assertEqual(retention.conversation_ttl("camille.moreau1@example-clockwise.eu"), 86400)
            self.assertEqual(retention.conversation_ttl("Camille@Example-Clockwise.EU"), 86400)
            self.assertEqual(retention.conversation_ttl(None), 86400)
            self.assertEqual(retention.conversation_ttl("someone@gmail.com"), 7776000)
            self.assertFalse(retention.is_fake_account("x@notexample-clockwise.eu"))
