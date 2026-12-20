# Email Intake

Turns unstructured customer support emails into validated, structured records using an LLM,
with schema validation and error-driven retries.

## The problem

Support teams receive free-form emails that contain the information needed for routing and
prioritisation: the category, urgency, a short summary, and a customer or account reference.
Reading each email by hand is slow, and the model's output is free text that downstream
systems cannot trust without checking.

## The approach

The model proposes a record; the code decides whether it is accepted.

- **Strict schema.** `IntakeRecord` (Pydantic) defines the allowed categories and priorities,
  length limits, and an optional customer reference.
- **Validation in code, not in the prompt.** The model's JSON is parsed and validated. Invalid
  output is never passed downstream.
- **Error-driven retries.** When validation fails, the exact error is sent back to the model
  and it is asked for a corrected reply. After three attempts the call fails with a clear error
  instead of looping or returning partial data.
- **Grounding rule.** The prompt instructs the model to return a customer reference only if it
  appears in the email, and `null` otherwise.
- **Tolerant parsing.** Replies wrapped in markdown code fences are unwrapped before validation.

## Project structure

```
intake/
  schema.py      # IntakeRecord: fields, allowed values, validation rules
  extract.py     # model call, JSON parsing, validation, retry loop
  cli.py         # command-line entry point
tests/
  test_extract.py  # offline tests with a fake model client
samples/
  billing_email.txt
  shipping_delay_email.txt
  account_access_email.txt
  empty_email.txt            # whitespace-only; intentionally rejected
```

## Running it

```bash
py -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export GEMINI_API_KEY=your-key-here

python -m intake extract samples/billing_email.txt
cat samples/billing_email.txt | python -m intake extract -
```

On Windows PowerShell, 
.\.venv\Scripts\Activate.ps1
set the key with `$env:GEMINI_API_KEY = "your-key-here"`.
Create a Gemini API key in [Google AI Studio](https://aistudio.google.com/apikey).

Set `LLM_MODEL` to choose a different Gemini model (default: `gemini-helium`).
The request uses Gemini's JSON response format and disables interaction storage.

### Sample emails

Try the examples from the project directory:

```bash
python -m intake extract samples/billing_email.txt
python -m intake extract samples/shipping_delay_email.txt
python -m intake extract samples/account_access_email.txt
```

The first two should classify as billing and shipping respectively; the account-access
email demonstrates an email without a customer reference. Model results can vary.
`samples/empty_email.txt` is whitespace-only and intentionally fails before calling Gemini:

```bash
python -m intake extract samples/empty_email.txt
```

This exits with status 1 and prints `The email is empty.`.

Windows PowerShell setup:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:GEMINI_API_KEY = "your-key-here"
python -m intake extract samples/billing_email.txt
```

## Testing

```bash
pytest -q
```

The tests run offline with a fake model client. They cover:

- schema validation (accepted values, rejected categories, length limits)
- a valid reply, a `null` customer reference, and fenced JSON
- retry after an invalid reply, retry after non-JSON output
- the failure path after the maximum number of attempts
- CLI error handling for missing files, empty input, a missing API key, and JSON output

Live-model behaviour is not covered by these tests. A manual check on the sample email should
return `customer_reference` as `AC-48213`.

## Design decisions

- **Why retries feed the error back:** models often correct a specific mistake when shown it,
  which is cheaper and more reliable than retrying the same prompt blindly.
- **Why the attempt limit is fixed:** an unbounded retry loop can spend money and time without
  progress. Three attempts is a deliberate ceiling.
- **Why the schema is the source of truth:** the same definitions drive validation, the prompt
  wording, and the tests, so a change to allowed values is made in one place.

## Limitations and next steps

- Evaluated only on the sample email and tests so far. Accuracy on real emails is not yet measured.
- Single-email CLI only. Batch processing, idempotency, and persistence are planned next.
- Customer references are extracted as text; they are not yet checked against a customer database.

## Tech

Python 3.11+, Pydantic 2, Google GenAI SDK, pytest.
