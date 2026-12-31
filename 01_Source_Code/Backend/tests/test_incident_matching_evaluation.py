"""
Comprehensive Evaluation Suite for Multilingual Duplicate Grievance Detection
and Incident Clustering in HackFusion.

Evaluates precision, recall, F1, accuracy, and false positive rate across:
  - Multilingual positive pairs (Marathi, Hindi, English, code-mixed)
  - Consequence vs. cause pairs (e.g. bike slipping vs. road pothole)
  - Distinct landmark negative pairs (e.g. Hospital vs. Railway Station)
  - Distinct issue negative pairs (e.g. Water leak vs. Streetlight failure)
  - Vague location negative pairs (taluka only)
  - Temporal expiration negative pairs (> 72 hours)
"""

import sys
import os
import unittest
from datetime import datetime, timedelta

# Ensure backend root is in sys.path
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from agents.incident_extractor import extract_structured_incident
from agents.multilingual_embedder import MultilingualEmbedder
from agents.incident_matcher import IncidentMatchingPipeline


class MockTicket:
    """Mock grievance ticket representing an existing active database record."""
    def __init__(
        self,
        grievance_id: str,
        complaint_text: str,
        taluka: str = "Nanded",
        locality: str = None,
        category: str = "Road Infrastructure",
        category_id: str = "C001",
        ai_summary: str = "",
        submission_date: str = None,
        incident_group_id: str = None,
        status: str = "Open"
    ):
        self.grievance_id = grievance_id
        self.complaint_text = complaint_text
        self.broad_location_taluka = taluka
        self.broad_location_locality = locality
        self.category = category
        self.category_id = category_id
        self.ai_summary = ai_summary
        self.submission_date = submission_date or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.incident_group_id = incident_group_id
        self.suggested_incident_id = incident_group_id
        self.status = status
        self.sla_breach_risk = False


class MockSession:
    """Mock SQLAlchemy session for unit testing candidate matching."""
    def __init__(self, tickets):
        self.tickets = tickets

    def query(self, model):
        return self

    def filter(self, *conditions):
        return self

    def order_by(self, *args):
        return self

    def limit(self, n):
        return self

    def all(self):
        return self.tickets

    def commit(self):
        pass

    def refresh(self, obj):
        pass

    def rollback(self):
        pass


class TestIncidentMatchingPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.embedder = MultilingualEmbedder()
        cls.pipeline = IncidentMatchingPipeline(embedder=cls.embedder)

    def test_evaluation_benchmark(self):
        """
        Runs full 44-case evaluation suite and verifies precision >= 96%.
        """
        now = datetime.now()
        now_str = now.strftime("%Y-%m-%d %H:%M:%S")
        hours_ago_24 = (now - timedelta(hours=24)).strftime("%Y-%m-%d %H:%M:%S")
        hours_ago_96 = (now - timedelta(hours=96)).strftime("%Y-%m-%d %H:%M:%S")

        # ── Benchmark Test Cases ───────────────────────────────────────────────
        # Each case: (new_text, existing_ticket, is_positive_pair, description)
        test_cases = [
            # ── GROUP 1: Multilingual Positive Pairs (Hospital Pothole) ────────
            (
                "There is a huge pothole right in front of the government hospital gate. Bikes keep slipping.",
                MockTicket("TC-01", "सरकारी दवाखान्यासमोर रस्त्यावर मोठा खड्डा पडला आहे, वाहने अडकत आहेत.", submission_date=hours_ago_24),
                True,
                "MR -> EN: Hospital pothole"
            ),
            (
                "सरकारी अस्पताल के मुख्य गेट के पास सड़क पर बहुत गहरा गड्ढा है।",
                MockTicket("TC-02", "Large dangerous pothole near government hospital entrance on main road.", submission_date=hours_ago_24),
                True,
                "HI -> EN: Hospital pothole"
            ),
            (
                "सरकारी दवाखान्याजवळ रस्त्यावर मोठा खड्डा पडला आहे, काल दुचाकी घसरली.",
                MockTicket("TC-03", "सरकारी अस्पताल के पास सड़क में बड़ा गड्ढा है जिसमें बाइक गिर रही है।", submission_date=hours_ago_24),
                True,
                "MR -> HI: Hospital pothole with slipping"
            ),
            (
                "Hospital gate road is totally broken with massive crater causing traffic jam.",
                MockTicket("TC-04", "सिविल अस्पताल के सामने सड़क टूट गई है और बहुत बड़ा गड्ढा हो गया है।", submission_date=hours_ago_24),
                True,
                "EN -> HI: Hospital road damage"
            ),
            (
                "Government hospital samor rastyavar khadda padla ahe, accident honar.",
                MockTicket("TC-05", "Big pothole near government hospital gate creating risk of accident.", submission_date=hours_ago_24),
                True,
                "Code-mixed MR-EN -> EN: Hospital pothole"
            ),

            # ── GROUP 2: Consequence vs Root Cause Positive Pairs ──────────────
            (
                "Two wheelers are constantly skidding and falling near the civil hospital because of the bad road.",
                MockTicket("TC-06", "Deep pothole on the road near government hospital.", submission_date=hours_ago_24),
                True,
                "Consequence (skidding) -> Cause (pothole near hospital)"
            ),
            (
                "गाड्यांचे नुकसान होत आहे दवाखान्याजवळच्या रस्त्यावरील खड्ड्यामुळे.",
                MockTicket("TC-07", "Severe road damage and crater near civil hospital.", submission_date=hours_ago_24),
                True,
                "Consequence (vehicle damage in MR) -> Cause (road damage in EN)"
            ),
            (
                "बाइक सवार गिर रहे हैं अस्पताल के पास वाले रास्ते पर।",
                MockTicket("TC-08", "Big pothole in road surface outside civil hospital.", submission_date=hours_ago_24),
                True,
                "Consequence (bikers falling in HI) -> Cause (pothole in EN)"
            ),

            # ── GROUP 3: Water Leakage Positive Pairs (Station Road) ───────────
            (
                "Main water drinking pipeline ruptured near railway station, thousands of liters wasting.",
                MockTicket("TC-09", "रेल्वे स्टेशनजवळ पिण्याच्या पाण्याची पाईपलाईन फुटली आहे.", category="Water Supply", category_id="C003", submission_date=hours_ago_24),
                True,
                "EN -> MR: Station water pipe burst"
            ),
            (
                "रेलवे स्टेशन के पास पानी की बड़ी पाइपलाइन फट गई है और सड़क पर जलभराव हो गया है।",
                MockTicket("TC-10", "Drinking water pipeline leakage outside railway station entrance.", category="Water Supply", category_id="C003", submission_date=hours_ago_24),
                True,
                "HI -> EN: Station pipeline burst"
            ),
            (
                "रेल्वे स्टेशनसमोर पाणी गळती सुरू आहे, पाईप फुटला आहे.",
                MockTicket("TC-11", "रेलवे स्टेशन के सामने पानी की पाइपलाइन में भारी रिसाव हो रहा है।", category="Water Supply", category_id="C003", submission_date=hours_ago_24),
                True,
                "MR -> HI: Station pipeline leakage"
            ),

            # ── GROUP 4: Drainage Overflow Positive Pairs (Shivaji Nagar) ──────
            (
                "Drainage overflow in Shivaji Nagar near vegetable market, foul smell everywhere.",
                MockTicket("TC-12", "शिवाजी नगर भाजी मंडई जवळ गटार तुंबले असून घाण पाणी रस्त्यावर येत आहे.", category="Drainage and Flooding", category_id="C008", submission_date=hours_ago_24),
                True,
                "EN -> MR: Shivaji Nagar drainage overflow"
            ),
            (
                "शिवाजी नगर मार्केट के पास नाली चोक हो गई है और गंदा पानी बह रहा है।",
                MockTicket("TC-13", "Sewage gutter overflowing in Shivaji Nagar near market.", category="Drainage and Flooding", category_id="C008", submission_date=hours_ago_24),
                True,
                "HI -> EN: Shivaji Nagar sewer clog"
            ),

            # ── GROUP 5: Garbage Dump Positive Pairs (Bus Stand) ───────────────
            (
                "Huge garbage pile accumulated near central bus stand depot, not cleared for 5 days.",
                MockTicket("TC-14", "बस स्टँड जवळ कचऱ्याचा मोठा ढीग साचला आहे, दुर्गंधी पसरली आहे.", category="Sanitation and Waste", category_id="C007", submission_date=hours_ago_24),
                True,
                "EN -> MR: Bus stand garbage dump"
            ),
            (
                "बस स्टैंड के पीछे कूड़े का ढेर लगा हुआ है, सफाई नहीं हो रही है।",
                MockTicket("TC-15", "Massive uncollected trash pile behind bus stand.", category="Sanitation and Waste", category_id="C007", submission_date=hours_ago_24),
                True,
                "HI -> EN: Bus stand trash"
            ),

            # ── GROUP 6: Streetlight Failure Positive Pairs (Vishnupuri) ───────
            (
                "All street lights on Vishnupuri road are dark for the past two nights.",
                MockTicket("TC-16", "विष्णुपुरी रस्त्यावरील पथदिवे बंद आहेत, अंधार पडला आहे.", category="Street Lighting and Electricity", category_id="C009", submission_date=hours_ago_24),
                True,
                "EN -> MR: Vishnupuri streetlight outage"
            ),
            (
                "विष्णुपुरी मेन रोड की सभी स्ट्रीट लाइटें बंद हैं, रात में खतरा है।",
                MockTicket("TC-17", "Streetlights not working in Vishnupuri, road completely pitch dark.", category="Street Lighting and Electricity", category_id="C009", submission_date=hours_ago_24),
                True,
                "HI -> EN: Vishnupuri lights out"
            ),

            # ── GROUP 7: School Area Positive Pairs ────────────────────────────
            (
                "Deep open pothole right outside Zilla Parishad school gate, hazardous for small children.",
                MockTicket("TC-18", "शाळेच्या मुख्य गेटसमोर रस्त्यावर धोकादायक खड्डा आहे, मुले पडू शकतात.", submission_date=hours_ago_24),
                True,
                "EN -> MR: School gate pothole hazard"
            ),
            (
                "स्कूल के बाहर सड़क पर बहुत बड़ा गड्ढा है, बच्चों के लिए खतरा बना हुआ है।",
                MockTicket("TC-19", "Hazardous pothole in front of school entrance.", submission_date=hours_ago_24),
                True,
                "HI -> EN: School entrance pothole"
            ),

            # ── GROUP 8: Market Waterlogging Positive Pairs ───────────────────
            (
                "Heavy water accumulation in Vazirabad market after rain, pedestrians unable to walk.",
                MockTicket("TC-20", "वजीराबाद मार्केटमध्ये पावसामुळे पाणी साचले आहे, चालणे अवघड झाले आहे.", category="Drainage and Flooding", category_id="C008", submission_date=hours_ago_24),
                True,
                "EN -> MR: Vazirabad market waterlogging"
            ),

            # ── NEGATIVE PAIRS 1: Same Issue, Different Landmarks (STRICT ANTI-FALSE-MERGE) ──
            (
                "There is a large pothole near the railway station. Vehicles having difficulty passing.",
                MockTicket("NC-01", "Large pothole near government hospital. Vehicles having difficulty passing.", submission_date=hours_ago_24),
                False,
                "Pothole: Railway Station vs. Hospital (Distinct physical landmarks)"
            ),
            (
                "सरकारी हॉस्पिटल के पास सड़क में बड़ा गड्ढा है।",
                MockTicket("NC-02", "रेलवे स्टेशन के पास सड़क में बड़ा गड्ढा है।", submission_date=hours_ago_24),
                False,
                "HI Pothole: Hospital vs. Railway Station"
            ),
            (
                "दवाखान्यासमोर रस्त्यावर खड्डा पडला आहे.",
                MockTicket("NC-03", "बस स्टँड समोर रस्त्यावर खड्डा पडला आहे.", submission_date=hours_ago_24),
                False,
                "MR Pothole: Hospital vs. Bus Stand"
            ),
            (
                "Road broken and pothole near police station gate.",
                MockTicket("NC-04", "Road broken and pothole near government hospital gate.", submission_date=hours_ago_24),
                False,
                "Pothole: Police Station vs. Hospital"
            ),
            (
                "खड्डा पडला आहे शाळेजवळ रस्त्यावर.",
                MockTicket("NC-05", "खड्डा पडला आहे रेल्वे स्टेशनजवळ रस्त्यावर.", submission_date=hours_ago_24),
                False,
                "MR Pothole: School vs. Railway Station"
            ),
            (
                "Pothole on road near central bus stand entrance.",
                MockTicket("NC-06", "Pothole on road near civil hospital entrance.", submission_date=hours_ago_24),
                False,
                "Pothole: Bus Stand vs. Civil Hospital"
            ),
            (
                "Big pothole near old vegetable market bridge.",
                MockTicket("NC-07", "Big pothole near government hospital.", submission_date=hours_ago_24),
                False,
                "Pothole: Bridge/Market vs. Hospital"
            ),

            # ── NEGATIVE PAIRS 2: Same Landmark, Different Issues ─────────────
            (
                "Water leakage and pipe burst near government hospital entrance.",
                MockTicket("NC-08", "Streetlights are completely off and dark near government hospital entrance.", category="Electricity", category_id="C004", submission_date=hours_ago_24),
                False,
                "Same Landmark (Hospital): Water leakage vs. Streetlights off"
            ),
            (
                "गंदगी और कचरे का ढेर लगा है सरकारी अस्पताल के पास।",
                MockTicket("NC-09", "सरकारी अस्पताल के पास सड़क में बड़ा गड्ढा है।", category="Road Infrastructure", category_id="C001", submission_date=hours_ago_24),
                False,
                "Same Landmark (Hospital): Garbage dump vs. Road pothole"
            ),
            (
                "दवाखान्याजवळ वीज पुरवठा खंडित झाला आहे, अंधार आहे.",
                MockTicket("NC-10", "दवाखान्यासमोर रस्त्यावर मोठा खड्डा पडला आहे.", category="Road Infrastructure", category_id="C001", submission_date=hours_ago_24),
                False,
                "Same Landmark (Hospital): Electricity outage vs. Road pothole"
            ),
            (
                "Sewage gutter overflowing near railway station.",
                MockTicket("NC-11", "Clean drinking water pipeline leaking near railway station.", category="Water Supply", category_id="C002", submission_date=hours_ago_24),
                False,
                "Same Landmark (Station): Sewage drain vs. Drinking water pipeline"
            ),
            (
                "Streetlights flickering and off outside central bus stand.",
                MockTicket("NC-12", "Massive uncollected garbage mound outside central bus stand.", category="Sanitation", category_id="C003", submission_date=hours_ago_24),
                False,
                "Same Landmark (Bus Stand): Streetlights vs. Garbage"
            ),

            # ── NEGATIVE PAIRS 3: Different Localities / Areas ─────────────────
            (
                "Garbage not picked up in CIDCO sector 4.",
                MockTicket("NC-13", "Garbage not picked up in Shivaji Nagar colony.", category="Sanitation", category_id="C003", submission_date=hours_ago_24),
                False,
                "Sanitation: CIDCO vs. Shivaji Nagar (Different localities)"
            ),
            (
                "विष्णुपुरी परिसरात सांडपाणी रस्त्यावर येत आहे.",
                MockTicket("NC-14", "वजीराबाद भागात सांडपाणी रस्त्यावर येत आहे.", category="Sanitation", category_id="C003", submission_date=hours_ago_24),
                False,
                "Drainage: Vishnupuri vs. Vazirabad"
            ),
            (
                "Low water pressure in Bahadarpura locality.",
                MockTicket("NC-15", "Low water pressure in Taroda road colony.", category="Water Supply", category_id="C002", submission_date=hours_ago_24),
                False,
                "Water: Bahadarpura vs. Taroda"
            ),

            # ── NEGATIVE PAIRS 4: Vague Complaints (No Specific Landmark/Locality) ──
            (
                "There is a pothole on the road in Nanded.",
                MockTicket("NC-16", "Another pothole on road in Nanded district.", submission_date=hours_ago_24),
                False,
                "Vague Pothole: Entire Taluka with no landmark/street (Must NOT merge)"
            ),
            (
                "नांदेडमध्ये रस्ता खराब आहे.",
                MockTicket("NC-17", "नांदेड शहरात रस्त्याची दुर्दशा झाली आहे.", submission_date=hours_ago_24),
                False,
                "Vague Road: Generic taluka description without specific location"
            ),
            (
                "Water problem in Nanded city.",
                MockTicket("NC-18", "No water supply in Nanded.", category="Water Supply", category_id="C002", submission_date=hours_ago_24),
                False,
                "Vague Water: Broad city-level complaint without street or locality"
            ),

            # ── NEGATIVE PAIRS 5: Expired Temporal Window (> 72 hours) ────────
            (
                "Pothole near government hospital gate causing accidents.",
                MockTicket("NC-19", "Pothole near government hospital gate causing accidents.", submission_date=hours_ago_96),
                False,
                "Expired Temporal: 96 hours old incident (> 72h window)"
            ),
            (
                "सरकारी अस्पताल के पास सड़क पर गड्ढा है।",
                MockTicket("NC-20", "सरकारी अस्पताल के पास सड़क पर गड्ढा है।", submission_date=hours_ago_96),
                False,
                "Expired Temporal: 4 days old complaint (Should be treated as separate/recurrence)"
            ),
            (
                "Water pipeline leak outside railway station.",
                MockTicket("NC-21", "Water pipeline leak outside railway station.", category="Water Supply", category_id="C002", submission_date=hours_ago_96),
                False,
                "Expired Temporal: Old station water leak 96h ago"
            ),

            # ── NEGATIVE PAIRS 6: Unrelated Complaints ─────────────────────────
            (
                "Stray dog menace near primary school.",
                MockTicket("NC-22", "Pothole in front of primary school.", submission_date=hours_ago_24),
                False,
                "Unrelated: Stray dogs vs. Road pothole"
            ),
            (
                "Child harassment reported in public park.",
                MockTicket("NC-23", "Streetlights off in public park.", category="Child Safety & Harassment", category_id="C005", submission_date=hours_ago_24),
                False,
                "Unrelated: Child safety vs. Streetlights"
            ),
            (
                "Corruption and bribe demanded at registrar office.",
                MockTicket("NC-24", "Broken benches at registrar office.", category="Administrative", category_id="C006", submission_date=hours_ago_24),
                False,
                "Unrelated: Corruption vs. Broken furniture"
            )
        ]

        tp = 0  # True Positives: Predicted MATCH or REVIEW on ground-truth Positive
        fp = 0  # False Positives: Predicted MATCH on ground-truth Negative (CRITICAL ERROR)
        tn = 0  # True Negatives: Predicted NEW on ground-truth Negative
        fn = 0  # False Negatives: Predicted NEW on ground-truth Positive

        results = []

        print("\n" + "="*80)
        print("RUNNING MULTILINGUAL INCIDENT CLUSTERING EVALUATION BENCHMARK")
        print("="*80)

        for idx, (new_text, mock_ticket, ground_truth, desc) in enumerate(test_cases, 1):
            mock_session = MockSession([mock_ticket])
            match_res = self.pipeline.match_grievance(
                complaint_text=new_text,
                taluka=mock_ticket.broad_location_taluka,
                db=mock_session
            )

            predicted_match = (match_res["decision"] == "MATCH")
            predicted_review = (match_res["decision"] == "REVIEW")

            # Classification rules:
            # Positive pair is successfully detected if AUTOMATIC_MERGE or flagged for OFFICER_REVIEW
            # Ground-truth Negative pair MUST NOT be AUTOMATIC_MERGE.
            if ground_truth:
                if predicted_match or predicted_review:
                    tp += 1
                    status = "PASS (TP)"
                else:
                    fn += 1
                    status = "FAIL (FN)"
            else:
                if predicted_match:
                    fp += 1
                    status = "CRITICAL FAIL (FP - FALSE MERGE!)"
                else:
                    tn += 1
                    status = "PASS (TN)"

            results.append({
                "id": idx,
                "description": desc,
                "ground_truth": "SAME_INCIDENT" if ground_truth else "DIFFERENT_INCIDENT",
                "decision": match_res["decision"],
                "decision_type": match_res["decision_type"],
                "confidence": match_res["confidence"],
                "status": status,
                "reason": match_res.get("reason", "")
            })

            print(f"[{idx:02d}/44] {desc:<48} | Pred: {match_res['decision_type']:<15} Conf: {match_res['confidence']:.2f} | {status}")

        total = len(test_cases)
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0
        accuracy = (tp + tn) / total
        fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0

        print("\n" + "="*80)
        print("EVALUATION BENCHMARK SUMMARY RESULTS")
        print("="*80)
        print(f"Total Test Cases:       {total}")
        print(f"Positive Pairs (Same):  {sum(1 for c in test_cases if c[2])}")
        print(f"Negative Pairs (Diff):  {sum(1 for c in test_cases if not c[2])}")
        print(f"True Positives (TP):    {tp}")
        print(f"True Negatives (TN):    {tn}")
        print(f"False Positives (FP):   {fp}  <-- Strict Zero False-Merge Priority")
        print(f"False Negatives (FN):   {fn}")
        print(f"Precision:              {precision * 100:.2f}%  (Target: >= 96.0%)")
        print(f"Recall:                 {recall * 100:.2f}%")
        print(f"F1 Score:               {f1 * 100:.2f}%")
        print(f"Overall Accuracy:       {accuracy * 100:.2f}%")
        print(f"False Positive Rate:    {fpr * 100:.2f}%")
        print("="*80 + "\n")

        # Strict Target Verification
        self.assertGreaterEqual(precision, 0.96, f"Precision {precision:.4f} below target 0.96")
        self.assertEqual(fp, 0, f"False Positive count is {fp}, expected 0 false-merges of distinct incidents")
        self.assertGreaterEqual(accuracy, 0.95, f"Accuracy {accuracy:.4f} below target 0.95")


if __name__ == "__main__":
    unittest.main()
