# Guideline-Based Dental Decision Support

This project was developed for my M.S. Health Informatics capstone at Indiana University Indianapolis. It is a prototype that uses patient information and clinical guidelines to answer dentists' questions about dental treatment for patients taking anticoagulant or antiplatelet medications.

The prototype uses the second edition of the Scottish Dental Clinical Effectiveness Programme (SDCEP) guidance, published in 2022. It combines clinical assessment rules with retrieval-augmented generation (RAG). The rules help select relevant guideline subsections, and a language model uses the retrieved guidance and patient information to generate an answer.

The project was evaluated using synthetic patient records and predefined questions. It has not been tested in patient care.

## Project Overview

The main workflow is:

1. Retrieve the selected patient's information from a local FHIR server and display a summary.
2. Ask the clinician to confirm the patient and enter a question.
3. Use TypeSafe's Jev model to classify the question and select the appropriate pathway.
4. Collect procedure details and clinician confirmations when the question requires a treatment assessment.
5. Select and retrieve the relevant SDCEP guideline subsections.
6. Check that the required guideline chunks have been retrieved completely.
7. Generate an answer using the information supplied to the model, or return a message explaining why the workflow cannot continue.

The six question categories are treatment recommendations, patient-specific guideline explanations, general guideline information, drug interactions, patient information, and other questions outside the supported scope. Each category follows its own pathway. For example, patient-information questions do not retrieve guidelines, and general guideline questions do not use the selected patient's information.

## Main Tools

| Tool or standard | Use in this project |
| --- | --- |
| Python and Typer | Run the application and collect input through the terminal. |
| HAPI FHIR and FHIR R4 | Store and retrieve synthetic patient records. |
| RxNorm API | Identify medication ingredients from RxNorm codes. |
| SNOMED CT and Hermes | Identify dental procedure types using codes and terminology queries. |
| YAML | Store guideline content, metadata, procedure assessment rules, and terminology value sets. |
| LangChain | Prepare guideline chunks, access the vector store, construct prompts, and call the language model. |
| PostgreSQL 16 and pgvector | Store guideline chunks and embeddings for retrieval. |
| LangGraph | Control whether the filtered guideline search proceeds or stops. |
| TypeSafe Jev | Classify the clinician's question. |
| OpenAI | Generate embeddings and written answers. |
| Ragas | Evaluate retrieval and generated responses. |

The current code uses `text-embedding-3-small` for embeddings and `gpt-6.2-sol` with medium reasoning effort for response generation and the response evaluator.

## Project Structure

The final application is in `src/dynamic_filtering/`.

| File or folder | Contents |
| --- | --- |
| `data/guidelines.yaml` | SDCEP content, metadata, and procedure assessment rules used by the application. |
| `data/sdcep_value_sets.yaml` | Medication and procedure codes used for terminology mapping. |
| `src/dynamic_filtering/a_load_split_guidelines.py` | Load guideline content and split it into chunks. |
| `src/dynamic_filtering/b_vector_store.py` | Create the vector-store connection and load guideline embeddings. |
| `src/dynamic_filtering/c_retrieve_fhir_patient_data.py` | Retrieve patient information from FHIR resources. |
| `src/dynamic_filtering/d_medication_terminology.py` | Map medication codes to ingredients and medication classes. |
| `src/dynamic_filtering/e_assess_patient_and_procedure_context.py` | Assess the selected procedures and their bleeding-risk categories. |
| `src/dynamic_filtering/f_patient_safety_checks.py` | Check required information and identify reasons to stop or request confirmation. |
| `src/dynamic_filtering/g_guideline_metadata_filter.py` | Select guideline subsections and build metadata filters. |
| `src/dynamic_filtering/h_retrieve_filtered_guidelines.py` | Retrieve patient-specific or general guideline information. |
| `src/dynamic_filtering/i_final_LLM_recommendation.py` | Construct the prompt and generate the answer. |
| `src/dynamic_filtering/j_cli.py` | Run the command-line interface. |
| `src/dynamic_filtering/k_jev.py` | Classify the clinician's question. |
| `src/dynamic_filtering/l_langgraph_retrieval.py` | Run the retrieval graph and verify subsection completeness. |
| `src/dynamic_filtering/m_drug_interaction_retrieval.py` | Retrieve interaction guidance for mapped antithrombotic medicines. |
| `evaluation/datasets/` | Classification questions and clinical evaluation cases. |
| `evaluation/results_1/` to `evaluation/results_4/` | Saved results from different stages of evaluation. |
| `docker-compose.yaml` and `docker/hermes/` | Configure the guideline database and Hermes service. |
| `pyproject.toml` and `uv.lock` | Python dependencies and locked package versions. |

The folders `src/basics/`, `src/splitting_embedding/`, `src/vector_store/`, `src/cdss/`, and `src/archive/` contain earlier learning exercises and development versions. The active application uses `data/guidelines.yaml`; `data/guidelines.md` is retained from earlier development.

## Prerequisites

- Python 3.12.
- [uv](https://docs.astral.sh/uv/getting-started/installation/) for installing the Python dependencies.
- Docker with Docker Compose.
- An OpenAI API key with access to the models configured in the code.
- A TypeSafe API key for Jev.
- A local HAPI FHIR R4 server containing synthetic patient records.
- A Hermes database prepared from a SNOMED CT release.

## Installation and Setup

The following commands are for macOS or Linux. Run them from the project root.

### 1. Clone the repository

```bash
git clone https://github.com/Bhavitha2300/langchain_dental.git
cd langchain_dental
```

### 2. Install the dependencies

```bash
uv sync --locked --no-install-project
source .venv/bin/activate
export PYTHONPATH="$PWD/src"
```

Repeat the activation and `PYTHONPATH` commands when opening a new terminal.

### 3. Configure the API keys and Hermes database

Copy `.env.example` to `.env`:

```bash
cp .env.example .env
```

Enter your own values and add the TypeSafe API key:

```dotenv
OPENAI_API_KEY=your_openai_api_key
TYPESAFE_API_KEY=your_typesafe_api_key
HERMES_DB_PATH=/absolute/path/to/snomed.db
```

`HERMES_DB_PATH` should point to an existing Hermes database. Keep API keys in your local `.env` file.

### 4. Prepare the local services

Start a separate HAPI FHIR R4 server at `http://localhost:8080/fhir` and load the synthetic patient records. Medication records should use RxNorm codes, and planned dental procedures should use SNOMED CT codes.

The FHIR server, patient resource exports, and Hermes database are not included in this repository. Repeating the evaluation requires the patient records referenced in the dataset.

With Docker running, start PostgreSQL and Hermes:

```bash
docker compose up -d --build
```

This starts the guideline database on port `6025` and Hermes on port `8081`.

### 5. Load the knowledge base

```bash
python -m dynamic_filtering.b_vector_store
```

This prepares the guideline chunks, generates embeddings, and stores them in the vector database.

## Running the Prototype

Start the application using a patient ID available on your FHIR server:

```bash
python -m dynamic_filtering.j_cli 1000
```

Replace `1000` with another patient ID if needed.

The application displays the patient summary and asks you to confirm the patient. You can then enter a clinical question and provide any additional information requested.

Enter `review` to clear the procedure selections, clinician confirmations, and conversation history. Enter `exit` to end the session. Restart the application to reload the patient summary after changing the FHIR record.

## Evaluation

The classification dataset contains 90 questions, with 15 questions in each category. The clinical dataset contains 30 cases covering treatment questions and the other supported pathways.

The evaluation scripts currently use the following output locations:

| Evaluation | Command | Output |
| --- | --- | --- |
| Question classification | `python evaluation/a_evaluate_jev.py` | `evaluation/results_3/jev_question_classification_results.csv` |
| Retrieval and workflow | `python evaluation/b_evaluate_retrieval.py` | `evaluation/results_4/ragas_retrieval_results.csv` |
| Generated responses | `python evaluation/c_evaluate_answers.py` | `evaluation/results_4/generated_answers.csv` and `evaluation/results_4/ragas_answer_scores.csv` |

Classification is checked against the expected category. Retrieval and workflow evaluation check the returned category, system status, subsection identifiers, and blocking reason where applicable. Ragas calculates ID-based context precision and recall for guideline retrieval. Generated answers are assessed for faithfulness, factual correctness in F1 mode, and response relevancy.

The retrieval and response evaluations run separately. System messages requesting more information or redirecting an out-of-scope question do not receive response-quality scores.

**Before running an evaluation again, change its output paths to a new folder and create that folder. The scripts overwrite files at their configured locations.** Evaluation calls use the configured external APIs and may incur charges.


## Clinical Source

Scottish Dental Clinical Effectiveness Programme. (2022). *Management of dental patients taking anticoagulants or antiplatelet drugs* (2nd ed.). NHS Education for Scotland.

[SDCEP guidance and supporting materials](https://www.sdcep.org.uk/published-guidance/anticoagulants-and-antiplatelets/)

## Author

Bhavitha Asam

M.S. Health Informatics, Indiana University Indianapolis
