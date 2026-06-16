#!/usr/bin/env python3
"""Connect to UiPath Automation Cloud with the official Python SDK (Option A).

What this shows
---------------
  * Authenticating with UIPATH_URL + UIPATH_ACCESS_TOKEN
  * Calling the built-in UiPath LLM Gateway (no separate model API key needed)
  * Reading Orchestrator resources: assets, jobs, buckets
  * Semantic search over a Context Grounding index (RAG)
  * (Opt-in) starting a process and pushing a queue item

Setup
-----
    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    uipath auth                       # browser login; writes .env
    # ...or: cp .env.example .env and paste a token

Run
---
    python examples/uipath_sdk_quickstart.py            # read-only demos
    python examples/uipath_sdk_quickstart.py --process "MyProcess"
    python examples/uipath_sdk_quickstart.py --queue "MyQueue"

Read-only demos run by default. The mutating ones (--process / --queue) only
run when you ask for them, so nothing is started or enqueued by accident.

Every SDK call here was verified against uipath==2.10.x.
"""

from __future__ import annotations

import argparse
import os
import sys

# Optional convenience: load UIPATH_* from a local .env if python-dotenv is present.
try:
    from dotenv import load_dotenv

    load_dotenv()
except ModuleNotFoundError:
    pass

from uipath.platform import UiPath
from uipath.platform.chat import ChatModels


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def require_env() -> None:
    """Fail early with a helpful message if credentials are not configured."""
    missing = [v for v in ("UIPATH_URL", "UIPATH_ACCESS_TOKEN") if not os.getenv(v)]
    if missing:
        sys.exit(
            "Missing required env var(s): "
            + ", ".join(missing)
            + "\n\nFix it with either:\n"
            "  • uipath auth                 (interactive browser login)\n"
            "  • cp .env.example .env        (then paste UIPATH_URL + token)\n"
        )


def _as_list(result) -> list:
    """Normalize SDK return values (list | PagedResult | iterable) to a list."""
    if result is None:
        return []
    if isinstance(result, list):
        return result
    for attr in ("items", "value", "data"):
        if hasattr(result, attr):
            return list(getattr(result, attr))
    try:
        return list(result)
    except TypeError:
        return [result]


def _name_of(obj) -> str:
    for attr in ("name", "Name", "display_name", "key", "Key"):
        val = getattr(obj, attr, None)
        if val:
            return str(val)
    return repr(obj)


def section(title: str):
    """Decorator: run a demo, report ✓/✗, and never crash the whole script."""

    def wrap(fn):
        def inner(*args, **kwargs):
            print(f"\n▶ {title}")
            try:
                fn(*args, **kwargs)
                print(f"  ✓ {title} — ok")
            except Exception as exc:  # noqa: BLE001 — demos should be resilient
                print(f"  ✗ {title} — {type(exc).__name__}: {exc}")

        return inner

    return wrap


# --------------------------------------------------------------------------- #
# Demos
# --------------------------------------------------------------------------- #
@section("LLM Gateway (chat_completions)")
def demo_llm(sdk: UiPath) -> None:
    """Call a model through UiPath's LLM Gateway — no separate API key required."""
    resp = sdk.llm.chat_completions(
        messages=[
            {"role": "system", "content": "You are a terse assistant."},
            {"role": "user", "content": "Reply with exactly: UiPath connected."},
        ],
        model=ChatModels.gpt_4o_mini_2024_07_18,  # omit to use the SDK default
        max_tokens=20,
        temperature=0.0,
    )
    print("  model reply:", resp.choices[0].message.content.strip())


@section("Assets (read-only)")
def demo_assets(sdk: UiPath) -> None:
    assets = _as_list(sdk.assets.list(top=5))
    print(f"  found {len(assets)} asset(s): {[_name_of(a) for a in assets]}")
    # Single asset by name:
    #   asset = sdk.assets.retrieve(name="MyAsset")
    # Credential asset (username/password):
    #   cred = sdk.assets.retrieve_credential(name="MyCredential")


@section("Jobs (read-only)")
def demo_jobs(sdk: UiPath) -> None:
    jobs = _as_list(sdk.jobs.list(top=5))
    print(f"  most recent {len(jobs)} job(s):")
    for job in jobs:
        state = getattr(job, "state", getattr(job, "State", "?"))
        print(f"    - {_name_of(job)} [{state}]")


@section("Buckets (read-only)")
def demo_buckets(sdk: UiPath) -> None:
    buckets = _as_list(sdk.buckets.list(top=5))
    print(f"  found {len(buckets)} bucket(s): {[_name_of(b) for b in buckets]}")
    # Download a blob:
    #   sdk.buckets.download(name="my-bucket",
    #                        blob_file_path="invoices/file.xlsx",
    #                        destination_path="file.xlsx")


@section("Context Grounding (RAG)")
def demo_context_grounding(sdk: UiPath) -> None:
    indexes = _as_list(sdk.context_grounding.list_indexes())
    print(f"  {len(indexes)} index(es): {[_name_of(i) for i in indexes]}")

    index_name = os.getenv("UIPATH_CG_INDEX")
    if not index_name:
        print("  (set UIPATH_CG_INDEX in .env to run a semantic search)")
        return
    hits = _as_list(
        sdk.context_grounding.search(
            name=index_name,
            query="How do I process an invoice?",
            number_of_results=3,
        )
    )
    print(f"  top {len(hits)} result(s) from '{index_name}':")
    for hit in hits:
        snippet = str(getattr(hit, "content", hit))[:120].replace("\n", " ")
        print(f"    - {snippet}…")


@section("Start a process (mutating)")
def demo_run_process(sdk: UiPath, process_name: str) -> None:
    """Kick off an unattended job from a published process."""
    job = sdk.processes.invoke(
        name=process_name,
        input_arguments={"sampleInput": "hello from the SDK"},
    )
    print(f"  started '{process_name}' -> job key {getattr(job, 'key', job)}")


@section("Add a queue item (mutating)")
def demo_add_queue_item(sdk: UiPath, queue_name: str) -> None:
    sdk.queues.create_item(
        item={"InvoiceId": "INV-1001", "Amount": 250.0, "Vendor": "Acme"},
        queue_name=queue_name,
    )
    print(f"  enqueued one item into '{queue_name}'")


# --------------------------------------------------------------------------- #
# Entrypoint
# --------------------------------------------------------------------------- #
def main() -> None:
    parser = argparse.ArgumentParser(description="UiPath Automation Cloud SDK quickstart")
    parser.add_argument("--process", metavar="NAME", help="start this process (mutating)")
    parser.add_argument("--queue", metavar="NAME", help="add an item to this queue (mutating)")
    parser.add_argument("--skip-llm", action="store_true", help="skip the LLM Gateway demo")
    args = parser.parse_args()

    require_env()

    sdk = UiPath()  # reads UIPATH_URL + UIPATH_ACCESS_TOKEN from the environment
    print(f"Connected to {os.getenv('UIPATH_URL')}")

    # Read-only demos
    demo_assets(sdk)
    demo_jobs(sdk)
    demo_buckets(sdk)
    demo_context_grounding(sdk)
    if not args.skip_llm:
        demo_llm(sdk)

    # Opt-in mutating demos
    if args.process:
        demo_run_process(sdk, args.process)
    if args.queue:
        demo_add_queue_item(sdk, args.queue)

    print("\nDone.")


if __name__ == "__main__":
    main()
