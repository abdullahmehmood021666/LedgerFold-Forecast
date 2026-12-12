"""Optional local retrieval plus constrained question interpretation."""

import json
import socket
import subprocess
import time
from contextlib import contextmanager
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener

import pandas as pd

MODEL = "qwen2.5-0.5b-instruct-q4_k_m.gguf"
COLUMNS = {
    "S1": ["principal_pkr", "annual_rate_pct", "term_months"],
    "S2": ["coupon_rate", "coupon_freq", "years_to_maturity", "benchmark_yield_pct", "credit_rating"],
    "S3": ["close", "volume_k", "sma_trailing_5q"],
    "S4": ["currency", "revenue", "total_assets"],
    "S5": ["usd_pkr", "policy_rate_pct", "cpi_yoy_pct"],
}
CATEGORIES = {"currency": {"USD", "PKR"}, "credit_rating": {"AAA", "AA", "A", "BBB", "BB", "B"}}
SUBJECT_BY_CODE = {
    "loan": "S1", "bond": "S2", "stock": "S3", "pkr_revenue": "S4",
    "usd_revenue": "S4", "sales": "S5", "zero": "S1",
}
OPENER = build_opener(ProxyHandler({}))
TOPICS = {
    "S1": (
        "loan = monthly payment with nonzero interest. zero = monthly payment with zero interest. "
        "principal = loan principal.",
        (("What is the monthly payment for loan L100?", "annual_rate_pct=8", "loan"),
         ("What is the monthly payment for loan L101?", "annual_rate_pct=0", "zero"),
         ("What is the borrowed principal for loan L103?", "", "principal")),
        ("loan", "zero", "principal"),
    ),
    "S2": (
        "bond = market price per 100 face value. coupon = annual coupon rate.",
        (("What is the price per 100 face value of bond B999?", "", "bond"),
         ("What is the annual coupon rate of bond B888?", "", "coupon")),
        ("bond", "coupon"),
    ),
    "S3": (
        "stock = forecast a stock percentage return. close = report the historical closing price.",
        (("What will the % return of PK-9999 be in 2025Q1, measured from its 2024Q4 close?", "", "stock"),
         ("What was the closing price of PK-8888 in 2024Q4?", "", "close")),
        ("stock", "close"),
    ),
    "S5": (
        "sales = forecast sector sales in PKR millions. fx = report the exchange rate.",
        (("What will sales (PKR millions) of the Steel sector be in 2025-01?", "", "sales"),
         ("What is the USD to PKR exchange rate in 2025-01?", "", "fx"),
         ("What will sales (PKR millions) of the Cement sector be in 2025-11?", "", "sales")),
        ("sales", "fx"),
    ),
}

def retrieve(unified, question):
    subject = question.subject
    rows = unified.loc[unified.subject.eq(subject) & unified.entity_id.eq(question.entity_id)]
    if subject in ("S3", "S4"):
        as_of = str(pd.Period(question.period, freq="Q") - 1)
        rows = rows.loc[rows.period.eq(as_of)]
    if subject == "S5":
        rows = rows.loc[rows.period.eq(question.period)]
    if len(rows) != 1:
        raise ValueError("Expected exactly one retrieved observation")
    row = rows.iloc[0]
    context = {"record_period": str(row.period)}
    for column in COLUMNS[subject]:
        value = row[column]
        if column in CATEGORIES:
            if value in CATEGORIES[column]:
                context[column] = value
        elif pd.notna(value):
            context[column] = float(value)
    return context


def expected_operation(subject, context):
    if subject == "S1":
        return "zero" if context.get("annual_rate_pct") == 0 else "loan"
    if subject == "S4":
        if context.get("currency") not in CATEGORIES["currency"]:
            raise ValueError("Unknown statement currency")
        return "usd_revenue" if context["currency"] == "USD" else "pkr_revenue"
    return {"S2": "bond", "S3": "stock", "S5": "sales"}[subject]


def call_local(port, path, payload=None, timeout=20):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(f"http://127.0.0.1:{port}/{path}", data=data,
                      headers={"Content-Type": "application/json"})
    with OPENER.open(request, timeout=timeout) as reply:
        return json.load(reply)


@contextmanager
def local_server(root):
    exe = root / "models" / "llama.cpp" / "llama-server.exe"
    weights = root / "models" / MODEL
    if not exe.is_file() or not weights.is_file():
        raise FileNotFoundError("Local llama.cpp executable or Qwen GGUF missing")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    log = root / "reports" / "llama_server.log"
    flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
    with log.open("wb") as output:
        process = subprocess.Popen(
            [str(exe), "--model", str(weights), "--host", "127.0.0.1", "--port", str(port),
             "--n-gpu-layers", "0", "--ctx-size", "1024", "--threads", "2",
             "--threads-batch", "2", "--parallel", "1"],
            cwd=root, stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
            creationflags=flags,
        )
        try:
            deadline = time.monotonic() + 45
            while True:
                if process.poll() is not None:
                    raise RuntimeError(f"Local inference server exited ({process.returncode}). See {log.name}")
                try:
                    health = call_local(port, "health", timeout=1)
                    if health.get("status") == "ok":
                        break
                except (URLError, TimeoutError):
                    pass
                if time.monotonic() >= deadline:
                    raise TimeoutError("Local inference server did not become ready")
                time.sleep(.2)
            yield port
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def complete_route(port, prompt, options):
    grammar = "root ::= " + " | ".join(json.dumps(action) for action in options)
    response = call_local(port, "completion", {
        "prompt": prompt, "n_predict": 8, "seed": 13, "temperature": 0,
        "grammar": grammar, "stop": ["<|im_end|>"], "cache_prompt": True,
    })
    return response.get("content", "").strip()


def classify(port, subject, question, context):
    # For revenue questions, the model interprets the statement's source currency.
    # The requested answer unit is fixed and must not be confused with that currency.
    if subject == "S4":
        currency = context.get("currency")
        if currency not in CATEGORIES["currency"]:
            raise ValueError("Unknown statement currency")
        prompt = (
            "<|im_start|>system\nIdentify the source currency in the financial record. "
            "Repeat the three-letter code. Output PKR or USD.<|im_end|>\n"
            "<|im_start|>user\nReporting currency: USD<|im_end|>\n"
            "<|im_start|>assistant\nUSD<|im_end|>\n"
            "<|im_start|>user\nReporting currency: PKR<|im_end|>\n"
            "<|im_start|>assistant\nPKR<|im_end|>\n"
            f"<|im_start|>user\nReporting currency: {currency}<|im_end|>\n"
            "<|im_start|>assistant\n"
        )
        model_currency = complete_route(port, prompt, ("PKR", "USD"))
        return {"PKR": "pkr_revenue", "USD": "usd_revenue"}.get(model_currency, model_currency)

    instructions, examples, options = TOPICS[subject]
    system = "Choose the calculation requested by the question. Reply with only its name. " + instructions
    demonstration = "".join(
        f"<|im_start|>user\n{query} Record: {record}<|im_end|>\n<|im_start|>assistant\n{answer}<|im_end|>\n"
        for query, record, answer in examples
    )
    # Expose only the retrieved fields needed to ground the operation and its period.
    fields = {
        "S1": ("annual_rate_pct",),
        "S2": ("record_period", "years_to_maturity"),
        "S3": ("record_period", "close"),
        "S5": ("record_period",),
    }[subject]
    record = ", ".join(f"{field}={context[field]}" for field in fields if field in context)
    prompt = (f"<|im_start|>system\n{system}<|im_end|>\n" + demonstration +
              f"<|im_start|>user\n{question} Record: {record}<|im_end|>\n<|im_start|>assistant\n")
    return complete_route(port, prompt, options)


def calculate_route(operation, context, result):
    if operation == "zero":
        return round(context["principal_pkr"] / context["term_months"], 2)
    if operation in ("pkr_revenue", "usd_revenue"):
        factor = result.conversion_factor if operation == "usd_revenue" else 1.0
        return result.native_answer * factor
    return result.answer


def route_questions(root, questions, estimates, diagnostics, limit):
    # This is the sole dataset read by the retrieval and model layer.
    merged = pd.read_csv(root / "results" / "merged_data.csv", dtype={"entity_id": str, "period": str}, low_memory=False)
    index = estimates.set_index(["subject", "entity_id", "period"], verify_integrity=True)
    smoke_run = limit < len(questions)
    if smoke_run:
        # Round-robin by subject so a small smoke run exercises all five engines.
        eligible = questions.assign(_cycle=questions.groupby("subject").cumcount())
        questions = eligible.sort_values(["_cycle", "subject"]).head(limit)
    questions = questions.sort_values("subject", kind="stable")
    diagnostics = diagnostics.set_index("question_id")
    events = []
    attempted = set()
    try:
        with local_server(root) as port:
            for question in questions.itertuples(index=False):
                attempted.add(question.question_id)
                record = {"question_id": question.question_id, "subject": question.subject}
                try:
                    context = retrieve(merged, question)
                    expected = expected_operation(question.subject, context)
                    output = classify(port, question.subject, question.question, context)
                    record.update(expected=expected, model_output=output, record_period=context["record_period"])
                    if output != expected or SUBJECT_BY_CODE.get(output) != question.subject:
                        record["status"] = "invalid_route_fallback"
                    else:
                        result = index.loc[SUBJECT_BY_CODE[output], question.entity_id, question.period]
                        answer = calculate_route(output, context, result)
                        if not pd.notna(answer) or abs(answer - result.answer) > 1e-8:
                            raise ValueError("Route answer failed the numerical consistency check")
                        diagnostics.loc[question.question_id, ["answer", "method"]] = [answer, result.method]
                        record["status"] = "local_qwen"
                except (OSError, ValueError, TypeError, KeyError) as exc:
                    record.update(status="inference_fallback", error=str(exc))
                diagnostics.loc[question.question_id, "routing"] = record["status"]
                events.append(record)
    except (OSError, RuntimeError, ValueError) as exc:
        for question in questions.itertuples(index=False):
            if question.question_id not in attempted:
                diagnostics.loc[question.question_id, "routing"] = "model_unavailable_fallback"
                events.append({"question_id": question.question_id, "subject": question.subject,
                               "status": "model_unavailable_fallback", "error": str(exc)})

    run = pd.DataFrame(events)
    report_prefix = "rag_smoke" if smoke_run else "rag"
    run.to_csv(root / "reports" / f"{report_prefix}_routes.csv", index=False)
    counts = run.status.value_counts().to_dict()
    (root / "reports" / f"{report_prefix}_summary.json").write_text(json.dumps({
        "model": MODEL, "questions_routed": len(run), "status_counts": counts,
    }, indent=2) + "\n", encoding="utf-8")
    print(f"Local routing: {counts}", flush=True)
    return diagnostics.reset_index()

