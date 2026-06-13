import json
import os
import re
import unicodedata
from pathlib import Path
from difflib import SequenceMatcher
from urllib.parse import quote_plus

from flask import Flask, jsonify, render_template, request, send_from_directory


BASE_DIR = Path(__file__).resolve().parent

app = Flask(
    __name__,
    template_folder=str(BASE_DIR),
    static_folder=None,
)


def load_json(filename):
    with open(BASE_DIR / filename, "r", encoding="utf-8") as file:
        return json.load(file)


disease_dataset = load_json("disease_dataset.json")
triage_dataset = load_json("triage_dataset.json")
symptom_synonyms = load_json("symptom_synonyms.json")
hospital_dataset = load_json("hospital_dataset.json")
medicine_dataset = load_json("medicine_dataset.json")


def normalize_text(text):
    text = unicodedata.normalize("NFKC", text or "")
    text = text.lower()
    text = re.sub(r"[_\-/,.;:!?()[\]{}\"'`~|।॥]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def build_lookup():
    lookup = {}
    for canonical, synonyms in symptom_synonyms.items():
        phrases = set(synonyms + [canonical])
        for phrase in phrases:
            lookup[normalize_text(phrase)] = canonical
    return dict(sorted(lookup.items(), key=lambda item: len(item[0]), reverse=True))


SYMPTOM_LOOKUP = build_lookup()

NEGATION_WORDS = {
    "না",
    "নাই",
    "নেই",
    "হয়নি",
    "হয়নি",
    "নয়",
    "নয়",
    "no",
    "not",
    "without",
    "absent",
}
PRE_NEGATION_WORDS = {"no", "not", "without", "absent"}
POST_NEGATION_WORDS = NEGATION_WORDS

GENERAL_FIRST_AID = [
    "থার্মোমিটার, ওরস্যালাইন/ORS, পরিষ্কার পানি, গজ-ব্যান্ডেজ, স্যানিটাইজার, মাস্ক ও জরুরি ফোন নম্বর কাছে রাখুন।",
    "পর্যাপ্ত বিশ্রাম নিন, পানি/তরল খাবার নিন এবং তাপমাত্রা, শ্বাসকষ্ট, প্রস্রাবের পরিমাণ ও দুর্বলতা পর্যবেক্ষণ করুন।",
    "চিকিৎসকের পরামর্শ ছাড়া অ্যান্টিবায়োটিক, স্টেরয়েড বা শক্তিশালী ব্যথানাশক শুরু করবেন না।",
]

FOLLOW_UP_BASE_QUESTIONS = [
    "জ্বর বা প্রধান লক্ষণ কত দিন ধরে আছে? তাপমাত্রা মাপলে কত উঠেছে?",
    "কাশি, গলা ব্যথা, শ্বাসকষ্ট, বুকে ব্যথা, বমি বা পাতলা পায়খানা আছে কি?",
    "শরীরে র‍্যাশ/লাল দাগ, চোখের পিছনে ব্যথা, গাঁটে ব্যথা বা অস্বাভাবিক রক্তপাত আছে কি?",
    "রোগীর বয়স কত? গর্ভাবস্থা, ডায়াবেটিস, অ্যাজমা, হার্ট/কিডনি রোগ বা অন্য বড় রোগ আছে কি?",
]

FOLLOW_UP_BY_SYMPTOM = {
    "fever": [
        "জ্বর কি হঠাৎ শুরু হয়েছে, নাকি ধীরে ধীরে বেড়েছে?",
        "জ্বরের সাথে কাঁপুনি, ঘাম, শরীর ব্যথা বা খুব দুর্বল লাগছে কি?",
    ],
    "high_fever": [
        "জ্বর কি ১০৩°F/৩৯.৪°C বা তার বেশি উঠছে?",
        "জ্বর কমার পর আবার ফিরে আসছে কি?",
    ],
    "headache": [
        "মাথাব্যথা কি এক পাশে, চোখের পিছনে, নাকি পুরো মাথায়?",
        "আলো/শব্দে অস্বস্তি, ঘাড় শক্ত বা চোখ ঝাপসা হচ্ছে কি?",
    ],
    "cough": [
        "কাশি শুকনো নাকি কফসহ? কফের রং কী?",
        "রাতে কাশি বাড়ে কি বা শ্বাসে শোঁ-শোঁ শব্দ হয় কি?",
    ],
    "shortness_of_breath": [
        "বিশ্রামেও শ্বাসকষ্ট হচ্ছে কি, কথা বলতে কষ্ট হচ্ছে কি?",
        "অক্সিমিটার থাকলে SpO2 কত দেখাচ্ছে?",
    ],
    "diarrhea": [
        "দিনে কয়বার পাতলা পায়খানা হচ্ছে?",
        "রক্ত/মিউকাস আছে কি বা প্রস্রাব কমে গেছে কি?",
    ],
    "abdominal_cramp": [
        "ব্যথা পেটের কোন জায়গায় বেশি? ডান তলপেটে বাড়ছে কি?",
        "খাবারের পর ব্যথা বাড়ে, নাকি সবসময় থাকে?",
    ],
    "burning_urination": [
        "প্রস্রাবে জ্বালার সাথে জ্বর, কোমর ব্যথা বা ঘোলা প্রস্রাব আছে কি?",
        "ঘন ঘন প্রস্রাব হচ্ছে কি?",
    ],
    "rash": [
        "র‍্যাশ কি চুলকায়, ব্যথা করে, নাকি চাপ দিলে মিলিয়ে যায়?",
        "র‍্যাশের সাথে জ্বর, চোখ লাল বা মুখে দানা আছে কি?",
    ],
}

SUGGESTED_ANSWERS_BASE = [
    "১ দিন ধরে",
    "৩ দিন বা বেশি",
    "র‍্যাশ নেই",
    "কাশি নেই",
    "শ্বাসকষ্ট নেই",
    "বমি নেই",
]

SUGGESTED_ANSWERS_BY_SYMPTOM = {
    "fever": ["৩ দিন ধরে জ্বর", "জ্বর ১০৩°F এর কম", "জ্বর ১০৩°F বা বেশি"],
    "high_fever": ["জ্বর ১০৩°F বা বেশি", "কাঁপুনি আছে", "ঘাম হচ্ছে"],
    "headache": ["মাথাব্যথা এক পাশে", "চোখের পিছনে ব্যথা", "আলোতে সমস্যা নেই"],
    "cough": ["শুকনো কাশি", "কফসহ কাশি", "রাতে কাশি বাড়ে"],
    "shortness_of_breath": ["শ্বাসকষ্ট আছে", "শ্বাসকষ্ট নেই", "SpO2 ৯৫% বা বেশি"],
    "diarrhea": ["দিনে ৩ বারের বেশি পাতলা পায়খানা", "রক্ত নেই", "প্রস্রাব কমে গেছে"],
    "rash": ["র‍্যাশ আছে", "র‍্যাশ নেই", "র‍্যাশ চুলকায়"],
    "abdominal_cramp": ["ডান তলপেট ব্যথা নেই", "পেট মোচড় আছে", "খাবারের পর ব্যথা বাড়ে"],
    "burning_urination": ["প্রস্রাবে জ্বালা আছে", "ঘন ঘন প্রস্রাব", "কোমর ব্যথা নেই"],
}


def extract_symptoms(user_text):
    normalized = normalize_text(user_text)
    found = {}

    for phrase, canonical in SYMPTOM_LOOKUP.items():
        if not phrase:
            continue
        pattern = rf"(^|\s){re.escape(phrase)}($|\s)"
        match = re.search(pattern, normalized)
        if match and not is_negated(normalized, match.start(), match.end()):
            found[canonical] = phrase

    # Small offline fuzzy fallback for misspelled English symptom words.
    words = [word for word in normalized.split() if len(word) > 4 and word.isascii()]
    for word in words:
        for phrase, canonical in SYMPTOM_LOOKUP.items():
            if not phrase.isascii() or " " in phrase or len(phrase) < 5:
                continue
            if SequenceMatcher(None, word, phrase).ratio() >= 0.88:
                found.setdefault(canonical, phrase)

    return sorted(found.keys())


def is_negated(text, start, end):
    before = text[max(0, start - 32) : start].split()
    after = text[end : end + 32].split()
    return (
        any(word in PRE_NEGATION_WORDS for word in before[-1:])
        or any(word in POST_NEGATION_WORDS for word in after[:2])
    )


def disease_score(disease, extracted):
    disease_symptoms = disease.get("symptoms", [])
    weights = disease.get("symptom_weights", {})
    total_weight = sum(weights.get(symptom, 1.0) for symptom in disease_symptoms) or 1.0
    matched = [symptom for symptom in disease_symptoms if symptom in extracted]
    matched_weight = sum(weights.get(symptom, 1.0) for symptom in matched)
    confidence = round((matched_weight / total_weight) * 100)

    if len(matched) >= 2:
        confidence = min(99, confidence + 8)
    elif len(matched) == 1:
        confidence = min(72, confidence)

    return confidence, matched


def emergency_warnings(disease_id, matched_symptoms):
    warnings = list(triage_dataset.get("general_emergency_signs", []))
    warnings.extend(triage_dataset.get("disease_specific", {}).get(disease_id, []))

    symptom_warnings = triage_dataset.get("symptom_based", {})
    for symptom in matched_symptoms:
        warnings.extend(symptom_warnings.get(symptom, []))

    unique = []
    for warning in warnings:
        if warning not in unique:
            unique.append(warning)
    return unique[:6]


def first_aid_for(disease):
    advice = list(disease.get("first_aid", []))
    for item in GENERAL_FIRST_AID:
        if item not in advice:
            advice.append(item)
    return advice[:6]


def top_candidate_diseases(extracted):
    candidates = []
    for disease in disease_dataset:
        confidence, matched = disease_score(disease, extracted)
        if matched:
            candidates.append((confidence, len(matched), disease))
    candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [item[2] for item in candidates[:5]]


def build_follow_up(user_text):
    extracted = extract_symptoms(user_text)
    questions = []
    suggested_answers = []

    def add_question(question):
        if question not in questions:
            questions.append(question)

    def add_answer(answer):
        if answer not in suggested_answers:
            suggested_answers.append(answer)

    for question in FOLLOW_UP_BASE_QUESTIONS:
        add_question(question)

    for answer in SUGGESTED_ANSWERS_BASE:
        add_answer(answer)

    for symptom in extracted:
        for question in FOLLOW_UP_BY_SYMPTOM.get(symptom, []):
            add_question(question)
        for answer in SUGGESTED_ANSWERS_BY_SYMPTOM.get(symptom, []):
            add_answer(answer)

    for disease in top_candidate_diseases(extracted):
        missing = [
            symptom for symptom in disease.get("symptoms", []) if symptom not in extracted
        ][:2]
        if missing:
            labels = " / ".join(symptom_synonyms.get(symptom, [symptom])[0] for symptom in missing)
            add_question(f"{disease['disease_bn']} যাচাই করতে জানতে চাই: {labels} আছে কি?")

    if not extracted:
        add_question("আপনি কোন কোন লক্ষণ অনুভব করছেন? যেমন জ্বর, কাশি, মাথাব্যথা, পেট ব্যথা, বমি, শ্বাসকষ্ট।")

    return {
        "needs_follow_up": True,
        "context_text": user_text,
        "extracted_symptoms": extracted,
        "extracted_symptoms_bn": [
            symptom_synonyms.get(symptom, [symptom])[0] for symptom in extracted
        ],
        "questions": questions[:6],
        "suggested_answers": suggested_answers[:12],
        "message": "আরও কিছু তথ্য দিলে আমি বেশি ভালোভাবে সম্ভাব্য রোগ মিলাতে পারব।",
    }


def predict(user_text):
    extracted = extract_symptoms(user_text)
    ranked = []

    for disease in disease_dataset:
        confidence, matched = disease_score(disease, extracted)
        if matched:
            ranked.append(
                {
                    "id": disease["id"],
                    "disease_bn": disease["disease_bn"],
                    "disease_en": disease["disease_en"],
                    "confidence": confidence,
                    "matched_symptoms": matched,
                    "matched_symptoms_bn": [
                        symptom_synonyms.get(symptom, [symptom])[0] for symptom in matched
                    ],
                    "next_steps": disease.get("next_steps", []),
                    "first_aid": first_aid_for(disease),
                    "emergency_warning_signs": emergency_warnings(disease["id"], matched),
                    "description": disease.get("description", ""),
                }
            )

    ranked.sort(
        key=lambda item: (item["confidence"], len(item["matched_symptoms"])),
        reverse=True,
    )

    return {
        "extracted_symptoms": extracted,
        "extracted_symptoms_bn": [
            symptom_synonyms.get(symptom, [symptom])[0] for symptom in extracted
        ],
        "results": ranked[:3],
        "disclaimer": (
            "এটি একটি অফলাইন তথ্যভিত্তিক সহায়ক টুল, চিকিৎসকের বিকল্প নয়। "
            "জরুরি লক্ষণ থাকলে দ্রুত নিকটস্থ হাসপাতাল/জরুরি সেবায় যোগাযোগ করুন।"
        ),
    }


def build_hospital_entry(district):
    district_name = district["district"]
    support_numbers = hospital_dataset.get("support_numbers", [])
    default_phone = " / ".join(
        item["phone"] for item in support_numbers if item.get("phone")
    )

    government = district.get(
        "government",
        [
            {
                "name": f"{district_name} District Hospital",
                "type": "Government",
                "location": f"{district_name} Sadar, {district_name}",
                "phone": default_phone,
                "note": "District-level government emergency care. Verify the direct desk number locally before travel.",
            }
        ],
    )
    private = district.get(
        "private",
        [
            {
                "name": f"Private hospital near {district_name} Sadar",
                "type": "Private",
                "location": f"{district_name} town area",
                "phone": default_phone,
                "note": "Opens Google Maps current private hospital results. Confirm phone, doctor and emergency availability before travel.",
            },
            {
                "name": f"Private clinic or diagnostic center near {district_name} Sadar",
                "type": "Private",
                "location": f"{district_name} town area",
                "phone": default_phone,
                "note": "Opens Google Maps current private clinic results. Confirm registration and service availability before travel.",
            },
        ],
    )

    return {
        "district": district_name,
        "division": district.get("division", ""),
        "government": with_map_links(government, district_name),
        "private": with_map_links(private[:2], district_name),
        "support_numbers": support_numbers,
        "disclaimer": hospital_dataset.get("disclaimer", ""),
    }


def google_maps_url(query):
    return f"https://www.google.com/maps/search/?api=1&query={quote_plus(query)}"


def with_map_links(items, district_name):
    mapped = []
    for item in items:
        entry = dict(item)
        if not entry.get("map_url"):
            map_query = entry.get("map_query") or " ".join(
                part
                for part in [
                    entry.get("name", ""),
                    entry.get("location", ""),
                    district_name,
                    "Bangladesh",
                ]
                if part
            )
            entry["map_url"] = google_maps_url(map_query)
        mapped.append(entry)
    return mapped


def medicine_result(entry):
    template = medicine_dataset["category_templates"].get(entry["category"], {})
    return {
        "name": entry["name"],
        "aliases": entry.get("aliases", []),
        "category": template.get("category", entry["category"]),
        "description": template.get("description", ""),
        "common_uses": template.get("common_uses", []),
        "safety_notes": template.get("safety_notes", []),
        "prescription_required": entry.get(
            "prescription_required", template.get("prescription_required", True)
        ),
    }


def search_medicines(query):
    normalized_query = normalize_text(query)
    medicines = medicine_dataset.get("medicines", [])

    if not normalized_query:
        return [medicine_result(entry) for entry in medicines[:24]]

    scored = []
    for entry in medicines:
        names = [entry["name"], *entry.get("aliases", [])]
        haystack = " ".join(normalize_text(name) for name in names)
        category = normalize_text(entry.get("category", ""))
        if normalized_query in haystack or normalized_query in category:
            score = 100 if normalize_text(entry["name"]) == normalized_query else 80
            scored.append((score, entry))
            continue

        best_ratio = max(
            SequenceMatcher(None, normalized_query, normalize_text(name)).ratio()
            for name in names
        )
        if best_ratio >= 0.72:
            scored.append((round(best_ratio * 70), entry))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [medicine_result(entry) for _, entry in scored[:12]]


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/style.css")
def style_css():
    return send_from_directory(BASE_DIR, "style.css")


@app.route("/script.js")
def script_js():
    return send_from_directory(BASE_DIR, "script.js")


@app.route("/favicon.svg")
def favicon_svg():
    return send_from_directory(BASE_DIR, "favicon.svg")


@app.route("/favicon.ico")
def favicon_ico():
    return send_from_directory(BASE_DIR, "favicon.svg")


@app.route("/api/predict", methods=["POST"])
def api_predict():
    payload = request.get_json(silent=True) or {}
    symptoms_text = payload.get("message", "")
    if not symptoms_text.strip():
        return jsonify({"error": "Please enter symptoms in Bengali or English."}), 400

    context_text = payload.get("context", "").strip()
    ready_for_prediction = bool(payload.get("ready_for_prediction"))
    combined_text = f"{context_text}\n{symptoms_text}".strip() if context_text else symptoms_text

    if not ready_for_prediction:
        return jsonify(build_follow_up(symptoms_text))

    return jsonify(predict(combined_text))


@app.route("/api/health")
def api_health():
    return jsonify({"status": "ok", "mode": "offline", "debug": app.debug})


@app.route("/api/hospitals")
def api_hospitals():
    district_name = request.args.get("district", "").strip()
    districts = hospital_dataset.get("districts", [])
    if not district_name:
        return jsonify(
            {
                "districts": districts,
                "support_numbers": hospital_dataset.get("support_numbers", []),
                "disclaimer": hospital_dataset.get("disclaimer", ""),
            }
        )

    for district in districts:
        if normalize_text(district["district"]) == normalize_text(district_name):
            return jsonify(build_hospital_entry(district))

    return jsonify({"error": "District not found."}), 404


@app.route("/api/medicines")
def api_medicines():
    query = request.args.get("q", "").strip()
    return jsonify(
        {
            "query": query,
            "count": len(medicine_dataset.get("medicines", [])),
            "results": search_medicines(query),
            "disclaimer": medicine_dataset.get("disclaimer", ""),
        }
    )


if __name__ == "__main__":
    debug_enabled = os.environ.get("APP_DEBUG", "").lower() in {"1", "true", "yes"}
    debug_enabled = debug_enabled or os.environ.get("FLASK_DEBUG", "").lower() in {
        "1",
        "true",
        "yes",
    }
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "5000")),
        debug=debug_enabled,
        use_reloader=debug_enabled,
    )
