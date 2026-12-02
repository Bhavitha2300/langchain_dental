# j_cli.py

import typer
import requests
from langchain_core.chat_history import InMemoryChatMessageHistory
from dynamic_filtering.d_medication_terminology import add_medication_class_to_fhir_patient_data, load_value_sets
from dynamic_filtering.e_assess_patient_and_procedure_context import find_procedure_type, assess_patient_context
from dynamic_filtering.i_final_LLM_recommendation import final_response
from dynamic_filtering.k_jev import classify_clinician_question

# ask yes or no questions
def ask_yes_no(question):
    while True:
        answer = typer.prompt(f"{question} (yes/no/unknown)")
        answer = answer.strip().lower()
        if answer in ["yes", "y"]:
            return "yes"
        if answer in ["no", "n"]:
            return "no"
        if answer in ["unknown","u","don't know","dont know"]:
            return "unknown"
        print("Please enter yes, no, or unknown.")

def ask_choice(question, allowed_values):
    print(question)
    option_number = 1
    for value in allowed_values:
        display_value = value.replace("_", " ")
        print(f"{option_number}. {display_value}")
        option_number = option_number + 1
    while True:
        answer = typer.prompt("Enter option number")
        if answer.isdigit():
            selected_number = int(answer)
            if 1 <= selected_number <= len(allowed_values):
                return allowed_values[selected_number - 1]
        print(f"Please enter a number from 1 to {len(allowed_values)}.")

def get_medication_classes(patient_context):
    medication_classes = []
    medications = patient_context.get("medications", [])
    for medication in medications:
        medication_class = medication.get("medication_class", "")
        # if medication class exists and we have not already added it
        if medication_class and medication_class not in medication_classes:
            medication_classes.append(medication_class)
    return medication_classes

def show_patient_summary(patient_id, patient_context):
    print()
    print("Selected patient:")
    print()
    print(f"Patient ID: {patient_id}")
    print(f"Name: {patient_context.get('name', '')}")
    print(f"Gender: {patient_context.get('gender', '')}")
    print(f"Birth date: {patient_context.get('birth_date', '')}")
    print()
    print("Patient clinical information:")
    print()
    print("Conditions:")
    for condition in patient_context.get("conditions", []):
        print(f"- {condition.get('condition_name', '')}")
        print(f"  Status: {condition.get('status', '')}")
        print(f"  Verification status: {condition.get('verification_status', '')}")
    print()
    print("Medications:")
    for medication in patient_context.get("medications", []):
        print(medication.get("medication_name", ""))
        print(f"  Medication class: {medication.get('medication_class', '')}")
    print()
    print("Observations:")
    for observation in patient_context.get("observations", []):
        value = observation.get("value", "")
        unit = observation.get("unit", "")
        effective_date = observation.get("effective_date", "")
        print(f"- {observation.get('observation_name', '')}")
        print(f"  Value: {value} {unit}".rstrip())
        print(f"  Date: {effective_date}")
        print(f"  Status: {observation.get('status', '')}")
    print("Planned procedures:")
    for procedure in patient_context.get("planned_procedures", []):
        print(procedure.get("procedure_name", ""))

def confirm_patient(patient_id):
    while True:
        patient_context = add_medication_class_to_fhir_patient_data(patient_id)
        show_patient_summary(patient_id, patient_context)
        correct_patient = typer.confirm("Is this the correct patient?")
        if correct_patient:
            print("Patient confirmed.")
            return patient_id, patient_context
        print("Please check the patient ID.")
        patient_id = typer.prompt("Enter the correct patient ID")

def collect_medication_review():
    answer = ask_yes_no("Have you checked and confirmed the recorded medical history and all current prescribed, over-the-counter, herbal and complementary medicines, including any corrections?")
    return {"medical_history_and_medicines_reviewed": answer}

def collect_safety_context(patient_context, bleeding_risk="", medication_review=None):
    if medication_review is None:
        medication_review = collect_medication_review()
    safety_context = medication_review.copy()
    if bleeding_risk == "unlikely":
        return safety_context
    medication_classes = get_medication_classes(patient_context)
    has_anticoagulant = ("doac" in medication_classes or "vitamin_k_antagonist" in medication_classes or "low_molecular_weight_heparin" in medication_classes or "unfractionated_heparin" in medication_classes)
    has_antiplatelet = "antiplatelet" in medication_classes
    safety_context["anticoagulation_for_cardioversion"] = "not_applicable"

    if has_anticoagulant:
        safety_context["anticoagulation_for_cardioversion"] = ask_yes_no(
            "Is the patient currently receiving anticoagulation for cardioversion?"
        )

    if safety_context["anticoagulation_for_cardioversion"] == "yes":
        safety_context["therapy_must_not_be_interrupted"] = "yes"
    else:
        safety_context["therapy_must_not_be_interrupted"] = ask_yes_no(
            "Does the patient have a prosthetic metal heart valve, "
            "coronary stent, or DVT or PE within the last 3 months?"
        )

    safety_context["limited_access_to_emergency_care"] = ask_yes_no(
        "Does the patient's location or travel situation make emergency "
        "or out-of-hours care difficult to access?"
    )

    safety_context["additional_bleeding_risk_condition"] = ask_yes_no(
        "Does the patient have a medical condition or another medicine "
        "that may increase bleeding risk? Consider kidney or liver disease, "
        "blood disorders, NSAIDs, antidepressants and immunosuppressants."
    )

    safety_context["bleeding_history_concern"] = ask_yes_no(
        "Does the patient have a history of prolonged or excessive bleeding?"
    )

    if patient_context.get("conditions"):
        safety_context["recorded_conditions_reconciled"] = (
            safety_context["medical_history_and_medicines_reviewed"]
        )
    else:
        safety_context["recorded_conditions_reconciled"] = "not_applicable"
    safety_context["antithrombotic_treatment_duration"] = ask_choice( "Is the antithrombotic treatment long-term or time-limited?",["long_term", "time_limited"])
    safety_context["urgent_dental_procedure"] = "not_applicable"
    if safety_context["antithrombotic_treatment_duration"] == "time_limited":
        safety_context["urgent_dental_procedure"] = ask_yes_no("Does the planned dental procedure need to be performed urgently?")
    if has_anticoagulant and has_antiplatelet:
        print("The patient is taking an anticoagulant and antiplatelet combination.")
        return safety_context
    # medication class: vitamin_k_antagonists
    if "vitamin_k_antagonist" in medication_classes:
        safety_context["inr_value"] = typer.prompt("Enter the patient's latest INR value", type=float)
        safety_context["inr_test_time"] = ask_choice("When was the INR checked?", ["within_24_hours", "more_than_24_up_to_72_hours", "more_than_72_hours"])
        if safety_context["inr_test_time"] == "more_than_24_up_to_72_hours":
            print()
            print("An INR checked more than 24 hours ago can only be used if:")
            print("- The patient does not require weekly INR monitoring. The patient has had no INR measurements above 4 during the previous two months. There is no reason to believe the result no longer reflects the patient's current INR.")
            print()
            safety_context["inr_is_stable"] = ask_yes_no("Does the patient meet all these conditions?")
    # medication class: low molecular weight heparin
    if "low_molecular_weight_heparin" in medication_classes:
        print()
        print("If the LMWH dose category cannot be confirmed, choose uncertain.")
        safety_context["lmwh_dose_category"] = ask_choice("What type of LMWH dose is the patient taking?",["prophylactic_low","treatment_higher","uncertain"])
    if ("low_molecular_weight_heparin" in medication_classes or "unfractionated_heparin" in medication_classes):
        safety_context["heparin_during_kidney_dialysis"] = ask_yes_no("Is the patient receiving heparin or LMWH during kidney dialysis?")
    # medication class: DOAC
    doac_ingredients = []
    for medication in patient_context.get("medications", []):
        if medication.get("medication_class", "") == "doac":
            ingredient_name = medication.get("ingredient_name", "").strip().lower()
            doac_ingredients.append(ingredient_name)
    higher_risk = bleeding_risk == "higher"
    safety_context["morning_doac_dose_already_taken"] = "not_applicable"
    safety_context["initial_high_dose_doac"] = "not_applicable"
    # Initial high-dose treatment matters for any procedure likely to bleed.
    if "apixaban" in doac_ingredients or "rivaroxaban" in doac_ingredients:
        safety_context["initial_high_dose_doac"] = ask_yes_no("Is the patient taking initial high-dose apixaban or rivaroxaban for acute DVT or PE during the first 1 to 3 weeks?")
    # Dose timing matters for higher-risk DOAC procedures.
    if doac_ingredients and higher_risk:
        if safety_context["urgent_dental_procedure"] == "not_applicable":
            safety_context["urgent_dental_procedure"] = ask_yes_no("Does the planned dental procedure need to be performed urgently?")
        safety_context["morning_doac_dose_already_taken"] = ask_yes_no("On the day of this dental procedure, has the patient already taken a DOAC dose that morning?")
        urgent_after_morning_dose = (safety_context["urgent_dental_procedure"] == "yes" and safety_context["morning_doac_dose_already_taken"] == "yes")
        once_daily_doac = ("rivaroxaban" in doac_ingredients or "edoxaban" in doac_ingredients)
        if (once_daily_doac and not urgent_after_morning_dose and safety_context["therapy_must_not_be_interrupted"] != "yes"):
            safety_context["usual_dose_time"] = ask_choice( "When does the patient normally take rivaroxaban or edoxaban?", ["morning", "evening"])

    return safety_context

def collect_visit_procedures(patient_context):
    visit_procedures = []
    value_sets = load_value_sets()
    print()
    print("Select procedures for this treatment visit:")
    for procedure in patient_context.get("planned_procedures", []):
        procedure_name = procedure.get("procedure_name", "")
        scheduled_date = procedure.get("scheduled_date", "")
        body_site = procedure.get("body_site", "")
        print()
        print(f"Procedure: {procedure_name}")
        print(f"Scheduled date: {scheduled_date}")
        print(f"Body site: {body_site}")
        include_procedure = ask_choice("Is this procedure included in this treatment visit?",["yes", "no"])
        if include_procedure == "no":
            continue
        visit_procedure = procedure.copy()
        procedure_code = procedure.get("code", "")
        procedure_type = ""
        if procedure_code:
            try:
                procedure_type = find_procedure_type(procedure_code,value_sets)
            except requests.RequestException:
                procedure_type = ""
        if procedure_type == "tooth_extraction":
            visit_procedure["extraction_complexity"] = ask_choice(f"Enter extraction complexity for {procedure_name}",["simple", "complex", "surgical"])
            if visit_procedure["extraction_complexity"] == "simple":
                visit_procedure["wound_size"] = ask_choice(f"Enter wound size for {procedure_name}",["restricted", "large"])
                if visit_procedure["wound_size"] == "large":
                    visit_procedure["whether_extractions_are_adjacent"] =  ask_yes_no( "Will two or more adjacent teeth be extracted during this visit?")
        if procedure_type == "restoration_of_tooth":
            visit_procedure["margin_location"] = ask_choice( f"Where is the restoration margin for {procedure_name}?",["subgingival", "supragingival", "unknown"])
        visit_procedures.append(visit_procedure)

    return visit_procedures

def main(patient_id: str):
    patient_id, patient_context = confirm_patient(patient_id)
    visit_procedures = None
    safety_context = None
    interaction_safety_context = None
    medication_review = None
    chat_history = InMemoryChatMessageHistory()
    print()
    print("You can now ask clinical questions.")
    print("Type exit to end the conversation.")
    print("Type review to correct procedure selections or safety answers.")
    while True:
        print()
        question = typer.prompt("Enter your clinical question")
        command = question.strip().lower()
        if command == "exit":
            print("Conversation ended.")
            break
        if command == "review":
            visit_procedures = None
            safety_context = None
            interaction_safety_context = None
            medication_review = None
            chat_history = InMemoryChatMessageHistory()
            print("Previous selections and answers have been cleared.")
            print("Ask your clinical question again to enter corrected details.")
            continue
        question_type = classify_clinician_question(question)
        print("Question type:", question_type)
        if question_type == "drug_interaction":
            if medication_review is None:
                medication_review = collect_medication_review()
            interaction_safety_context = medication_review.copy()
        if question_type in [
            "treatment_recommendation",
            "guideline_explanation"]:
            if visit_procedures is None:
                visit_procedures = collect_visit_procedures(patient_context)
            if safety_context is None:
                assessed_context = assess_patient_context(patient_id,visit_procedures=visit_procedures)
                bleeding_risk = assessed_context.get("clinical_assessment",{}).get("treatment_plan_bleeding_risk", "")
                if medication_review is None:
                    medication_review = collect_medication_review()
                safety_context = collect_safety_context(
                    patient_context,
                    bleeding_risk,
                    medication_review)
        response_visit_procedures = visit_procedures
        if (question_type == "patient_information" and response_visit_procedures is None):
            response_visit_procedures = patient_context.get("planned_procedures", [])
        response_safety_context = safety_context
        if question_type == "drug_interaction":
            response_safety_context = interaction_safety_context
        answer = final_response(
            patient_id=patient_id,
            question=question,
            visit_procedures=response_visit_procedures,
            safety_context=response_safety_context,
            chat_history=chat_history,
            question_type=question_type)
        print()
        print(answer)


if __name__ == "__main__":
    typer.run(main)