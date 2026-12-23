# Databricks notebook source
# MAGIC %md
# MAGIC # F16 smoke test: can this workspace call the pinned model?
# MAGIC
# MAGIC Run as a **serverless notebook** before any F16 step is used. It checks gates G1 to G3 of
# MAGIC `specs/017-ai-functions-crm-notes/gates.md` with two `ai_query` calls on scratch text (one classification, one summary
# MAGIC of three rows in one request) and prints `PASS` or `FAIL` per gate. It creates no table.
# MAGIC
# MAGIC **Never run so far.** Record the output, the calls made and any quota message in the gates file. A refused model or a
# MAGIC quota message is a result, not a bug.

# COMMAND ----------

MODEL = "system.ai.meta-llama-3-3-70b-instruct"
LABELS = ("positive", "neutral", "negative")

CLASSIFICATION = (
    "Classify the sentiment of the text that follows. Answer with exactly one word: positive, neutral or negative. "
    "Text: The customer is delighted with the trial delivery and wants to sign this month."
)
SUMMARY = (
    "Summarize these three customers in at most 40 words. Customers: "
    "Alpha: health points 0 of 4, open pipeline 0 USD | "
    "Beta: health points 1 of 4, open pipeline 500 USD | "
    "Gamma: health points 1 of 4, open pipeline 200 USD"
)


def ask(prompt):
    """One request with the model and parameters of the feature; returns the result struct."""
    statement = (
        f"SELECT ai_query('{MODEL}', :prompt, "
        "modelParameters => named_struct('temperature', CAST(0.0 AS DOUBLE), 'max_tokens', 300), "
        "failOnError => false) AS answer"
    )
    return spark.sql(statement, args={"prompt": prompt}).collect()[0]["answer"]


# COMMAND ----------

results, calls = {}, 0
for name, prompt in (("classification", CLASSIFICATION), ("summary", SUMMARY)):
    calls += 1
    try:
        answer = ask(prompt).asDict()
    except Exception as error:
        answer = {"query_error": str(error)}
    results[name] = answer
    print(name, "fields:", sorted(answer))
    for field, value in answer.items():
        print(f"  {field}: {value}")

# COMMAND ----------


def ok(answer):
    return "query_error" not in answer and answer.get("errorMessage") is None and bool(answer.get("response"))


label = str(results["classification"].get("response") or "").strip().strip("\"'.").lower()
gates = {
    "G1 the model answers a classification and a three-row summary":
        ok(results["classification"]) and ok(results["summary"]) and label in LABELS,
    "G2 modelParameters and failOnError accepted, fields response and errorMessage":
        all({"response", "errorMessage"} <= set(answer) for answer in results.values()),
    "G3 this identity may query the system.ai model service":
        all(ok(answer) for answer in results.values()),
}
for gate, passed in gates.items():
    print("PASS" if passed else "FAIL", gate)
print("calls made:", calls)
print("quota or error messages:",
      [a.get("errorMessage") or a.get("query_error") for a in results.values()
       if a.get("errorMessage") or a.get("query_error")] or "none")
