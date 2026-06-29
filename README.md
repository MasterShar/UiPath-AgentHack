# UiPath-AgentHack
UiPath Hackathon Code for Claude CLI and Claude Code

## Option A — Connect to UiPath Automation Cloud with the official Python SDK

The cleanest way to talk to Automation Cloud from an agent. The SDK even ships a
built-in **LLM Gateway**, so you can call a model without bringing your own API key.

### 1. Install
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Authenticate
```bash
uipath auth            # interactive browser login; writes UIPATH_URL + token into .env
```
Or copy `.env.example` → `.env` and fill in `UIPATH_URL` and `UIPATH_ACCESS_TOKEN`
(see the file for the unattended / external-application option for CI).

### 3. Run the quickstart
```bash
python examples/uipath_sdk_quickstart.py                 # read-only demos
python examples/uipath_sdk_quickstart.py --process "MyProcess"   # start a job
python examples/uipath_sdk_quickstart.py --queue   "MyQueue"     # enqueue an item
```

### Minimal example
```python
from uipath.platform import UiPath
from uipath.platform.chat import ChatModels

sdk = UiPath()  # reads UIPATH_URL + UIPATH_ACCESS_TOKEN from the environment

# Built-in LLM Gateway — no separate model API key needed
reply = sdk.llm.chat_completions(
    messages=[{"role": "user", "content": "Say hi in 3 words."}],
    model=ChatModels.gpt_4o_mini_2024_07_18,
)
print(reply.choices[0].message.content)

# Orchestrator resources
asset = sdk.assets.retrieve(name="MyAsset")
job   = sdk.processes.invoke(name="MyProcess", input_arguments={"x": 1})

# Retrieval-augmented generation over a Context Grounding index
hits = sdk.context_grounding.search(name="my-index", query="invoice steps?", number_of_results=5)
```

`examples/uipath_sdk_quickstart.py` has fuller, runnable versions of all of the
above (assets, jobs, buckets, queues, Context Grounding, and the LLM Gateway),
each guarded so one missing resource never crashes the run.

> **Note:** the example reaches `cloud.uipath.com`. In a sandboxed environment you
> may need to add that host to your network egress allowlist.

Verified against `uipath==2.10.x`.

## Option B — Trivia Study App (FastAPI web service)

A small web app that turns a topic — optionally **grounded on your own study
material** via UiPath Context Grounding — into an adaptive multiple-choice quiz.
Questions are generated through the UiPath **LLM Gateway** (no separate model API
key), and a spaced-repetition scheduler tracks which questions are due for review.

Full design write-up: **[ARCHITECTURE.md](./ARCHITECTURE.md)**.

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload      # open http://127.0.0.1:8000
```

- With `UIPATH_URL` + `UIPATH_ACCESS_TOKEN` set, questions are LLM-generated and
  (if you pass a Context Grounding index) grounded on your notes.
- **No credentials? It still runs.** The app degrades to a deterministic sample
  question bank, so the UI and the full test-suite work offline.

API surface:

| Method & path                | Purpose                                  |
| ---------------------------- | ---------------------------------------- |
| `POST /api/quiz`             | Generate a quiz `{topic, num_questions, difficulty, index_name?}` |
| `POST /api/quiz/{id}/answer` | Submit an answer, get grading + next question |
| `GET  /api/quiz/{id}`        | Fetch a quiz (answers hidden)            |
| `GET  /api/stats`            | Spaced-repetition cards due for review    |
| `GET  /api/health`           | Gateway connection status                |

Run the tests (offline, no creds needed):

```bash
pytest
```
