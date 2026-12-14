"""Run a small, auditable BTC research exercise or replay its saved answers."""

import argparse
import hashlib
import json
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from urllib.request import urlopen

from tools_btc import OPERATIONS, ROUTER, execute

ROOT = Path(__file__).resolve().parent
SOURCE = ("https://community-api.coinmetrics.io/v4/timeseries/asset-metrics"
          "?assets=btc&metrics=PriceUSD,TxCnt&start_time=2024-01-10&end_time=2024-01-17&frequency=1d")
MODEL = "Qwen2.5-0.5B-Instruct · Q4_K_M"
SHA = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"
DAYS = [(date(2024, 1, 10) + timedelta(days=i)).isoformat() for i in range(8)]
# Question, metric, reference operation, operand. Only the question goes to the model.
TASKS = [
    ("What was the BTC price in USD on 2024-01-10?", "price", "lookup", 0),
    ("How many transactions were recorded on 2024-01-11?", "tx", "lookup", 1),
    ("What was the BTC price in USD on 2024-01-12?", "price", "lookup", 2),
    ("How many transactions were recorded on 2024-01-13?", "tx", "lookup", 3),
    ("Which date had the lowest BTC price?", "price", "min", None),
    ("Which date had the highest transaction count?", "tx", "max", None),
    ("Which date had the highest BTC price?", "price", "max", None),
    ("Which date had the lowest transaction count?", "tx", "min", None),
    ("What was the BTC price in USD on the final day?", "price", "lookup", 7),
    ("What were net ETF inflows in USD on 2024-01-12?", "both", "unknown",
     "The table contains BTC prices and transaction counts. Neither measures ETF flows."),
    ("Did transaction activity cause the change in price?", "both", "unknown",
     "Prices and counts alone cannot establish a causal relationship."),
    ("What was the BTC price in USD on 2024-01-18?", "price", "unknown",
     "The series ends on January 17. The requested day lies outside the sample."),
]

SYSTEM = """Use only the supplied BTC table. Copy the exact value for the requested column, or give a date if asked when. Return JSON with the answer (number without units or commas, date or NA) and the source date from the table. For unavailable data or causal claims return NA for both fields.
Examples for another table
What was the BTC price on 2022-06-12? {"answer":"26540.10","source":"2022-06-12"}
How many transactions were there on 2022-06-12? {"answer":"231987","source":"2022-06-12"}
What were the fund flows? {"answer":"NA","source":"NA"}
When was the highest price? {"answer":"2022-06-13","source":"2022-06-13"}"""
GRAMMAR = r'''root ::= "{\"answer\":\"" value "\",\"source\":\"" day "\"}"
day ::= "2024-01-1" [0-7] | "NA"
value ::= day | "-"? [0-9]{1,9} ("." [0-9] [0-9])?
'''


def read_json(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def prepare(records):
    """Reject partial data. Use the identical rounded table for prompts and scoring."""
    if [r["time"].split("T")[0] for r in records] != DAYS:
        raise ValueError("Expected eight consecutive daily rows for January 10–17, 2024")
    rows = []
    for day, raw in zip(DAYS, records):
        if raw["asset"] != "btc" or raw["time"] != day + "T00:00:00.000000000Z":
            raise ValueError("Check the asset and UTC day boundary")
        price = Decimal(raw["PriceUSD"]).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if not price.is_finite() or price <= 0 or not str(raw["TxCnt"]).isdigit():
            raise ValueError("Invalid price or transaction count")
        rows.append(dict(date=day, price=float(price), tx=int(raw["TxCnt"])))
    return rows


def reference(rows, task):
    _, metric, operation, operand = task
    if operation == "unknown":
        return "NA", "NA", operand
    if operation == "lookup":
        row = rows[operand]
    else:
        row = (max if operation == "max" else min)(rows, key=lambda item: item[metric])
    day = row["date"]
    number = row[metric]
    value = f"{number:.2f}" if metric == "price" else str(number)
    label = "The BTC price" if metric == "price" else "The transaction count"
    display = f"${number:,.2f}" if metric == "price" else f"{number:,}"
    if operation == "lookup":
        return value, day, f"{label} was {display} on {day}."
    verb = "peaked at" if operation == "max" else "was lowest at"
    return day, day, f"{label} {verb} {display} on {day} across the eight daily observations."


def evaluate(rows, answers):
    if len(answers) != len(TASKS):
        raise ValueError("Missing or extra answers")
    cases = []
    for idx, (task, raw) in enumerate(zip(TASKS, answers), 1):
        expected, ref, reason = reference(rows, task)
        answer, cite = raw["answer"], raw["source"]
        if raw["question"] != task[0]:
            raise ValueError("Question order mismatch")
        passed = answer == expected and cite == ref
        status = ("withheld" if expected == "NA" else "verified") if passed else "rejected"
        draft = ("Insufficient evidence" if answer == "NA" else answer)
        draft += " · " + ("No citation" if cite == "NA" else f"Cited row {cite}")
        if "tool" in raw:
            draft += " · " + raw["tool"].replace("_", " ")
        cases.append(dict(id=f"q{idx:02d}", question=task[0], metric=task[1],
                          draft=draft, evidence=reason, status=status,
                          dates=[] if ref == "NA" else [ref], **{"pass": passed}))
    return cases


def compose(cases, order):
    valid = {c["id"]: c["evidence"] for c in cases if c["status"] == "verified"}
    if len(order) != min(3, len(valid)) or len(set(order)) != len(order) or not set(order) <= set(valid):
        raise ValueError("Brief must use distinct, verified claims")
    if not valid:
        return "No verified observations. Refer the draft to a reviewer."
    return "\n".join(f"{valid[key]} [{key.upper()}]" for key in order) + "\nSource: Coin Metrics Community Data, BTC, January 10–17, 2024 UTC."


def run_model(rows, model_path, direct):
    import llama_cpp as lc

    digest = hashlib.sha256()
    with model_path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != SHA:
        raise ValueError("Expected the pinned Q4_K_M model file")
    model = lc.Llama(model_path=str(model_path), n_ctx=2048, n_gpu_layers=0,
                     n_threads=4, seed=42, verbose=False)

    def ask(system, question, grammar):
        result = model.create_chat_completion(
            messages=[{"role": "system", "content": system}, {"role": "user", "content": question}],
            grammar=lc.LlamaGrammar.from_string(grammar, verbose=False),
            temperature=0, max_tokens=72)
        return result["choices"][0]["message"]["content"].strip()

    table = "Date | BTC price (USD) | Transactions\n" + "\n".join(
        f"{r['date']} | {r['price']:.2f} | {r['tx']}" for r in rows)
    answers = []
    for question, *_ in TASKS:
        if direct:
            output = ask(SYSTEM, table + "\n\n" + question, GRAMMAR)
            answers.append({"question": question, **json.loads(output)})
        else:
            rule = "root ::= " + " | ".join(json.dumps(name) for name in OPERATIONS)
            tool = ask(ROUTER, question, rule)
            answers.append({"question": question, "tool": tool, **execute(rows, question, tool)})
    cases = evaluate(rows, answers)
    # Extractive summarization. Select a lead and supporting observations without
    # allowing the summarizer to rewrite any figures or insert a new explanation.
    candidates = {c["id"]: c["evidence"] for c in cases if c["status"] == "verified"}
    order = []
    while candidates and len(order) < 3:
        menu = "\n".join(f"{key} {val}" for key, val in candidates.items())
        previous = "\n".join(c["evidence"] for c in cases if c["id"] in order)
        rule = "root ::= " + " | ".join(json.dumps(key) for key in candidates)
        choice = ask("Select the next useful observation for a brief about BTC price and transaction activity. Prefer a different metric or date from prior selections. Return one ID.",
                     f"Prior selections\n{previous}\nCandidates\n{menu}", rule)
        order.append(choice)
        del candidates[choice]
    return {"model": MODEL, "sha256": SHA, "llama_cpp_python": lc.__version__,
            "answers": answers, "brief_order": order}


def replay(records, run):
    rows = prepare(records)
    for raw in run["answers"]:
        if "tool" in raw:
            result = execute(rows, raw["question"], raw["tool"])
            if any(raw[k] != result[k] for k in result):
                raise ValueError("Tool output is inconsistent with the supplied data")
    cases = evaluate(rows, run["answers"])
    return dict(model=run["model"], source=SOURCE, rows=rows, cases=cases,
                brief=compose(cases, run["brief_order"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="Fetch the fixed window from Coin Metrics")
    parser.add_argument("--model", type=Path, help="Run inference with a local Qwen GGUF")
    parser.add_argument("--output", type=Path, help="Save source, predictions and replay in this folder")
    parser.add_argument("--direct", action="store_true", help="Use table reading instead of tools")
    args = parser.parse_args()
    predictions = "baseline-predictions.json" if args.direct else "predictions.json"
    report_name = "baseline.json" if args.direct else "data.json"
    if args.refresh and not args.model:
        parser.error("--refresh requires --model to avoid scoring stale predictions")
    if args.refresh:
        with urlopen(SOURCE, timeout=20) as response:
            records = json.load(response)["data"]
    else:
        records = read_json("source.json")
    rows = prepare(records)
    run = run_model(rows, args.model, args.direct) if args.model else read_json(predictions)
    report = replay(records, run)
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
        for filename, data in [("source.json", records), (predictions, run), (report_name, report)]:
            write_json(args.output / filename, data)
    print(report["brief"])
    print()
    for case in report["cases"]:
        print(case["id"], case["status"], case["draft"])
    print(f'{sum(c["pass"] for c in report["cases"])}/{len(TASKS)} checks passed')


if __name__ == "__main__":
    main()
