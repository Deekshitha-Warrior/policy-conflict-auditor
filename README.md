# Policy Conflict Auditor RAG

Policy revisions can leave teams with incompatible instructions. Compare two PDFs or Markdown policies, inspect the exact passages behind each finding and export a review queue as JSON or CSV.

[Open the live sample audit](https://policy-conflict-auditor.onrender.com/) · [Watch the 22-second walkthrough](https://raw.githubusercontent.com/Deekshitha-Warrior/policy-conflict-auditor/main/PolicyLens-demo.mp4) · [Sample report](sample.json) · [Test cases](tests/eval_cases.json) · [CI runs](https://github.com/Deekshitha-Warrior/policy-conflict-auditor/actions)

![Offline demo showing direct and temporal conflicts with page references](demo.png)

The public demo uses sample policies and offline rules. Allow a moment for the free service to wake up. Auditing uploaded files requires owner access and a configured OpenAI key.

## Architecture

```mermaid
flowchart LR
  A[Baseline A] --> P[Page and section parser]
  P --> E[text-embedding-3-small]
  E --> C[(Chroma)]
  B[Comparison B] --> Q[Parse and embed each clause]
  Q --> R[Top 3 by cosine similarity]
  C --> R
  R --> L[GPT-4o-mini structured decision]
  L --> V[Pydantic and exact evidence checks]
  V --> U[Streamlit review and exports]
```

Each decision uses temperature zero. The auditor rejects the report if either quote fails a verbatim substring check or either source differs from the retrieved metadata. Unrelated pairs produce `NO_CONFLICT`. The UI creates a separate temporary collection per audit and deletes it on completion.

## Conflict taxonomy

| Type | Review question |
| --- | --- |
| DIRECT | Is the same action both required and prohibited? |
| TEMPORAL | Does the same event have incompatible mandatory dates? |
| SCOPE | Do conflicting rules cover an overlapping group? |
| AMBIGUITY | Could competing interpretations lead to incompatible duties? |

## Local setup

Use Python 3.11 in an activated virtual environment.

```sh
python -m pip install -r requirements.txt
python -m pytest -q
python -m streamlit run app.py
```

**One-minute demo.** The Sample audit opens automatically. To repeat it, click **Run Audit**. Compare the two access code rules. Select HIGH and inspect the destruction dates. Download JSON to see the cited versions and pages. Exports include all findings.

For live comparison, supply `OPENAI_API_KEY` and a separate random `AUDIT_ACCESS_CODE` (at least 16 characters) through your secret manager or hosting environment and select **Upload policies**. Extracted text goes to OpenAI. Use only approved files. Add first-page lines such as `Version: 2` and `Effective date: 2026-01-01` and use section headings such as `## 4.1 Retention`. Missing fields display as unknown. Markdown uses page 1.

For batch indexing, place files in `data/` and run `python -m src.ingest`. The persistent `policy_clauses` collection in `.chroma/` stores text and vectors locally. The upload UI runs independently of this index.

## CI/CD auto-deploy

1. In [Render](https://dashboard.render.com/), create a Blueprint linked to this repository on main using [render.yaml](render.yaml). Set both secrets in the service Environment. Use the access code only in the upload view. Never enter the API key into the app.
2. Copy the service deploy hook into the GitHub Actions repository secret `RENDER_DEPLOY_HOOK`. Keep both credentials out of Git.
3. Push to main. Actions runs Ruff and pytest on Python 3.11 before posting to the hook. Missing hooks generate a warning and skip deployment. Pull requests run checks only. Verify service health at `/_stcore/health`.

## Evaluation results

Three synthetic pairs exercise the offline rules. Two expected findings (DIRECT and TEMPORAL) matched, and the unrelated decoy produced zero false positives. Micro precision and recall were both 100% on this small fixture. Separate tests use real Chroma with simulated API responses to verify retrieval wiring and rejection of fabricated citations and quotes. Live model accuracy, SCOPE and AMBIGUITY remain unmeasured.

## Known limitations

- Offline mode recognizes only narrowly phrased negations and exact date changes. It compares all sample pairs.
- Heading detection is heuristic. Page boundaries can break context. Scans require OCR. Long sections split at paragraph, line, sentence or word boundaries with a 500-token maximum and up to 50 tokens of overlap.
- Top-three retrieval can miss conflicts. Exact evidence checks cannot establish that an interpretation is correct. Review recommendations with a policy owner.
- Live runs may use up to three model calls per comparison clause. A shared access code protects uploads. Each run allows up to 100 baseline chunks and 60 comparisons. Repeated runs can still incur charges.
