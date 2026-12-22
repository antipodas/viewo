# The demo for beginners: Viewo Telecom's customer care on Databricks

This page is for someone who has never used Databricks. It explains what the demo shows, why it matters for a business, the few
Databricks words it uses, what you will see after it is deployed, how to run it and how to switch it off.

For the technical and review version, read [WALKTHROUGH.md](WALKTHROUGH.md). For the deployment steps, read the
[README](../README.md).

> Viewo Telecom is made up, and every customer, bill and router in the demo is synthetic data.

---

## 1. What the demo shows

Viewo Telecom is a fictional phone, internet and TV company in Ireland with about 1.4 million customers. Two reasons for calling
the contact centre make up most of its cost: "why is my bill higher?" and "my WiFi does not work". Each one takes a person 11 to 12
minutes, across several systems, and many WiFi calls end with an engineer visiting the house.

The demo follows one caller through one phone call:

1. The caller says two things at once: the bill is higher, and the WiFi has stopped working.
2. The assistant asks who they are, and checks a security PIN before it shows any account details.
3. Two AI helpers work at the same time. One compares the bill with the call records and explains the difference. The other reads
   the router's status and searches the support manual.
4. The billing helper refunds an overcharge, but only when a call record proves it, and only up to EUR 50 without a person approving.
5. The support helper finds a known fault in a router update, and asks the customer before it restarts the router.
6. Everything is recorded: the conversation, every AI step, what it cost, and the refund. The next morning, the answers are checked
   automatically.

**Why it matters for a business.** Each call that the AI finishes without a person is a call that does not cost a person's time.
The demo also shows the controls a business needs before it trusts AI with customers: who can see personal data, which actions need
a human, a complete record of each step, and a daily check of answer quality. Every number on the dashboard can be traced back to the
data and the AI step that produced it.

---

## 2. The Databricks words the demo uses

Each word is explained in plain language, only for the things this demo uses.

- **Workspace**: your Databricks environment in the browser. Everything in the demo lives in one workspace.
- **Catalog (Unity Catalog)**: the filing system for data and AI assets, with the access rules. The demo's catalog is `viewo_care`.
- **Schema**: a folder inside a catalog. The demo has schemas called `raw`, `bronze`, `silver`, `gold`, `ai`, `ops`, `observability`
  and `governance`.
- **Table**: data in rows and columns, such as a list of customers or a list of bills.
- **Volume**: a folder inside a catalog for files, such as the PDF bills and the CSV extracts.
- **Medallion layers (bronze, silver, gold)**: the raw data, then the cleaned data, then the tables that the business reads.
- **Lakeflow pipeline**: a set of steps that turns the raw files into the bronze, silver and gold tables. It is called
  `viewo-care-lakehouse`.
- **Job**: a saved set of steps that Databricks runs on demand or on a schedule. The demo has three.
- **Serverless**: Databricks runs the computer for you, and you pay for the work it does.
- **SQL warehouse**: the computer that answers SQL questions for dashboards, alerts and Genie.
- **Lakebase**: a managed Postgres database. The apps use it for lookups that must be fast, in milliseconds.
- **Synced table**: a copy of a gold table that Databricks keeps up to date inside Lakebase.
- **Lakehouse Sync**: sends the changes the apps make in Lakebase back to a table in the catalog, so the dashboard can show them.
- **Model service (Unity AI Gateway)**: a named entry point to an AI model. It decides which model answers, what to do when it fails,
  how many requests are allowed, and it logs every call.
- **Foundation model**: an AI model that Databricks offers, such as the Claude or GPT-style models the demo routes to.
- **Trace**: the step-by-step record of one AI call: what was asked, which model answered, which tools ran, how long it took and what
  it cost.
- **MLflow experiment**: the place where the traces and the model tests are stored.
- **Evaluation**: a daily score of the answers, from rules (for example "a refund must cite a call record") and from AI judges.
- **Registered model and alias**: a versioned AI model stored in the catalog. The alias `champion` marks the version in use.
- **Churn model**: a model that estimates which customers are likely to leave.
- **AI Search**: finds the most relevant paragraphs of the router manual for a question.
- **Genie**: lets you ask questions in plain English. It writes the SQL, runs it, and shows you the rows it used.
- **Dashboard (AI/BI dashboard)**: a page of charts that reads the tables.
- **SQL alert**: a check that runs on a schedule and notifies people when a number crosses a limit. The demo's alerts are paused.
- **Databricks Apps**: web applications that run inside the workspace. The demo has two: the care app you talk to, and a server that
  gives the care app access to the customer data.
- **Asset Bundle**: the project file (`databricks.yml` and `resources/`) that describes everything in the demo and creates it in one go.
- **Service principal**: an identity for an app, not a person. Each app has its own, so each app gets only the access it needs.
- **Secret scope**: a locked place for keys and passwords. The demo keeps the optional voice key there.
- **Row-level security**: a database rule that lets a query see only the rows its caller is allowed to see.
- **Data quality expectations**: rules in the pipeline that drop or flag bad rows, and count them.

---

## 3. After you deploy: what to click, and what you will see

The demo runs in the workspace. It has a web app for the conversation and the governance views, and the normal Databricks screens
for the data, the dashboard, Genie and the jobs. Your deployment engineer can give you the link to the care app. The app is called
`viewo-care-agent`. In the workspace you can also find it under Apps.

### 3.1 The care app: five tabs

**AI Runtime · Live call.** This is the phone. Press **Call** and speak, or type (voice needs the Azure key; typing always works).
Try the golden call, the same four messages the repository's test script sends:

1. "My last bill is higher than the previous ones, and my WiFi has not been working since yesterday evening."
2. "My DNI is 7 1 2 3 4 2 1 7 C." (the national ID number of the test customer)
3. "My PIN is 4 8 1 7."
4. "Yes please, go ahead and reboot it."

While it runs, watch two panels:

- **Agentic brain · live execution** shows which agents are working. The line under it gives the time the answer took, the time to
  the first word, the number of steps and the cost of the turn, in euros.
- **Execution trace · steps, served models, latency and cost** lists every step: the model used, how long it took and what it cost.

The same view also has insight cards that explain the rest. **Intent & sentiment** shows what the customer wants and how they feel.
**Customer 360** shows the customer's profile without raw personal data. **Cost & performance (live)** and **Operational serving ·
Lakebase** show what the call cost and how fast the data came back. **Guardrails & policies** shows what the controls stopped.

**AI Factory.** This is the catalogue of the AI parts. **AI Model Registry · model services in Unity AI Gateway** lists the model
entry points and their fallbacks. **Model selection policy by use case** says which model is used for which job, and why.
**AI Agent Registry** lists the agents and what they may do. **Tool Registry** lists the tools they call. **Model benchmark** compares
the candidate models on the same test cases.

**Governance & Observability.** This is the view for the business and for the people who control the AI. It shows the cost of each
agent over 30 days, the live conversations, the refund claims and the technical tickets the agents opened. The card **Ask Genie ·
Care & Revenue Assurance agent** lets you ask a question in plain English. Try: "How much have customers been over-billed, by
region?" The answer comes with the SQL Genie wrote and the rows it read, so you can check it.

**Architecture.** A picture of the whole system. **Follow one call** walks through the golden call across the components, and
**Deployed right now · live inventory** lists what is running.

**Demo control.** Only for the presenters listed in the demo's configuration. It resets the demo to zero and loads the data for a
day. You do not need it to look around.

### 3.2 The workspace screens behind the app

- **Catalog**: open the catalog `viewo_care`. Each schema is a folder, and each table has its columns, a sample of rows and a
  lineage view (where the data came from and where it goes).
- **Jobs and pipelines**: `viewo-care-daily` is the daily run from raw files to evaluation. `viewo-care-benchmark` compares the AI
  models. `viewo-care-lakehouse` is the pipeline behind the tables. In the demo they run only when someone starts them, because the
  daily schedule is paused.
- **Dashboard**: "Viewo · Agentic Care Outcomes". Three pages: **Business outcomes**, **AI operations** and **AI cost**.
- **Genie**: "Viewo · Care & Revenue Assurance Genie". The space behind the app's Ask Genie card, where you can ask your own questions.

### 3.3 What the numbers mean

- **Containment**: the share of calls that the AI finished without a person. Higher is better, but only if the answers are right.
- **Cost per contact**: the euros of model calls for one call. The demo's golden call cost between one and seven cents across the
  recorded runs.
- **Human cost avoided**: what a person would have cost for the calls the AI finished.
- **Evaluation pass rate**: the share of checked answers that passed. A business rule at 1.00 means every checked answer followed the
  rule.
- **Churn score**: a risk from 0 to 1 that a customer will leave. The model's quality is measured as AUC: 0.5 means guessing and 1.0 means
  perfect ranking. The demo's model scores about 0.77 on held-out data.
- **Drift alert**: a warning that an answer quality measure has dropped below its limit compared with the days before.

---

## 4. How to run it

The deployment is a developer task. It uses the command line and the Databricks CLI, and the README has the exact order of the steps,
the expected errors and their fixes. Read [Before you deploy](../README.md#before-you-deploy-permissions-and-cost) first: it lists the
permissions and what keeps billing when nobody uses the demo.

---

## 5. How to switch it off

When the demo is over, choose one of these from the repository's root:

- **Check** what is still deployed, read-only: `scripts/teardown.sh <profile> --dry-run`.
- **Stop** the parts that bill while idle, and keep the data: `scripts/teardown.sh <profile> --stop-only`.
- **Delete** the demo, with its data: `scripts/teardown.sh <profile>`. It asks you to type `DELETE` first.

The [Clean up section of the README](../README.md#clean-up) explains what each one changes, and what it leaves alone.

---

## 6. What this demo is not

- It is not a real telephone company. The customers, bills, router data and manuals are generated by the repository's scripts.
- It is not production software. It shows what the platform can do, and the controls a business would need to add before using it.
- The numbers describe the synthetic data and a small test run. They show how the pieces work together, not what a real operator
  would see.
