import html
import io
import json
import re

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="AI Data Analyst", page_icon="📊", layout="wide")

BLOCKED = ["import ", "__import__", "open(", "os.", "sys.", "subprocess", "eval(", "exec(", "input("]

CHAT_PROMPT = """You are a senior data analyst. A pandas DataFrame named `df` is already loaded.
Write Python code that answers the user's question.

Rules:
- Use only `df`, `pd` (pandas), `px` (plotly.express) and `go` (plotly.graph_objects). Do NOT import anything.
- No file, network or system access.
- Store the final answer in a variable named `result` (DataFrame, Series, number or string).
- If a chart helps, store a plotly figure in a variable named `fig`.
- Return ONLY one ```python code block, no explanation.
"""

DASH_PROMPT = """You are a senior data analyst building a dashboard for a business user.
A pandas DataFrame named `df` is already loaded.

Return ONLY valid JSON, no markdown, in exactly this format:
{"widgets": [
 {"title": "Total Sales", "kind": "kpi", "code": "result = df['Sales'].sum()"},
 {"title": "Sales by Category", "kind": "chart", "code": "result = df.groupby('Category', as_index=False)['Sales'].sum()\\nfig = px.bar(result, x='Category', y='Sales')"}
]}

Rules for `code` (a Python snippet stored as a JSON string, new lines written as \\n):
- Use only `df`, `pd`, `px` (plotly.express) and `go` (plotly.graph_objects). Do NOT import anything.
- No file, network or system access.
- kind "kpi": set `result` to ONE number or short string.
- kind "chart": set `fig` (a plotly figure) AND `result` (the small aggregated DataFrame used by the chart).
- Use only column names that exist in the dataset. Convert dates with pd.to_datetime if needed.
- Keep each snippet short and give every chart a clear title.
"""


# ---------- core logic (no UI) ----------
def call_llm(provider, api_key, model, system, user, json_mode=False):
    if provider == "Gemini (free tier)":
        import google.generativeai as genai

        genai.configure(api_key=api_key)
        cfg = {"response_mime_type": "application/json"} if json_mode else None
        m = genai.GenerativeModel(model, system_instruction=system, generation_config=cfg)
        return m.generate_content(user).text
    import anthropic

    client = anthropic.Anthropic(api_key=api_key)
    msg = client.messages.create(
        model=model,
        max_tokens=4000,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    return msg.content[0].text


def extract_code(text):
    m = re.search(r"```(?:python)?\n(.*?)```", text, re.S)
    return m.group(1).strip() if m else text.strip()


def run_code(code, df):
    for bad in BLOCKED:
        if bad in code:
            raise ValueError(f"Blocked unsafe code pattern: {bad!r}")
    ns = {"df": df.copy(), "pd": pd, "px": px, "go": go, "result": None, "fig": None}
    exec(code, ns)
    return ns.get("result"), ns.get("fig")


def schema_text(df):
    lines = [
        f"Shape: {df.shape}",
        f"Columns and dtypes:\n{df.dtypes.to_string()}",
        f"First 5 rows:\n{df.head(5).to_string()}",
    ]
    cats = []
    for col in df.columns:
        if pd.api.types.is_string_dtype(df[col]) and 1 < df[col].nunique() <= 12:
            cats.append(f"- {col}: {sorted(df[col].dropna().unique().tolist())}")
    if cats:
        lines.append("Categorical columns and their values:\n" + "\n".join(cats))
    return "\n\n".join(lines)


def fmt(v):
    try:
        if isinstance(v, (int, float)) or hasattr(v, "item"):
            f = float(v)
            return f"{f:,.0f}" if abs(f) >= 1000 else f"{f:,.2f}"
    except Exception:
        pass
    return str(v)


def parse_widgets(text):
    text = text.strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("no JSON found")
    data = json.loads(text[start : end + 1])
    items = data["widgets"] if isinstance(data, dict) else data
    out = []
    for w in items:
        kind = "kpi" if str(w.get("kind", "chart")).lower() == "kpi" else "chart"
        out.append({"title": str(w["title"]), "kind": kind, "code": str(w["code"])})
    if not out:
        raise ValueError("empty widget list")
    return out


def ask_widgets(prompt, cfg):
    provider, api_key, model = cfg
    err = None
    for _ in range(2):
        p = prompt if err is None else prompt + f"\n\nYour previous reply was invalid ({err}). Return ONLY valid JSON."
        reply = call_llm(provider, api_key, model, DASH_PROMPT, p, json_mode=True)
        try:
            return parse_widgets(reply)
        except Exception as e:
            err = str(e)
    raise ValueError(f"Model did not return a valid dashboard: {err}")


def execute_widgets(widgets, df):
    outs = []
    for w in widgets:
        try:
            res, fig = run_code(w["code"], df)
            err = None
        except Exception as e:
            res, fig, err = None, None, str(e)
        outs.append({"w": w, "result": res, "fig": fig, "error": err})
    return outs


def generate_with_repair(prompt, df, cfg):
    """Ask the LLM for widgets, test-run them, and let it fix the ones that fail (one repair pass)."""
    widgets = ask_widgets(prompt, cfg)
    outs = execute_widgets(widgets, df)
    failed = [f"- {o['w']['title']}: {o['error']}" for o in outs if o["error"]]
    if failed:
        fix = (
            prompt
            + "\n\nYour previous widgets:\n"
            + json.dumps(widgets, indent=1)
            + "\n\nThese widgets failed when run on the data:\n"
            + "\n".join(failed)
            + "\nReturn the COMPLETE corrected widget list."
        )
        widgets = ask_widgets(fix, cfg)
    return widgets


def make_summary(outs, cfg):
    provider, api_key, model = cfg
    blocks = []
    for o in outs:
        if o["error"] or o["result"] is None:
            continue
        r = o["result"]
        txt = r.head(12).to_string() if hasattr(r, "head") else str(r)
        blocks.append(f"[{o['w']['title']}]\n{txt[:800]}")
    prompt = (
        "Dashboard data:\n\n" + "\n\n".join(blocks) +
        "\n\nWrite 5 concise key findings for a business audience (use the actual numbers), "
        "then 2 recommendations. Use bullet points."
    )
    return call_llm(provider, api_key, model, "You are a helpful senior data analyst.", prompt)


def build_html(outs, summary):
    esc = html.escape
    kpis = [o for o in outs if o["w"]["kind"] == "kpi" and not o["error"]]
    charts = [o for o in outs if o["w"]["kind"] != "kpi" and not o["error"] and o["fig"] is not None]
    parts = [
        "<!doctype html><html><head><meta charset='utf-8'><title>AI Data Analyst Dashboard</title><style>"
        "body{font-family:Segoe UI,Arial,sans-serif;background:#0d0d0f;color:#f2f2f2;margin:0;padding:24px}"
        "h1{color:#ff4d4d}.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:14px;margin:18px 0}"
        ".kpi{background:#18181b;border-left:4px solid #e63946;border-radius:8px;padding:14px}"
        ".kpi small{color:#aaa}.kpi b{display:block;font-size:26px;margin-top:6px}"
        ".grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(480px,1fr));gap:16px}"
        ".card{background:#18181b;border-radius:8px;padding:10px}"
        "pre{white-space:pre-wrap;background:#18181b;padding:14px;border-radius:8px}"
        "</style></head><body><h1>📊 AI Data Analyst Dashboard</h1>"
    ]
    parts.append("<div class='kpis'>")
    for o in kpis:
        parts.append(f"<div class='kpi'><small>{esc(o['w']['title'])}</small><b>{esc(fmt(o['result']))}</b></div>")
    parts.append("</div><div class='grid'>")
    for i, o in enumerate(charts):
        fig = go.Figure(o["fig"]).update_layout(template="plotly_dark")
        parts.append("<div class='card'>" + fig.to_html(full_html=False, include_plotlyjs="cdn" if i == 0 else False) + "</div>")
    parts.append("</div>")
    if summary:
        parts.append(f"<h2>💡 Key insights</h2><pre>{esc(summary)}</pre>")
    parts.append("</body></html>")
    return "".join(parts)


def analyse(question, df, cfg):
    provider, api_key, model = cfg
    prompt = f"Dataset info:\n{schema_text(df)}\n\nQuestion: {question}"
    code, error = "", None
    for _ in range(2):
        reply = call_llm(provider, api_key, model, CHAT_PROMPT, prompt)
        code = extract_code(reply)
        try:
            result, fig = run_code(code, df)
            break
        except Exception as e:
            error = str(e)
            prompt += f"\n\nYour previous code failed with: {error}\nFix it. Previous code:\n{code}"
    else:
        return {"question": question, "code": code, "error": error}
    summary = (
        f"Question: {question}\nResult:\n{str(result)[:2000]}\n\n"
        "Give 2-3 short business insights in simple English (bullet points)."
    )
    insight = call_llm(provider, api_key, model, "You are a helpful data analyst.", summary)
    return {"question": question, "code": code, "result": result, "fig": fig, "insight": insight}


# ---------- UI ----------
@st.cache_data(show_spinner=False)
def load_data(data, name):
    bio = io.BytesIO(data)
    df = pd.read_csv(bio) if name.endswith(".csv") else pd.read_excel(bio)
    for col in df.columns:
        if "date" in col.lower() and not pd.api.types.is_datetime64_any_dtype(df[col]):
            df[col] = pd.to_datetime(df[col], errors="coerce")
    return df


def apply_filters(df):
    out = df
    with st.sidebar:
        st.subheader("🎛️ Filters")
        for col in df.columns:
            if pd.api.types.is_string_dtype(df[col]) and 1 < df[col].nunique() <= 15:
                sel = st.multiselect(col, sorted(df[col].dropna().unique().tolist()))
                if sel:
                    out = out[out[col].isin(sel)]
    return out


def show_chat_result(item):
    if item.get("error"):
        st.error(f"Could not answer: {item['error']}")
    else:
        res = item["result"]
        if isinstance(res, pd.Series):
            res = res.to_frame()
        if isinstance(res, pd.DataFrame):
            st.dataframe(res, use_container_width=True)
        else:
            st.write(res)
        if item.get("fig") is not None:
            st.plotly_chart(item["fig"], use_container_width=True)
        st.markdown("**💡 Insights**")
        st.markdown(item["insight"])
    with st.expander("Show generated code"):
        st.code(item["code"], language="python")


def dashboard_view(df_full, df, cfg):
    ss = st.session_state
    st.subheader("📊 Auto Dashboard")
    c1, c2, c3 = st.columns([2, 1, 1])
    gen = c1.button("✨ Generate dashboard automatically", type="primary")
    undo = c2.button("↩️ Undo last change", disabled=not ss.history)
    clear = c3.button("🗑️ Clear dashboard", disabled=not ss.widgets)

    if undo and ss.history:
        ss.widgets = ss.history.pop()
        ss.summary = ""
    if clear:
        ss.history.append(ss.widgets)
        ss.widgets, ss.summary = [], ""

    if gen:
        if not cfg[1]:
            st.warning("Pehle sidebar mein API key daalo.")
        else:
            with st.spinner("Data analyse ho raha hai aur dashboard ban raha hai..."):
                try:
                    prompt = (
                        f"Dataset info:\n{schema_text(df_full)}\n\n"
                        "Create 4 KPI widgets first, then 6 charts that best summarise this dataset "
                        "(trend over time if there is a date column, top categories, comparisons, distributions)."
                    )
                    new = generate_with_repair(prompt, df_full, cfg)
                    ss.history.append(ss.widgets)
                    ss.widgets = new
                    ss.summary = make_summary(execute_widgets(new, df_full), cfg)
                except Exception as e:
                    st.error(f"Dashboard nahi ban paya: {e}")

    if not ss.widgets:
        st.info("Upar button dabao, AI khud data dekh ke dashboard bana dega. Phir yahin type karke change kar sakte ho.")
        return

    with st.form("edit_form", clear_on_submit=True):
        instr = st.text_input(
            "✏️ Dashboard mein change likho",
            placeholder="e.g. add a pie chart of sales by segment / remove chart 3 / make chart 2 a bar chart",
        )
        submitted = st.form_submit_button("Apply change")
    if submitted and instr.strip():
        if not cfg[1]:
            st.warning("Pehle sidebar mein API key daalo.")
        else:
            with st.spinner("Dashboard update ho raha hai..."):
                try:
                    numbered = [{"no": i + 1, **w} for i, w in enumerate(ss.widgets)]
                    prompt = (
                        f"Dataset info:\n{schema_text(df_full)}\n\n"
                        f"Current dashboard widgets (numbered, as shown to the user):\n{json.dumps(numbered, indent=1)}\n\n"
                        f"User request: {instr}\n\n"
                        "Return the COMPLETE updated widget list. Keep unchanged widgets exactly as they are; "
                        "put KPIs first."
                    )
                    new = generate_with_repair(prompt, df_full, cfg)
                    ss.history.append(ss.widgets)
                    ss.widgets = new
                    ss.summary = ""
                except Exception as e:
                    st.error(f"Change apply nahi ho paya: {e}")

    outs = execute_widgets(ss.widgets, df)
    kpis = [(i + 1, o) for i, o in enumerate(outs) if o["w"]["kind"] == "kpi"]
    charts = [(i + 1, o) for i, o in enumerate(outs) if o["w"]["kind"] != "kpi"]

    for r in range(0, len(kpis), 4):
        cols = st.columns(4)
        for col, (n, o) in zip(cols, kpis[r : r + 4]):
            if o["error"]:
                col.warning(f"#{n} {o['w']['title']} failed")
            else:
                col.metric(f"#{n} {o['w']['title']}", fmt(o["result"]))

    for r in range(0, len(charts), 2):
        cols = st.columns(2)
        for col, (n, o) in zip(cols, charts[r : r + 2]):
            with col:
                st.markdown(f"**#{n} {o['w']['title']}**")
                if o["error"]:
                    st.warning(f"Chart failed: {o['error']}. Type 'fix chart {n}' to repair it.")
                elif o["fig"] is not None:
                    st.plotly_chart(o["fig"], use_container_width=True, key=f"chart_{n}")
                elif isinstance(o["result"], (pd.DataFrame, pd.Series)):
                    st.dataframe(o["result"], use_container_width=True)
                with st.expander("code"):
                    st.code(o["w"]["code"], language="python")

    st.markdown("### 💡 Key insights")
    if st.button("🔄 Refresh insights") and cfg[1]:
        with st.spinner("Insights ban rahe hain..."):
            try:
                ss.summary = make_summary(outs, cfg)
            except Exception as e:
                st.error(f"Insights nahi ban paye: {e}")
    st.markdown(ss.summary or "_Insights ke liye 'Refresh insights' dabao._")

    st.download_button(
        "⬇️ Download dashboard (HTML)",
        data=build_html(outs, ss.summary),
        file_name="dashboard.html",
        mime="text/html",
    )


def chat_view(df, cfg):
    ss = st.session_state
    for item in ss.messages:
        with st.chat_message("user"):
            st.write(item["question"])
        with st.chat_message("assistant"):
            show_chat_result(item)
    question = st.chat_input("e.g. Which region had the highest sales?")
    if question:
        if not cfg[1]:
            st.warning("Pehle sidebar mein API key daalo.")
            return
        with st.chat_message("user"):
            st.write(question)
        with st.chat_message("assistant"):
            with st.spinner("Analysing..."):
                item = analyse(question, df, cfg)
            show_chat_result(item)
        ss.messages.append(item)


def data_view(df):
    c1, c2, c3 = st.columns(3)
    c1.metric("Rows", df.shape[0])
    c2.metric("Columns", df.shape[1])
    c3.metric("Missing values", int(df.isna().sum().sum()))
    st.dataframe(df.head(50), use_container_width=True)
    st.write("**Summary statistics**")
    st.dataframe(df.describe(include="all").T, use_container_width=True)


def main():
    ss = st.session_state
    for key, default in [("widgets", []), ("history", []), ("summary", ""), ("messages", []), ("file", None)]:
        if key not in ss:
            ss[key] = default

    st.title("📊 AI Data Analyst Assistant")
    with st.sidebar:
        st.header("⚙️ Settings")
        provider = st.selectbox("LLM provider", ["Gemini (free tier)", "Claude"])
        default_model = "gemini-2.0-flash" if provider.startswith("Gemini") else "claude-sonnet-5-5"
        model = st.text_input("Model name", value=default_model)
        api_key = st.text_input("API key", type="password")
        uploaded = st.file_uploader("Upload data", type=["csv", "xlsx"])
    cfg = (provider, api_key, model)

    if uploaded is None:
        st.info("👈 Sidebar se API key daalo aur CSV/Excel file upload karo.")
        st.stop()

    if ss.file != uploaded.name:  # new file -> reset everything
        ss.file = uploaded.name
        ss.widgets, ss.history, ss.summary, ss.messages = [], [], "", []

    df_full = load_data(uploaded.getvalue(), uploaded.name)
    df = apply_filters(df_full)
    if df.empty:
        st.warning("Filters ke baad koi data nahi bacha. Filters hata do.")
        st.stop()

    mode = st.radio("View", ["📊 Dashboard", "💬 Chat", "🔍 Data"], horizontal=True, label_visibility="collapsed")
    if mode.startswith("📊"):
        dashboard_view(df_full, df, cfg)
    elif mode.startswith("💬"):
        chat_view(df, cfg)
    else:
        data_view(df)


main()
