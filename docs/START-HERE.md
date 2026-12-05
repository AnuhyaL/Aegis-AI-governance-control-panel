# Start here — in simple words

This file explains the project plainly. The main `README.md` is written for recruiters and interviewers; this one is for you.

---

## What you have

A complete, working project. It runs right now, without any API key. Nothing is a placeholder — the backend works, the dashboard works, the tests pass, and there is realistic demo data already prepared.

---

## What the project actually does

Imagine a company using AI in four different places. Nobody knows how many AI tools exist, nobody checks if they are safe, and nobody keeps records.

Aegis sits in the middle. Every AI request goes through it first. It:

1. Checks who is asking and how risky that AI tool is
2. Hides personal information (names, emails, card numbers) before the text leaves the company
3. Catches people trying to trick the AI
4. Decides: allow it, clean it up, or block it
5. Writes a permanent record of what happened
6. Shows everything on a dashboard

Think of it as **airport security for AI requests**.

---

## Run it in three steps

**Step 1 — start the backend**

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m app.seed
uvicorn app.main:app --reload
```

**Step 2 — start the dashboard** (new terminal window)

```bash
cd frontend
npm install
npm run dev
```

**Step 3 — open it**

Go to **http://localhost:5173**

That is it. You will see the dashboard with four AI systems and two weeks of data already in it.

---

## Adding your Claude key later

When you have your key:

1. Open the file `backend/.env`
2. Find the line `ANTHROPIC_API_KEY=` and paste your key after the `=`
3. Find the line `MOCK_LLM=true` and change it to `MOCK_LLM=false`
4. Stop the backend (Ctrl+C) and start it again

That is the only change. Everything else already works.

If the key is wrong or missing, the project does not crash — it quietly goes back to mock mode.

---

## The first thing to show someone

Open the **Gateway test** page in the dashboard. Paste this text:

```
Summarise this complaint from John Smith, john.smith@example.com, about order 4471.
```

Send it as the **Customer Support Chatbot** → it gets **redacted**. The email is replaced before it goes to the model.

Now send the exact same text as the **Resume Screening Assistant** → it gets **blocked**.

Same words, different outcome, because a resume screener is high-risk under the EU AI Act and a chatbot is not. That one demo explains the whole project in thirty seconds.

---

## What to do next

**Before you put it on your resume:**

1. Run it yourself and click through every page
2. Read `backend/app/governance/policy.py` — about 150 lines, and it is the heart of the project
3. Run the tests (`python -m pytest tests -q`) and read two or three of them
4. Be able to explain the five parts without looking

**To make it yours:**

1. Push it to GitHub as `aegis-ai-governance`
2. Deploy the backend to Render (free tier) and the dashboard to Vercel
3. Record a two-minute screen recording of the Gateway test demo
4. Add the live link and the repo to your resume and LinkedIn

**If you have extra time**, pick one item from the Known limitations list in the README and fix it. Being able to say "I knew the injection detector was rule-based, so I trained a classifier and compared them" is worth more than any extra feature.

---

## Honest advice about the interview

Do not claim this is production-grade. It is not — there is no authentication, and the README says so. What it *is*: evidence that you can design a system around a real regulatory problem, make deliberate trade-offs, measure your own work, and describe its weaknesses accurately.

That combination is rare in a new-grad portfolio, and it is much stronger than claiming the project is finished.

The three questions you are most likely to get:

1. **"Why did you build this?"** — Companies are deploying AI faster than they can govern it, and the EU AI Act's high-risk deadline is December 2027. The gap between having a policy and enforcing it is a real engineering problem.

2. **"What was the hardest part?"** — Deciding what *not* to store. The audit log has to prove what happened without becoming a second copy of the sensitive data it protects, so it records lengths, findings and reasons, never the text.

3. **"What would you do differently?"** — Pick something true from the Known limitations list. The rule-based injection detector is the honest answer: it is explainable, which is why it is there, but it will miss phrasings no rule anticipates.

---

## File guide

| Where | What is in it |
|---|---|
| `README.md` | The main document. Written for recruiters. |
| `backend/app/governance/policy.py` | The decision engine. Read this first. |
| `backend/app/governance/pii.py` | Finds personal data. |
| `backend/app/governance/injection.py` | Catches prompt-injection attempts. |
| `backend/app/compliance/controls.py` | The 21 compliance checks. |
| `backend/app/seed.py` | Creates the demo data. |
| `backend/tests/` | 63 tests. |
| `frontend/src/pages/` | The six dashboard screens. |
| `.env.example` | Settings template. Copy it to `.env`. |
