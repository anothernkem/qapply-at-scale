"""
Observability dashboard for the QApply CV generation pipeline.
Reads real run traces from the same LangSmith project qapply-eval writes to
(see ../.env, LANGCHAIN_PROJECT) - no local trace duplication, no mock data.

Run with: streamlit run dashboard/app.py
"""

import itertools
import os
from datetime import datetime, timedelta, timezone

import pandas as pd
import plotly.express as px
import streamlit as st
from dotenv import load_dotenv
from langsmith import Client

load_dotenv()

st.set_page_config(page_title="QApply Pipeline Observability", layout="wide")

PROJECT_NAME = os.environ["LANGCHAIN_PROJECT"]

# A "pull N runs" number input doesn't scale: at 10k CVs/day, an arbitrary
# count either misses recent data or drags in far more than a browser tab
# should hold. Real ops tools scope by time window instead, so callers
# choose "how far back," not "how many rows" - the count then falls out of
# however much happened in that window, with a hard safety cap as a
# last-resort guard against an accidentally huge window at real volume.
TIME_RANGES: dict[str, float | None] = {
    "Last 1 hour": 1 / 24,
    "Last 24 hours": 1,
    "Last 7 days": 7,
    "Last 30 days": 30,
    "All time": None,
}
SAFETY_CAP_RAW = 3000
SAFETY_CAP_PIPELINE = 1000


@st.cache_data(ttl=60)
def load_runs(project_name: str, start_time: datetime | None, limit: int) -> pd.DataFrame:
    client = Client()
    # list_runs forwards `limit` straight into the API's per-page query, which
    # rejects anything over 100 - so paginate unbounded and slice client-side.
    runs = itertools.islice(
        client.list_runs(project_name=project_name, start_time=start_time), limit
    )
    rows = []
    for run in runs:
        latency_s = None
        if run.end_time and run.start_time:
            latency_s = (run.end_time - run.start_time).total_seconds()
        rows.append(
            {
                "run_id": str(run.id),
                "name": run.name,
                "run_type": run.run_type,
                "status": run.status,
                "is_error": bool(run.error),
                "error": run.error,
                "latency_s": latency_s,
                "start_time": run.start_time,
                # @traceable logs function args as run.inputs, so the
                # prompt_version passed to generate_cv() is already here -
                # no new instrumentation needed to segment by it.
                "prompt_version": (run.inputs or {}).get("prompt_version"),
                "inputs": run.inputs,
                "outputs": run.outputs,
            }
        )
    return pd.DataFrame(rows)


@st.cache_data(ttl=60)
def load_pipeline_runs(
    project_name: str, start_time: datetime | None, limit: int
) -> pd.DataFrame:
    # Each pipeline call fans out into ~15 sub-runs (LLM calls, parsers,
    # etc.), so pulling N raw runs via load_runs() only nets N/~15 actual
    # pipeline calls - too few to reliably reach older runs (e.g. v1, which
    # ran chronologically before v2). Filtering server-side on the top-level
    # run name means `limit` here directly controls pipeline-call count.
    client = Client()
    runs = itertools.islice(
        client.list_runs(
            project_name=project_name,
            filter='eq(name, "cv_generation_pipeline")',
            start_time=start_time,
        ),
        limit,
    )
    rows = []
    for run in runs:
        latency_s = None
        if run.end_time and run.start_time:
            latency_s = (run.end_time - run.start_time).total_seconds()
        inputs = run.inputs or {}
        outputs = run.outputs or {}
        rows.append(
            {
                "run_id": str(run.id),
                "status": run.status,
                "is_error": bool(run.error),
                "error": run.error,
                "latency_s": latency_s,
                "start_time": run.start_time,
                "prompt_version": inputs.get("prompt_version", "unknown") or "unknown",
                "job_title": inputs.get("job_title"),
                "company_name": inputs.get("company_name"),
                "stage1_output": outputs.get("stage1_output"),
                "stage2_output": outputs.get("stage2_output"),
                "stage2_error": outputs.get("stage2_error"),
            }
        )
    return pd.DataFrame(rows)


st.title("QApply Pipeline Observability")
st.caption(f"LangSmith project: `{PROJECT_NAME}`")

time_range_label = st.sidebar.selectbox(
    "Time range", list(TIME_RANGES.keys()), index=2  # default: Last 7 days
)
start_time = (
    datetime.now(timezone.utc) - timedelta(days=TIME_RANGES[time_range_label])
    if TIME_RANGES[time_range_label] is not None
    else None
)
latency_alert_threshold = st.sidebar.slider(
    "Latency alert threshold (s)", min_value=10, max_value=180, value=90
)

df = load_runs(PROJECT_NAME, start_time, SAFETY_CAP_RAW)
pipeline_runs = load_pipeline_runs(PROJECT_NAME, start_time, SAFETY_CAP_PIPELINE)

if df.empty:
    st.warning("No runs found in this time range.")
    st.stop()

if len(df) == SAFETY_CAP_RAW:
    st.sidebar.warning(
        f"Hit the {SAFETY_CAP_RAW}-run safety cap - narrow the time range to see everything."
    )
if len(pipeline_runs) == SAFETY_CAP_PIPELINE:
    st.sidebar.warning(
        f"Hit the {SAFETY_CAP_PIPELINE}-pipeline-run safety cap - narrow the time range."
    )

col1, col2, col3, col4 = st.columns(4)
col1.metric("Total runs pulled", len(df))
col2.metric("Pipeline runs", len(pipeline_runs))
error_rate = pipeline_runs["is_error"].mean() if len(pipeline_runs) else 0
col3.metric("Pipeline error rate", f"{error_rate:.1%}")
over_threshold = (pipeline_runs["latency_s"] > latency_alert_threshold).sum()
col4.metric(f"Runs over {latency_alert_threshold}s", int(over_threshold))

st.subheader("Failure-mode breakdown by pipeline stage")
by_stage = (
    df.groupby("name")
    .agg(runs=("name", "count"), errors=("is_error", "sum"))
    .assign(error_rate=lambda d: d["errors"] / d["runs"])
    .sort_values("runs", ascending=False)
)
st.dataframe(by_stage, use_container_width=True)

# Real-world debugging need, not just a demo number: the table above tells
# you *which stage* fails and how often, but engineers fixing a recurring
# failure mode need the actual error + the inputs that triggered it - e.g.
# the go_no_go.md hallucination false-positive investigation or the format-
# integrity bug both required reading a specific run's raw content, not just
# knowing "PydanticToolsParser errors 7.7% of the time."
st.caption("Errored runs at any stage (drill-down)")
errored = df[df["is_error"]].sort_values("start_time", ascending=False)
st.dataframe(
    errored[["start_time", "name", "latency_s", "error"]],
    use_container_width=True,
)

if not errored.empty:
    error_options = {
        f"{row.start_time} - {row.name} - {str(row.error)[:60]}": row.run_id
        for row in errored.itertuples()
    }
    error_choice = st.selectbox("Inspect an errored stage run", error_options.keys())
    selected_error_run = errored[
        errored["run_id"] == error_options[error_choice]
    ].iloc[0]
    full_error = str(selected_error_run["error"])
    # Pydantic/langchain errors bury the actual message under a full Python
    # traceback - split it out so the headline is scannable and the
    # traceback is opt-in, instead of one long red wall of text.
    message, _, traceback_text = full_error.partition("Traceback (most recent call last):")
    st.error(message.strip())
    if traceback_text:
        with st.expander("Full traceback"):
            st.code(traceback_text.strip(), language="text")
    with st.expander("Inputs to this run"):
        st.json(selected_error_run["inputs"] or {})
    with st.expander("Outputs from this run (if any before failing)"):
        st.json(selected_error_run["outputs"] or {})
else:
    st.info("No errored runs at any stage in this pull.")

st.subheader("Pipeline latency distribution")
latencies = pipeline_runs["latency_s"].dropna()
if not latencies.empty:
    # Segmented by prompt_version (color=) so the shape of each version's
    # distribution stays visible instead of blending into one bar per bin -
    # this is what lets you see e.g. a bimodal shape driven by two versions
    # rather than one noisy population.
    fig = px.histogram(
        pipeline_runs, x="latency_s", color="prompt_version", nbins=30, barmode="overlay"
    )
    fig.update_traces(marker_line_color="black", marker_line_width=1, opacity=0.75)

    p50, p95 = latencies.quantile(0.5), latencies.quantile(0.95)
    fig.add_vline(x=p50, line_dash="solid", line_color="green", annotation_text="p50")
    fig.add_vline(x=p95, line_dash="dot", line_color="orange", annotation_text="p95")
    fig.add_vline(
        x=latency_alert_threshold,
        line_dash="dash",
        line_color="red",
        annotation_text="alert threshold",
    )
    st.plotly_chart(fig, use_container_width=True)

    st.caption("p50 / p95 per prompt version")
    per_version = (
        pipeline_runs.dropna(subset=["latency_s"])
        .groupby("prompt_version")["latency_s"]
        .agg(runs="count", p50=lambda s: s.quantile(0.5), p95=lambda s: s.quantile(0.95))
    )
    st.dataframe(per_version, use_container_width=True)
else:
    st.info("No completed pipeline runs with latency data yet.")

st.subheader("Errored / alerting runs (decision-node drill-down)")
flagged = pipeline_runs[
    pipeline_runs["is_error"] | (pipeline_runs["latency_s"] > latency_alert_threshold)
].sort_values("start_time", ascending=False)
st.dataframe(
    flagged[["start_time", "status", "latency_s", "error"]],
    use_container_width=True,
)

if not flagged.empty:
    options = {
        f"{row.start_time} - {row.job_title or 'unknown role'} @ {row.company_name or 'unknown'} "
        f"({row.latency_s:.1f}s)": row.run_id
        for row in flagged.itertuples()
    }
    choice = st.selectbox("Inspect a flagged run", options.keys())
    selected = flagged[flagged["run_id"] == options[choice]].iloc[0]

    st.markdown(f"**Why flagged:** "
                f"{'errored — ' + str(selected['error']) if selected['is_error'] else ''}"
                f"{'latency ' + f'{selected.latency_s:.1f}s' + f' > {latency_alert_threshold}s threshold' if selected.latency_s > latency_alert_threshold else ''}")

    with st.expander("Stage 1 - free-text CV generation (what the agent wrote)"):
        st.text(selected["stage1_output"] or "No stage1 output recorded.")

    with st.expander("Stage 2 - structured CV (what the agent decided to keep/structure)"):
        if selected["stage2_error"]:
            st.error(f"Structuring failed: {selected['stage2_error']}")
        st.json(selected["stage2_output"] or {})
else:
    st.info("No runs currently flagged - nothing to drill into.")
