# Deploy the ShopNova demo

Use the existing GitHub repository, a separate Neon database, an Upstash counter and either Groq or Gemini. Render runs FastAPI and Vercel runs Next.js. Your local Docker database, Ollama models and passwords stay separate.

**Use fictional data only.** The selected chat provider receives redacted ticket text, article content and selected order facts. Redaction cannot guarantee anonymity. Google lists free-tier data as eligible for product improvement on its [pricing page](https://ai.google.dev/gemini-api/docs/pricing). Keep billing disabled, choose free plans and check the quotas in each dashboard before deploying. This is a personal demo.

## Use Groq on Render

**Existing service** — Push the Groq commit and wait for CI to pass. In Render, open the backend service's **Environment** page. Keep the existing `DATABASE_URL`, `JWT_SECRET`, `UPSTASH_REDIS_REST_URL` and `UPSTASH_REDIS_REST_TOKEN`. Set the following values using a private key from [Groq Console](https://console.groq.com/keys).

```dotenv
PYTHON_VERSION=3.11.15
LLM_PROVIDER=groq
GROQ_API_KEY=replace-with-your-private-key
GROQ_MODEL=openai/gpt-oss-20b
GROQ_RETRIEVAL=postgres
```

Save and deploy the latest commit. If the build used Python 3.14, clear the build cache and confirm the new log shows Python 3.11.15. If a Blueprint manages the service, update its provider settings in the managing YAML too, so a future sync preserves your selection. Keep keys in Render and use `sync: false` in YAML.

Existing Neon articles are searchable immediately. PostgreSQL ranks matches in the title and body, including articles with existing vectors. No Gemini key, reseeding or Vercel change is required when the API URL stays the same. To switch back, restore the previous provider and its settings. Groq text search leaves existing vectors intact. New text-only articles need embeddings before they can appear in vector search.

**Fresh deployment** — Follow steps 1 and 2 below with Groq Console in place of Google AI Studio. In step 3, use this command after installing the Python dependencies.

```sh
(cd backend && python -m app.seed.cloud --provider groq)
```

Only the Neon URL is requested. This loads the articles for text search and generates the same kind of private cloud credentials. In step 4, choose [render.groq.yaml](render.groq.yaml) as the [Blueprint Path](https://render.com/docs/infrastructure-as-code) and supply `GROQ_API_KEY` in place of `GEMINI_API_KEY`. Use only one Blueprint. Continue with steps 5 and 6.

**Optional vector search** — If Neon already holds Gemini article embeddings, set `GROQ_RETRIEVAL=gemini` and supply `GEMINI_API_KEY` alongside `GROQ_API_KEY`. For a fresh vector database, use the default Gemini seed in step 3. With this setting, Groq handles triage and draft selection while Gemini embeds queries and articles.

The default [Groq model](https://console.groq.com/docs/model/openai/gpt-oss-20b) supports [strict structured outputs](https://console.groq.com/docs/structured-outputs). Choose a model with that capability if overriding it. Check [Groq rate limits](https://console.groq.com/docs/rate-limits) separately from the shared 100-run allowance. A typical run uses two Groq calls.

## 1. Publish the code

From the repository root, push the latest commit if it is still local.

```sh
git status --short --branch
git push origin main
```

Wait for both jobs under [GitHub Actions](https://github.com/Mo-Shakib/SupportPilot/actions/workflows/ci.yml) to pass before deploying. The workflow tests cloud integrations with simulated responses. It needs no cloud secrets.

## 2. Create the three backend resources

| Service | Choose | Save privately |
| --- | --- | --- |
| [Neon](https://console.neon.tech/) | Create a Free Postgres project named `supportpilot`. Select **Connect** and choose the database owner. | Copy the complete direct `postgresql://` connection string, including `sslmode=require` and any other query parameters. Use this same project for seeding and Render. |
| [Google AI Studio](https://aistudio.google.com/apikey) | Create an API key in a free-tier project. Check that `gemini-3.1-flash-lite` and `gemini-embedding-2` are available for your project and region. | Copy the Gemini API key. Never put it in a frontend variable. |
| [Upstash](https://console.upstash.com/) | Create a Free Redis database. Open its REST connection details. | Copy the HTTPS REST URL and the regular read/write token. A read-only token cannot increment the counter. |

Use nearby regions when available. Check [Neon pricing](https://neon.com/pricing), [Gemini rate limits](https://ai.google.dev/gemini-api/docs/rate-limits) and [Upstash quotas](https://upstash.com/pricing/redis) for the current allowances.

## 3. Seed Neon from your computer

Run this once from the repository root using the existing Python 3.11 environment. On a fresh checkout, first run `python3.11 -m venv .venv`.

```sh
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
(cd backend && python -m app.seed.cloud)
```

Paste the **Neon connection string** and **Gemini key** at the two hidden prompts. Paste the raw values without quotes or variable names. The command uses them for this process only. Leave `backend/.env` configured for local development.

The command enables [pgvector](https://neon.com/docs/extensions/pgvector), creates tables, embeds 40 articles in four batches and loads 20 customers, 30 orders, 30 tickets and three users. Wait for **ShopNova ready**. Keep the generated `backend/.demo.cloud.env` file private and back it up securely. It contains separate agent, viewer and admin passwords. Rerunning checks the same passwords, refreshes the demo articles and preserves ticket progress. Reuse the credentials file on subsequent runs.

Gemini retrieval uses 768-dimensional [Gemini embeddings](https://ai.google.dev/gemini-api/docs/embeddings). Local Ollama vectors are excluded from Gemini vector searches. Run the cloud seed against a dedicated database to avoid replacing local articles.

## 4. Deploy FastAPI on Render

1. Open [Render](https://dashboard.render.com/), select **New → Blueprint**, connect GitHub and choose `Mo-Shakib/SupportPilot` on `main`. Use the repository's [render.yaml](render.yaml).
2. Confirm one **Free** web service. Enter the four prompted values below. Review the plan and apply the Blueprint.
3. Wait for **Live**. Copy the actual HTTPS service URL from Render. The service name may have a suffix.

| Render variable | Value |
| --- | --- |
| `DATABASE_URL` | The Neon URL used in step 3 |
| `GEMINI_API_KEY` | The key used in step 3 |
| `UPSTASH_REDIS_REST_URL` | The HTTPS REST URL from Upstash |
| `UPSTASH_REDIS_REST_TOKEN` | The matching write-capable token |

The [Blueprint](https://render.com/docs/blueprint-spec) generates a private `JWT_SECRET`, sets Python 3.11, selects Gemini, and configures automatic deployments after CI passes. It installs `backend/requirements.txt`, starts Uvicorn on Render's assigned port and checks `/health`. Leave demo passwords on your computer.

Replace the example host below with your service URL.

```sh
curl --fail https://YOUR-SERVICE.onrender.com/health
```

Expect `{"status":"ok"}`. Open `https://YOUR-SERVICE.onrender.com/docs` to check the API routes. The health endpoint confirms API liveness. Test inference in step 6.

[Render Free](https://render.com/docs/free) sleeps after 15 minutes of inactivity. Allow about a minute for the first request. Open the health URL before a live demo.

## 5. Deploy Next.js on Vercel

1. Open [Vercel’s project importer](https://vercel.com/new), import the same repository and select the **Next.js** preset.
2. Set [Root Directory](https://vercel.com/docs/monorepos) to `frontend`. Use Node.js 22 and the default install and build commands.
3. Add one server-side environment variable named `API_URL`. Its value is the Render HTTPS origin, for example `https://YOUR-SERVICE.onrender.com`. Omit `/docs` and `/api`.
4. Deploy and open the production URL. If you change `API_URL` later, redeploy the frontend.

The [Vercel Hobby plan](https://vercel.com/docs/plans/hobby) is for personal, non-commercial use. The Next.js route handler proxies browser requests and stores a session token in an HTTP-only cookie. Database credentials, JWT signing keys and provider keys belong exclusively on the backend.

## 6. Verify the deployed workflow

1. Sign in with workspace `shopnova`, email `agent@shopnova.example` and `AGENT_PASSWORD` from `backend/.demo.cloud.env`. The ticket queue should contain the seeded tickets.
2. Search **Knowledge base** for “where is my order”. Confirm you receive the tracking article.
3. Create a ticket for Ayesha with subject “Duplicate charge” and body “I was charged twice for order ORD-1234. Can you check my statement?” Select **Run agent**.
4. Check the category, decision, source citation and draft. A duplicate charge normally needs human review. If the draft is correct, approve it and confirm the ticket is resolved and the audit log records approval.
5. Check that browser network requests use the dashboard's `/api/` routes. No provider keys should appear. Share access privately with a reviewer. Use `viewer@shopnova.example` and `VIEWER_PASSWORD` for read-only access.
6. Save the actual dashboard and API documentation links for your README. Add a demo video link after recording it.

## Optional Langfuse traces

Create a [Langfuse Hobby project](https://langfuse.com/pricing). Add `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and the region-specific `LANGFUSE_BASE_URL` to the Render service environment. Use the base origin only, such as `https://cloud.langfuse.com` for EU or `https://us.cloud.langfuse.com` for US. Save and redeploy.

Run a **new** ticket and look for `supportpilot.run` with six child spans in Langfuse. The [OTLP exporter](https://langfuse.com/integrations/native/opentelemetry) sends node timing, provider, decision and token count. It omits customer text, prompts, order records and drafts. Trace failures leave the saved decision intact.

## Limits and troubleshooting

- **HTTP 429, demo limit reached** means the shared 100-run allowance has been consumed for this UTC day. The [Upstash transaction](https://upstash.com/docs/redis/features/restapi) counts a new run before inference. Failed attempts count too. Reopening or retrying an already completed run reuses its saved result.
- **HTTP 503, demo quota temporarily unavailable** means the counter could not be verified. Check both Upstash REST settings and write permissions. Inference pauses while the counter is unavailable.
- **Model or search unavailable** means you should check the selected provider's model access, API key and remaining quota. Gemini vector search uses one embedding request per search. Seeding, article publishing and direct vector searches also use embeddings outside the agent cap. Provider quotas can run out earlier. The dashboard assumes free-tier cost and does not read billing data.
- **Empty queue or no search results** can indicate that Render points to a different Neon database. Check the project, branch and database name against the connection used for seeding.
- **Login fails** if you use the local demo password in the cloud. Check the cloud credentials file, workspace and Render service status. Sessions expire after 30 minutes.
