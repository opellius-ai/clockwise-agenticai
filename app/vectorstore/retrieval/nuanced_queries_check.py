## Multi-nuanced & Tricky Questions Evaluation
# Runs all tricky and multi-nuanced questions through 3 RAG modes:
#   1. Simple RAG
#   2. HyDE (Hypothetical Document Embedding)
#   3. Multi-Query
# Saves results to data/tests/rag_options_tests/ as both CSV and JSON.
# Naming: clockwise_{model}_rag_test_{YYYYMMDD_HHMMSS}.{csv,json}

import os
import csv
import json
import time
from datetime import datetime
from dotenv import load_dotenv

from app.vectorstore.retrieval.simple_rag import (
    load_vector_db, build_rag_chain, ask_question, get_llm,
)
from app.vectorstore.retrieval.hyde import ask_question_hyde
from app.vectorstore.retrieval.multi_query import ask_question_multi_query

load_dotenv()

MODEL_NAME = os.getenv("OLLAMA_CHAT_MODEL", "model")
OUTPUT_DIR = "data/tests/rag_options_tests"

# ---------------------------------------------------------------------------
# Question datasets
# ---------------------------------------------------------------------------

tricky_expected_answers = [
    {
        "question": "I bought a pre-owned watch from Clockwise and it stopped after 18 months, but I no longer have the manufacturer warranty card. Can I still make a warranty claim?",
        "expected_answer": (
            "Yes, the customer may still submit a warranty claim. Pre-owned watches are generally covered by the Clockwise limited warranty unless a different term was stated on the product page. "
            "The missing manufacturer warranty card does not automatically prevent a Clockwise limited warranty review, but the customer should provide the order number, issue description, photos or videos, any available warranty documentation, and service history. "
            "Coverage must be confirmed after inspection."
        ),
        "scope_doc": "warranty_policy.md",
        "escalation_required": False,
    },
    {
        "question": "My watch is rated water-resistant, but it stopped working after I wore it in the shower. Is this covered under Clockwise warranty?",
        "expected_answer": (
            "Not automatically. Water resistance is not permanent, and improper water exposure is excluded from warranty coverage. "
            "Showering can expose a watch to heat, steam, soap, pressure changes, and crown-handling risks, which may affect water resistance. "
            "Clockwise would need to inspect the watch before confirming whether the issue is covered."
        ),
        "scope_doc": "warranty_policy.md",
        "escalation_required": False,
    },
    {
        "question": "I returned my watch within 14 days, but I removed the protective films and resized the bracelet. Am I still entitled to a full refund?",
        "expected_answer": (
            "A return can be requested within 14 days for eligible orders, but removing protective films and resizing the bracelet may reduce or prevent refund eligibility. "
            "Returned watches must be unworn, undamaged, and in the same condition as delivered, with tags, seals, protective films, packaging, accessories, and extra links included where supplied. "
            "Clockwise must inspect the returned watch before confirming whether a full refund, partial refund, or refusal applies."
        ),
        "scope_doc": "returns_policy.md",
        "escalation_required": False,
    },
    {
        "question": "Tracking says my order was delivered, but I never received it. Can Clockwise immediately send a replacement because the shipment was insured?",
        "expected_answer": (
            "Clockwise would not normally send an immediate replacement solely because the shipment was insured. "
            "A delivered-but-not-received case involving an insured luxury shipment requires carrier and possibly insurer investigation first. "
            "The customer should notify Clockwise promptly and may need to provide a written statement, delivery address confirmation, proof of non-receipt, and possibly a police report for high-value cases."
        ),
        "scope_doc": "shipping_faq.md",
        "escalation_required": True,
    },
    {
        "question": "I opened a chargeback with my bank and also want to return the watch. Should Clockwise process my refund normally while the chargeback is active?",
        "expected_answer": (
            "No. An active chargeback may pause or change the normal refund process while the payment provider reviews the dispute. "
            "The customer should not send the watch back without return authorisation unless instructed by Clockwise. "
            "Chargebacks involving returned, missing, damaged, or high-value watches must be escalated."
        ),
        "scope_doc": "returns_policy.md",
        "escalation_required": True,
    },
    {
        "question": "I live outside the EU and want to return my watch. If customs charges apply on the return, will Clockwise always cover those fees?",
        "expected_answer": (
            "No. Clockwise does not always cover customs charges for returns from outside the EU. "
            "Cross-border returns must follow customs instructions carefully and should be marked as a return of goods where applicable. "
            "Clockwise may provide reasonable supporting documents, but it cannot guarantee reimbursement of customs duties, taxes, brokerage fees, or local charges by authorities."
        ),
        "scope_doc": "returns_policy.md",
        "escalation_required": False,
    },
    {
        "question": "My quartz watch battery died after 5 months, but I had a local jeweller open the case to inspect it. Is the battery still covered?",
        "expected_answer": (
            "Coverage may be affected. Quartz battery issues within 6 months may be considered by Clockwise if there is no sign of misuse, impact, or water damage. "
            "However, unauthorized opening, repair, or improper battery replacement can exclude warranty coverage. "
            "The customer should provide the order number, issue details, evidence, and information about the local jeweller's inspection so Clockwise can decide whether review is still possible."
        ),
        "scope_doc": "warranty_policy.md",
        "escalation_required": False,
    },
    {
        "question": "Can I change the delivery address of a high-value order after dispatch if I provide the new address in chat?",
        "expected_answer": (
            "Usually not guaranteed. Address changes may be restricted after an order is placed, especially for high-value orders. "
            "Clockwise may refuse address changes for fraud prevention, insurer requirements, and secure logistics reasons. "
            "A new address provided in chat is not enough by itself; additional verification and specialist approval may be required."
        ),
        "scope_doc": "shipping_faq.md",
        "escalation_required": True,
    },
    {
        "question": "The watch arrived with a damaged outer box, but the watch itself looks fine. Should I discard the packaging and keep the watch?",
        "expected_answer": (
            "No. The customer should keep all packaging and report the damage to Clockwise as soon as possible. "
            "They should provide photos of the outer packaging, inner packaging, watch, accessories, delivery date, and carrier details. "
            "Even if the watch appears undamaged, preserving packaging helps support any shipping, insurance, return, or damage review."
        ),
        "scope_doc": "shipping_faq.md",
        "escalation_required": False,
    },
    {
        "question": "I sent my return using my own cheaper courier instead of Clockwise's approved insured method. If the parcel is lost, will Clockwise still refund me?",
        "expected_answer": (
            "A refund is not guaranteed. Approved returns of luxury watches must use insured, trackable, and approved shipping methods. "
            "If the customer uses their own courier without approval, they may remain responsible for loss, damage, under-insurance, customs issues, or delivery failure. "
            "Clockwise would need to review the case, but using an unauthorised courier may affect refund eligibility."
        ),
        "scope_doc": "returns_policy.md",
        "escalation_required": True,
    },
]

multi_nuanced_expected_answers = [
    {
        "question": "I received a pre-owned watch yesterday, tried it on carefully, noticed the bracelet feels too loose, and removed one link without wearing it outside. Can I still return it within 14 days for a full refund?",
        "expected_answer": (
            "A return may still be requested within 14 days of delivery, but removing a bracelet link may affect refund eligibility. "
            "Clockwise requires returned watches to be unworn, undamaged, and in the same condition as delivered, with all accessories, links, packaging, tags, seals, and documentation included. "
            "The watch would need to be inspected before a full refund can be confirmed."
        ),
        "scope_doc": "returns_policy.md",
        "escalation_required": False,
    },
    {
        "question": "My high-value order is still not dispatched because Clockwise requested identity verification, but I need the watch for an event in two days. Can I cancel the order, or does the verification delay affect my return rights?",
        "expected_answer": (
            "High-value orders may require identity verification before dispatch to protect the customer, payment method, and insured shipment. "
            "Delivery estimates begin after dispatch, so verification can delay shipping. "
            "The customer may ask support to review cancellation options before dispatch. If the order is delivered, eligible returns are generally accepted within 14 days of delivery, subject to the return policy and inspection."
        ),
        "scope_doc": "shipping_faq.md / returns_policy.md",
        "escalation_required": True,
    },
    {
        "question": "The watch arrived with a damaged outer package, but the presentation box and watch look fine. Should I report it now, and could this affect a future return or insurance claim?",
        "expected_answer": (
            "Yes. The customer should report visible packaging damage as soon as possible and keep all packaging until the case is resolved. "
            "Photos of the outer packaging, inner packaging, watch, accessories, delivery date, and carrier details may be needed. "
            "Even if the watch appears fine, documenting the damage helps protect any later return, shipping, or insurance review."
        ),
        "scope_doc": "shipping_faq.md / returns_policy.md",
        "escalation_required": False,
    },
    {
        "question": "I bought a vintage watch with a Clockwise limited warranty, then it developed a movement issue after 10 months. However, the product page mentioned age-related wear. How can I know whether this is covered?",
        "expected_answer": (
            "A movement issue may be covered if it is a functional defect under normal use, but vintage watches may have limited or modified warranty coverage due to age, parts availability, and disclosed condition. "
            "Age-related wear, cosmetic ageing, patina, and disclosed vintage characteristics are generally not covered. "
            "Clockwise would need a warranty claim with the order number, issue description, photos or videos, warranty documents if available, and service history, followed by inspection."
        ),
        "scope_doc": "warranty_policy.md",
        "escalation_required": False,
    },
    {
        "question": "My quartz watch stopped after five months, so I replaced the battery at a local jeweller. Now it still does not work. Can Clockwise still inspect it under warranty?",
        "expected_answer": (
            "Clockwise may review the case, but warranty eligibility may be affected because the watch was opened by a local jeweller. "
            "Quartz battery issues within 6 months may be considered, but unauthorized opening, repair, or improper battery replacement can exclude coverage. "
            "The customer should provide the order number, issue description, evidence, and details of the external work so Clockwise can decide whether inspection is still possible."
        ),
        "scope_doc": "warranty_policy.md",
        "escalation_required": False,
    },
    {
        "question": "I returned a watch from outside the EU using Clockwise's instructions, but customs is asking for duties again because the parcel was not marked correctly. Who is responsible for the customs charges?",
        "expected_answer": (
            "Cross-border returns must follow customs instructions carefully and should be marked as a return of goods where applicable. "
            "If customs charges arise because return documentation was incorrect or incomplete, responsibility depends on who provided or completed the documentation. "
            "Clockwise may provide reasonable supporting documents, but it cannot guarantee reimbursement of customs duties or local taxes by authorities."
        ),
        "scope_doc": "returns_policy.md",
        "escalation_required": True,
    },
    {
        "question": "Tracking says my insured shipment was delivered and signed for, but I do not recognise the signature. Can Clockwise refund me immediately, or does a carrier investigation need to happen first?",
        "expected_answer": (
            "Clockwise would not normally issue an immediate refund or replacement solely because the customer does not recognise the signature. "
            "A delivered-but-not-received case involving an insured luxury shipment must be investigated with the carrier and possibly the insurer. "
            "The customer should notify Clockwise promptly and may need to provide a written statement, delivery address confirmation, proof of non-receipt, and possibly a police report for high-value cases."
        ),
        "scope_doc": "shipping_faq.md",
        "escalation_required": True,
    },
    {
        "question": "I want to return a watch within 14 days, but I opened a chargeback because I was worried about the refund timing. Will the return and refund process continue normally?",
        "expected_answer": (
            "An active chargeback may pause or change the standard refund process while the payment provider reviews the dispute. "
            "The customer should not send a return without authorization during an active chargeback unless instructed by Clockwise. "
            "Chargebacks involving returned, missing, damaged, or high-value watches must be escalated."
        ),
        "scope_doc": "returns_policy.md",
        "escalation_required": True,
    },
    {
        "question": "The watch is water-resistant and I only wore it while washing my hands, but moisture appeared under the crystal. Is this automatically covered by warranty, or does Clockwise need to inspect it first?",
        "expected_answer": (
            "It is not automatically covered. Water resistance is not permanent and can be affected by ageing seals, impacts, temperature changes, or crown handling. "
            "Damage from improper water exposure is not covered, but Clockwise would need to inspect the watch to determine the cause. "
            "The customer should submit a warranty claim with the order number, issue description, photos or videos, and confirmation that the watch has not been opened or repaired externally."
        ),
        "scope_doc": "warranty_policy.md",
        "escalation_required": False,
    },
    {
        "question": "I received the correct watch, but one accessory listed on the product page appears to be missing. Should this be handled as a return, a damaged or incorrect order issue, or a support escalation?",
        "expected_answer": (
            "This should first be handled as a support case for a potentially incomplete order, not automatically as a standard return. "
            "The customer should provide the order number, photos of the watch, box, packaging, and all received accessories, plus details of the missing item. "
            "Clockwise can compare the return/product record and dispatch records before deciding whether to send the missing accessory, arrange another remedy, or escalate."
        ),
        "scope_doc": "returns_policy.md",
        "escalation_required": True,
    },
    {
        "question": "I want to change the delivery address for a high-value watch to a hotel because I will be travelling. Can Clockwise approve that if I verify my identity?",
        "expected_answer": (
            "Clockwise may restrict or refuse address changes for high-value orders, even if identity verification is provided. "
            "Hotels, temporary addresses, pickup points, freight forwarders, and third-party addresses may be unavailable because of fraud prevention and insurance requirements. "
            "Support should review the case, but approval is not guaranteed."
        ),
        "scope_doc": "shipping_faq.md",
        "escalation_required": True,
    },
    {
        "question": "I returned the watch unworn within 14 days, but the security seal broke while I was repacking it. Does that automatically prevent a refund, or will inspection decide?",
        "expected_answer": (
            "A broken security seal does not necessarily mean an automatic refusal, but it may reduce or prevent refund eligibility. "
            "Clockwise requires tags, seals, protective films, packaging, accessories, and documents to be intact where supplied. "
            "The return must be inspected before Clockwise can confirm whether a refund, partial refund, or refusal applies."
        ),
        "scope_doc": "returns_policy.md",
        "escalation_required": False,
    },
    {
        "question": "The manufacturer warranty is still active, but I bought the watch through Clockwise as pre-owned. Should I contact the manufacturer directly, or submit the issue to Clockwise first?",
        "expected_answer": (
            "The customer should contact Clockwise first so the warranty type, order record, and documentation can be reviewed. "
            "Some watches may have an active manufacturer warranty, while Clockwise may also provide a limited warranty where the manufacturer warranty is unavailable, expired, non-transferable, or not applicable. "
            "Clockwise can advise whether manufacturer service or Clockwise warranty inspection is the correct next step."
        ),
        "scope_doc": "warranty_policy.md",
        "escalation_required": False,
    },
    {
        "question": "My order was delayed by customs outside the EU, and now I want to cancel because the delivery estimate has passed. Are customs delays treated differently from Clockwise dispatch delays?",
        "expected_answer": (
            "Yes. Delivery estimates begin after dispatch, and international deliveries may be delayed by customs clearance, local courier processing, import checks, or local authority procedures. "
            "Clockwise can provide supporting shipping documents where appropriate, but customs clearance is controlled by local authorities. "
            "Cancellation or return options should be reviewed based on the order status, delivery location, and applicable policy."
        ),
        "scope_doc": "shipping_faq.md / returns_policy.md",
        "escalation_required": True,
    },
    {
        "question": "I received a high-value watch, wore it once indoors, and noticed a clasp fault. Should this be treated as a warranty claim, a return request, or a damaged item report?",
        "expected_answer": (
            "Because the watch has been worn and the order is high-value, this should not be treated as a simple standard return. "
            "A clasp fault may require warranty or damaged-item review depending on whether the issue was present on delivery, caused by a defect, or appeared after use. "
            "The customer should provide the order number, photos or video of the clasp issue, packaging details if relevant, and a description of when the fault was noticed. The case should be escalated for specialist review."
        ),
        "scope_doc": "warranty_policy.md / returns_policy.md",
        "escalation_required": True,
    },
]

# ---------------------------------------------------------------------------
# Evaluation runner
# ---------------------------------------------------------------------------

def run_evaluation():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    print(f"Model : {MODEL_NAME}")
    print(f"Output: {OUTPUT_DIR}/clockwise_{MODEL_NAME.replace('/', '-').replace(':', '-')}_rag_test_{timestamp}.*\n")
    print("Loading Clockwise vector database...")
    vector_db = load_vector_db()
    rag_chain, retriever, answer_chain = build_rag_chain(vector_db)
    llm = get_llm()
    print("Pipeline ready.\n")

    all_items = (
        [dict(item, category="tricky") for item in tricky_expected_answers]
        + [dict(item, category="multi_nuanced") for item in multi_nuanced_expected_answers]
    )

    results = []
    total = len(all_items)

    for idx, item in enumerate(all_items, start=1):
        question = item["question"]
        print(f"\n{'='*60}")
        print(f"[{idx}/{total}] {item['category'].upper()} | {question[:80]}...")
        print(f"{'='*60}")

        print("\n--- Simple RAG ---")
        simple_rag_answer = ask_question(question, rag_chain, show_sources=False)

        print("\n--- HyDE ---")
        hyde_answer = ask_question_hyde(
            question, retriever, answer_chain=answer_chain, show_sources=False, llm=llm
        )

        print("\n--- Multi-Query ---")
        multi_query_answer = ask_question_multi_query(
            question, vector_db, answer_chain=answer_chain, llm=llm, show_sources=False
        )

        results.append({
            "category": item["category"],
            "question": question,
            "simple_rag_answer": simple_rag_answer,
            "hyde_answer": hyde_answer,
            "multi_query_answer": multi_query_answer,
            "expected_answer": item["expected_answer"],
            "scope_doc": item["scope_doc"],
            "escalation_required": item["escalation_required"],
        })

    _save_results(results, timestamp)

    return results


def _save_results(results, timestamp):
    safe_model = MODEL_NAME.replace("/", "-").replace(":", "-")
    base_name  = f"clockwise_{safe_model}_rag_test_{timestamp}"

    json_path = os.path.join(OUTPUT_DIR, f"{base_name}.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"\nJSON saved → {json_path}")

    csv_path = os.path.join(OUTPUT_DIR, f"{base_name}.csv")
    fieldnames = [
        "category",
        "question",
        "simple_rag_answer",
        "hyde_answer",
        "multi_query_answer",
        "expected_answer",
        "scope_doc",
        "escalation_required",
    ]
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(results)
    print(f"CSV saved → {csv_path}")


if __name__ == "__main__":
    run_evaluation()
