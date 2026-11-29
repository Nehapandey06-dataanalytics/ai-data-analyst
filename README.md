# 📊 AI Data Analyst Assistant

An AI-powered data analysis app. Upload a CSV/Excel file and the app **automatically builds a dashboard**
(KPIs, charts and written insights). You can then **type plain-English instructions to change the dashboard**
or ask questions about your data in a chat.

**🔗 Live demo:** https://ai-data-analyst-ff3o3g5hbqdporhilwr6bn.streamlit.app/

> Use your own free Gemini API key (https://aistudio.google.com/api-keys) in the sidebar. A sample dataset
> (`sales_data.csv`) is included in this repo.

## Features
- **Auto dashboard**: the LLM studies the dataset and generates KPI cards and charts (Plotly) in one click
- **Chat-to-edit**: "add a pie chart of sales by segment", "remove chart 3", "make chart 2 a bar chart"
- **Undo** for dashboard changes
- **Key insights**: AI-written findings and recommendations based on the actual numbers
- **Chat with your data**: ask questions, the AI writes pandas code, runs it and shows result + chart + insight
- **Sidebar filters** that apply to the whole dashboard
- **Self-repair**: if generated code fails, the app sends the error back to the LLM to fix it
- **Export** the dashboard as a standalone HTML file
- Transparency: every chart has a "code" section showing the generated pandas/Plotly code
- Works with Gemini (free tier) or Claude

## How it works
1. The app reads the dataset schema, column types, sample rows and categorical values.
2. The LLM returns a JSON list of dashboard widgets (title, type, pandas/Plotly code).
3. The app runs each widget's code on the data (with basic safety checks) and renders the result.
4. For edits, the current widget list + your instruction goes back to the LLM, which returns the updated list.

## Tech stack
Python · Streamlit · pandas · Plotly · Gemini / Claude API · Prompt engineering

## Run locally
```bash
pip install -r requirements.txt
streamlit run app_v2.py
```
Then enter your API key in the sidebar and upload a dataset (try `sales_data.csv`).

## Example prompts
**Chat tab**
- Which category has the highest total sales?
- Which region had the biggest sales drop in Q3 2025 compared to Q2 2025?
- Which products are giving negative profit?

**Dashboard edit box**
- add a line chart of monthly profit
- remove chart 3
- change chart 2 to a horizontal bar chart

## Screenshots
<img width="1251" height="836" alt="image" src="https://github.com/user-attachments/assets/b37a138d-e1e3-479d-9e82-a483fc44bae3" />
<img width="1202" height="818" alt="image" src="https://github.com/user-attachments/assets/f2f0188c-caea-4c83-8e8b-8844fc29ed79" />
<img width="1225" height="848" alt="image" src="https://github.com/user-attachments/assets/b9ae80c8-0fe1-482c-803a-885ed648601f" />
<img width="1225" height="810" alt="image" src="https://github.com/user-attachments/assets/829b50a2-2e31-4747-acf1-3eb427e84320" />
<img width="1228" height="509" alt="image" src="https://github.com/user-attachments/assets/731ed925-dfe8-4008-87c4-14740b97f266" />



## Limitations
- Generated code is executed with basic blocked-pattern checks, not a full sandbox. Use non-sensitive data.
- Output quality depends on the LLM; complex requests may need a rephrase.
- Free API tiers have rate limits.

## Author
Neha Kumari Pandey
