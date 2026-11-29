# AI Data Analyst Assistant

Chat with your data in plain English. Upload a CSV/Excel file, ask a question, and the app
generates pandas code, runs it, shows the result, an auto chart (Plotly) and business insights.

## Features
- CSV / Excel upload with data preview and summary stats
- Natural-language questions -> LLM-generated pandas code -> executed result
- Auto charts with Plotly
- AI-written insights for every answer
- Auto-retry when generated code fails
- Chat history, "show generated code" for transparency
- Works with Gemini (free tier) or Claude

## Tech stack
Python, Streamlit, pandas, Plotly, Gemini / Claude API

## Run locally
```bash
pip install -r requirements.txt
streamlit run app.py
```
Then enter your API key in the sidebar and upload a dataset.

## Example questions
- Which category has the highest total sales?
- Show monthly revenue trend as a line chart
- Are there any outliers in the price column?

## Note
Generated code runs locally with basic safety checks (blocked imports / file access).
Use it on your own machine with non-sensitive data.
