# CostGate: Cloud & LLM API Cost Pre-Flight Simulator

**Version:** 3 (corrected, zero-cost design). External prices and limits checked 2027-01-01 unless marked otherwise.
**Suite:** CostGate + CanarySpec (pre-deploy CI/CD guardrail suite)
**Category:** Cloud FinOps, DevOps, infrastructure simulation, CI/CD automation, front-end
**Outputs:** CLI tool, GitHub Action PR bot, static Next.js dashboard on GitHub Pages and Vercel

**Cost rule:** every phase costs $0, using only services that cannot bill this project (section 11).

Section 13 lists what changed and why.

---

## 1. What CostGate Is

CostGate is a pre-deployment cost simulator and CI/CD guardrail for cloud infrastructure and LLM API usage: a dry run for spend. Before a change reaches production, CostGate parses the project's config files, simulates traffic patterns and failure modes, and shows the projected monthly cost change inside the pull request.

Traditional FinOps dashboards report waste after it has been billed. CostGate moves that visibility into local development and code review.

Its output is an **estimate based on declared assumptions**, not a bill prediction. Every report shows the assumptions used and lists anything it could not price.

## 2. The Problem

- **Surprise cloud bills:** an oversized RDS instance, a missing cache layer, NAT egress or an aggressive polling job can quietly multiply monthly spend.
- **Runaway LLM spend:** a retry loop, a bloated system prompt or an uncached RAG query can burn through budget overnight.
- **Late feedback:** billing dashboards react to spend that has already happened.
- **Split tooling:** infrastructure cost tools such as Infracost already comment on Terraform pull requests. CostGate's focus is different: cloud and token-based LLM costs in one report, plus spike and retry-storm simulation.

## 3. Core Features

| Feature | What it does | Phase |
| :--- | :--- | :--- |
| **Config parser** | Reads `costgate.yaml`, Terraform JSON (`terraform show -json`) and `docker-compose.yml` | 1 |
| **Cost engine** | Prices resources and LLM endpoints from versioned price files | 1 |
| **Traffic and failure simulator** | Models steady, launch-spike and retry-storm scenarios | 2 |
| **GitHub Action PR gate** | Posts a cost-delta comment and optionally fails the check above a threshold | 2 |
| **Bottleneck highlighter** | Names the largest cost item and the largest contributor to the change | 2 |
| **What-if sliders** | Adjust caching, instance size or model and see the savings | 3 |

## 4. Architecture

The engine is a pure Python library: config and prices in, report out. It needs no network, database or cloud account. The CLI, GitHub Action and dashboard all run this same engine.

```mermaid
flowchart LR
    A["Configs: costgate.yaml, Terraform JSON, Compose"] --> B["Python engine (parse, price, simulate)"]
    P["Versioned price files in the repo"] --> B
    B --> C["CLI"]
    B --> D["GitHub Action PR comment"]
    B --> W["Same engine in the browser (Pyodide)"]
    D --> H["Scan history: JSON on the costgate-data branch"]
    H --> I["Static Next.js dashboard on GitHub Pages"]
    W --> I
    S["Scheduled GitHub Action (monthly)"] --> G["AWS public price files"]
    S --> R["Pull request updating prices/"]
    R --> P
```

There is no server to run, secure or pay for. A dashboard outage can never block a merge.

### Execution flow

1. **Trigger:** a developer runs `costgate scan`, or opens a pull request.
2. **Parse and normalize:** extract resources and LLM endpoints into one internal schema.
3. **Apply usage assumptions:** fill in what the files cannot say (section 5).
4. **Price:** match each item to a price row. Items with no match go in an **unpriced** list and are never counted as $0 silently.
5. **Simulate:** compute steady, launch-spike and retry-storm costs.
6. **Diff:** in CI, scan the base commit and the PR commit **with the same price files**, so a price update never appears as a code change.
7. **Report:** post or update one PR comment, then pass or fail according to policy.

## 5. Inputs and Their Limits

| Source | What it gives | What it lacks | How CostGate fills the gap |
| :--- | :--- | :--- | :--- |
| Terraform plan JSON | Resource types, sizes, counts, often region | Egress, request volume, values unknown until apply | `usage` in `costgate.yaml`; otherwise listed as an assumption |
| `docker-compose.yml` | Services, replicas, sometimes CPU and memory limits | Any cloud instance type or price | `compose_mapping` in `costgate.yaml`; unmapped services are unpriced |
| `costgate.yaml` | Traffic, LLM endpoints, usage, mappings, policy | Nothing is inferred from application code | Values are declared by the developer |

**Terraform resources in the first release:** `aws_instance`, `aws_db_instance`, `aws_ebs_volume`, `aws_nat_gateway`, `aws_lb`. Others are reported as unsupported.

**Security:** Terraform plan JSON can contain secrets. CostGate reads an allowlist of fields, never logs the raw plan and never uploads it. Only the computed breakdown leaves CI.

### Example `costgate.yaml`

```yaml
version: 1
project: acme-rag-api
region: ap-south-1

policy:
  threshold_pct: 15        # fail if the steady monthly cost rises by more than this
  min_delta_usd: 5         # ignore percentage jumps smaller than this amount
  mode: fail               # fail | warn

traffic:
  requests_per_day: 25000

llm_endpoints:
  - name: chat_answer
    provider: openai
    model: gpt-6-luna
    avg_input_tokens: 1800
    avg_output_tokens: 450
    calls_per_request: 1
    response_cache_hit_ratio: 0.25   # call avoided entirely
    prompt_cache_read_ratio: 0       # share of input tokens billed at the cached rate
    prompt_cache_write_ratio: 0      # share of input tokens billed at the cache-write rate

scenarios:
  retry_storm:
    duration_hours: 24
    retry_multiplier: 3.5

# Optional, for infrastructure:
# usage:
#   aws_nat_gateway.main: { monthly_data_gb: 200 }
# compose_mapping:
#   api: { aws_instance_type: t4g.small, count: 1 }
```

## 6. Cost and Simulation Formulas

### Conventions

- A month is **30 days** for request-based costs and **730 hours** for always-on resources, following common AWS practice. The mismatch is about 1.4% and is accepted.
- Prices are list prices in USD, excluding tax. Free-tier allowances are **not** deducted by default, because accounts differ. `apply_free_tier: true` turns them on.
- Calculations use decimal arithmetic and round only for display.

### Infrastructure

- **Always-on:** `hourly_price * 730 * instance_count`
- **Storage:** `allocated_gb * gb_month_price`
- **Data transfer:** `max(0, monthly_gb - free_gb) * price_per_gb`, where `free_gb` is 0 unless `apply_free_tier` is on
- **NAT gateway:** always-on cost plus `processed_gb * processing_price_per_gb`

### LLM calls

For one endpoint over a segment of `days`:

```text
calls = requests_per_day * traffic_multiplier * days
        * calls_per_request
        * (1 - response_cache_hit_ratio)
        * retry_multiplier

uncached_ratio = 1 - prompt_cache_read_ratio - prompt_cache_write_ratio

input_cost  = calls * avg_input_tokens / 1_000_000
              * (uncached_ratio             * input_price
                 + prompt_cache_read_ratio  * cached_input_price
                 + prompt_cache_write_ratio * cache_write_price)

output_cost = calls * avg_output_tokens / 1_000_000 * output_price
```

All ratios are between 0 and 1, and the two prompt-cache ratios together cannot exceed 1. `retry_multiplier` is average attempts per call, so it is at least 1. This assumes each retry is billed in full, which is deliberately pessimistic.

**The two kinds of caching are separate:**

- **Response cache** (including semantic caching): the provider is not called, so the whole call is free.
- **Prompt cache:** the call still happens. Only matching input tokens are discounted, and output is full price.

### Scenarios

Each scenario is a list of segments whose costs are added up to a 30-day month.

| Scenario | Segments (defaults, all configurable) |
| :--- | :--- |
| **Steady** | 30 days at 1x traffic, 1.05x retries |
| **Launch spike** | 3 days at 10x, then 27 days at 2.5x, 1.05x retries |
| **Retry storm** | `duration_hours` at 1x traffic, 3.5x retries and both caches bypassed; steady for the rest of the month |

- The storm's 3.5x **replaces** the steady 1.05x; they are not multiplied together.
- The retry-storm report always shows **extra cost per incident** and **cost per hour**, since the monthly total hides how severe an incident is.
- A launch spike can cost more per month than a short retry storm. Neither is labelled "worst case".
- Infrastructure stays at its declared count unless the resource has a `scaling` block. If it does: `instances = clamp(ceil(base_count * traffic_multiplier), min, max)`, weighted by segment length.

### Delta and gate

- `delta_usd = pr_steady - base_steady`
- `delta_pct = delta_usd / base_steady * 100`. If the base is $0, show "new cost" and gate on `min_delta_usd` alone.
- The check fails only if **both** `threshold_pct` and `min_delta_usd` are exceeded and `mode` is `fail`.

## 7. Worked Example

This is the reference test case for the engine. It uses the config in section 5. The PR expands the system prompt, raising `avg_input_tokens` from 1,200 to 1,800.

**Prices used:** OpenAI `gpt-6-luna`, Standard tier, short context, per 1M tokens: $0.10 input, $0.01 cached input, $0.50 output.

- Calls per month: `25,000 * 30 * 1 * 0.75 * 1.05 = 590,625`
- Base cost per call: `1,200 * $0.10/1M + 450 * $0.50/1M = $0.000345`
- PR cost per call: `1,800 * $0.10/1M + 450 * $0.50/1M = $0.000405`

| Scenario | Base | PR |
| :--- | ---: | ---: |
| Steady | $203.77 | $239.20 |
| Launch spike | $662.24 | $777.41 |
| Retry storm, 24 h | $227.16 | $266.67 |

### Example PR comment

```markdown
### CostGate Pre-Flight Report: FAILED
- **Steady monthly cost:** $203.77 → **$239.20** (+$35.44, +17.4%; limit is 15%)
- **Launch spike month:** $777.41
- **Retry storm:** +$27.46 per 24 h incident ($1.48/hour, against $0.33/hour normally)
- **Largest contributor:** `chat_answer` (+$35.44/mo; input tokens 1,200 → 1,800)
- **Options:**
  - Raise `response_cache_hit_ratio` from 0.25 to 0.55: saves $95.68/mo (40%)
  - Serve half of input tokens from the prompt cache: saves up to $47.84/mo (20%), before cache-write charges
- **Unpriced items:** none
- **Prices as of:** 2027-01-01
```

Displayed figures are rounded separately, so they may differ by a cent when subtracted.

## 8. Pricing Data

- **Source of truth for the CLI and CI:** versioned JSON files in `costgate/prices/`, with source links and the date they were checked. Scans are reproducible and work offline.
- **AWS prices:** taken from AWS's public bulk price files at `pricing.us-east-1.amazonaws.com`, which download over HTTPS **without an AWS account or key**. Only supported resources and selected regions are kept. The raw EC2 file for one region is over 300 MB, so it is filtered during the job and never committed.
- **Monthly refresh:** a scheduled GitHub Action downloads the files and opens a pull request with any price changes. GitHub disables scheduled workflows in public repos after 60 days without activity; the job can also be started by hand.
- **LLM prices:** the AWS price files do not cover prices charged directly by OpenAI, Anthropic or Google. These rows are maintained by hand from official pricing pages and reviewed by pull request.
- **Staleness:** warn when a price row is more than 45 days old.
- **Model retirement:** rows can carry a `shutdown_date`, and CostGate warns when a config uses a model that is retired or close to it.
- **Price tiers:** some models charge more above a context size; `gpt-6-luna` does above 272,000 input tokens. The first release supports standard short-context prices and marks larger requests as unpriced.

## 9. Tech Stack

| Layer | Choice | Why |
| :--- | :--- | :--- |
| Engine and CLI | Python 3.12+, Typer, Pydantic, PyYAML | Strict validation and easily tested maths |
| PR gate | GitHub Actions, standard runners, public repo | Free, and already where code review happens |
| Price refresh | Scheduled GitHub Action | Replaces a cloud scheduler and function |
| Scan history | JSON files on a `costgate-data` branch | Replaces a hosted database |
| What-if sliders | The Python engine running in the browser through Pyodide | Replaces a hosted API, with no second copy of the maths |
| Dashboard | Next.js App Router (static export), TypeScript, Tailwind CSS, Recharts | Builds to plain files |
| Dashboard hosting | GitHub Pages, with a copy on Vercel Hobby | Both serve the same static files |

Pyodide includes Pydantic and PyYAML. The engine must keep to dependencies Pyodide supports, and its tests must also pass on Pyodide's Python version. Typer belongs to the CLI only. Pyodide is a large download, so load it only when the sliders are opened.

### Scan record

Each scan of `main`, and of pull requests from the same repository, is saved as `scans/<project>/<timestamp>-<sha>.json`:

- **Identity:** `schema_version`, `project`, `git_sha`, `base_sha`, `branch`, `pr_number`, `created_at`, `price_version`
- **Result:** `steady_usd`, `spike_usd`, `storm_usd`, `delta_usd`, `delta_pct`, `gate_result`, `top_bottleneck`
- **Detail:** `breakdown`, `scenarios`, `suggestions`, `unpriced`, `assumptions`

Money is stored as decimal strings, not floating-point numbers. A generated `index.json` lists scans for the dashboard. Policy lives only in `costgate.yaml`, so changes to it are reviewed in Git.

## 10. Security

- **No secrets:** the project uses no cloud credentials or API keys. Workflows use only the short-lived `GITHUB_TOKEN`.
- **Everything is public:** the repo, scan history and dashboard can be read by anyone. Use sample projects, never confidential configs or cost data.
- **Forked pull requests:** run on `pull_request`, not `pull_request_target`. Forks get a read-only token, so write the report to the job summary instead of a comment, and do not save history.
- **Workflow permissions:** default to `contents: read`. The comment job adds `pull-requests: write`. Only the history, publishing and price-refresh jobs get `contents: write`, and they never run pull request code.
- **Terraform plans:** never commit, log or publish raw plan JSON (section 5).
- **Report content:** treat names from config files as untrusted text and escape them in comments and the dashboard.
- **Third-party actions:** pin to full commit SHAs.

## 11. Zero-Cost Design

**Rule:** a service is allowed only if it is free for this use **and** cannot charge when a limit is reached.

| Need | Service | What happens at the limit |
| :--- | :--- | :--- |
| PR gate, tests, price refresh | GitHub Actions standard runners, public repo | No minute limit to pay for; standard runners are free in public repos |
| Dashboard | GitHub Pages | Soft limit of 100 GB/month; GitHub may stop serving the site or send an email |
| Dashboard copy | Vercel Hobby | 100 GB/month of transfer; a feature that goes over its limit pauses, with no bill |
| Scan history | Files in the Git repo | Repo size guidance only; old scans can be pruned |
| AWS prices | Public AWS price files | No account exists, so nothing can be billed |
| What-if calculations | The visitor's own browser | Nothing is hosted |

### Conditions that keep it at $0

1. **Keep the repo public.** Private repos have limited free minutes.
2. **Do not add a payment method to the GitHub account.** Without one, GitHub blocks usage past the free allowance instead of charging. If one is already on file, set a $0 budget for Actions that stops usage at the limit.
3. **Use standard runners only.** Larger runners are billed even for public repos.
4. **Avoid Actions artifacts and caches** beyond what Pages itself needs, and keep retention at 1 day.
5. **Do not create an AWS or Neon account for this project.** Keep the Vercel account on the Hobby plan, with no card, no Pro trial and no paid add-ons.
6. **Use the default `github.io` address.** A custom domain costs money.
7. **Never call an LLM API.** CostGate only calculates prices; it needs no API key.

GitHub Pages is not meant for running a business or a commercial SaaS product. A portfolio project and demo are fine.

Free terms can change. If one of these services ever stops being free, the result is a stopped demo, not a bill, as long as condition 2 holds.

### Deployment steps

1. Create a public GitHub repo and confirm condition 2.
2. Add the PR gate workflow.
3. Create the `costgate-data` branch and the job that saves scan history to it.
4. Add the monthly price refresh workflow.
5. In Phase 3, build the dashboard as a static export and publish it with GitHub Pages.

## 12. Repository, Roadmap and Portfolio

```text
costgate/
├── costgate/     # Python package: engine, parsers, CLI, CI runner
│   └── prices/   # Versioned AWS and LLM price files
├── action.yml    # Reusable GitHub Action
├── jobs/         # Price refresh and site data scripts
├── web/          # Next.js static site, runs the engine through Pyodide
├── examples/     # Sample projects
├── .github/      # Workflows: tests, PR gate, price refresh, Pages
└── tests/
```

### Phase 1: Engine and CLI

**Cost: $0.** Runs on your own computer.

- `costgate.yaml` schema, Terraform and Compose parsers, price files
- Steady-state costs, `costgate init`, `scan` and `diff`, with table and JSON output

**Done when:** the steady figures in section 7 are reproduced exactly by an automated test; unknown resources appear as unpriced; invalid config gives a clear error.

### Phase 2: Simulation and PR gate

**Cost: $0.** Uses GitHub Actions on a public repo.

1. Spike and storm scenarios, bottleneck and suggestions
2. GitHub Action with a single updating comment and the gate
3. Scan history saved to the `costgate-data` branch
4. Monthly price refresh that opens a pull request

**Done when:** all section 7 figures pass as tests; a real PR is blocked by the gate; a merge to `main` adds a scan record; the refresh job opens a correct price PR.

### Phase 3: Dashboard and polish

**Cost: $0.** Uses GitHub Pages, Vercel Hobby and the visitor's browser.

Each menu item is its own page, sharing one dark violet-and-cyan design:

| Page | What it does |
| :--- | :--- |
| **Dashboard** | 3D gate, project summaries and latest scans |
| **Simulator** | What-if controls, the three scenarios and the cost breakdown |
| **Runaway agent** | Cost of an AI agent stuck in a loop, with and without a step or spending limit |
| **Cost per user** | Profit, lowest safe price, break-even users and the heaviest use that still pays |
| **Ways to save** | Suggested fix, then suggestions with monthly savings, each one can be tried |
| **Scan history** | Every scan, with a separate report page for each |
| **Policy** | Test limits against past scans; the real policy is still changed in `costgate.yaml` |
| **Price book** | Prices in use, when they were checked, and model shutdown warnings |
| **Try it yourself** | Paste or drop in `costgate.yaml`, Terraform plan JSON or `docker-compose.yml` for an instant report |

**Try it yourself** runs the engine in the visitor's browser. Files are never uploaded or stored. It asks for usage the files lack, such as requests per day, lists unpriced items and includes a "Load an example" button.

- Two or three sample projects with results in the README

**Runaway agent.** Step `i` sends `min(context cap, start + (i - 1) x (tool result + output))` input tokens, because an agent repeats its conversation each time. A stuck run lasts `minutes x steps per minute`. A spending limit is checked after each step, so the step that reaches it is the last one. Retries and failed calls are not included.

**Cost per user.** `cost = servers + other costs + LLM cost per user x users`. Servers keep their current size. `income per user = price x share who pay x (1 - payment fees)`. Break-even users = `(servers + other costs) / (income per user - LLM cost per user)`, rounded up.

**Suggested fix.** When the gate does not pass, CostGate applies the biggest saving, prices the project again and repeats, up to four times. Each setting moves once. It never suggests turning off multi-AZ, and it says so when the result is still over the limit.

**Done when:** slider and **Try it yourself** results match the CLI for the same inputs, no network request contains a visitor's file, and the demo is live on GitHub Pages.

### Stretch goals

- **Drift tracking:** compare estimates with real spend and report MAPE. Use CSV billing exports only, processed locally; the Cost Explorer API costs $0.01 per request.
- **Policy rules:** for example, "fail if an RDS instance does not use gp3" or "warn if a prompt exceeds 3,000 tokens without caching".
- **Price history:** notify users when a cheaper model becomes available.
- **Local API:** FastAPI and Postgres in Docker Compose, run only on your own computer, to show back-end skills without hosting costs.

### Portfolio case studies

- **GenAI:** an uncached RAG pipeline against one with prompt trimming and caching, across all three scenarios.
- **Infrastructure:** a real PR that upgrades a database instance and is blocked by CostGate.
- **Zero-cost architecture:** how CostGate replaces a server, database and scheduler with Git, GitHub Actions and the browser.
- **With CanarySpec:** CostGate asks "Can we afford this deploy?" and CanarySpec asks "Will something silently break it?"

## 13. Changes From Version 1

| Area | Version 1 | Now |
| :--- | :--- | :--- |
| Sample figures | Did not match the formulas | Recalculated, and used as the engine's reference test |
| Sample model | `gpt-4o-mini`, which shuts down on 14 January 2027 | `gpt-6-luna`, OpenAI's recommended replacement |
| LLM formula | Ignored `calls_per_request` | Included |
| Caching | One `cache_hit_ratio` | Response cache and prompt cache are separate |
| Retry storm | Fixed at 24 h, called "worst case" | Configurable, with per-incident and hourly cost |
| Gate | Percentage only | Percentage plus a minimum dollar change |
| Missing data | Not addressed | Usage assumptions, Compose mapping and an unpriced list |
| LLM prices | No source given | Maintained price files |
| CI baseline | Latest scan compared with the `main` baseline | Both commits scanned with the same prices; no database needed |
| Security | Not covered | Section 10 |
| Hosting | AWS Lambda, EventBridge, SSM, CloudWatch and Amplify | GitHub Actions, GitHub Pages and Vercel Hobby; no AWS account |
| API | FastAPI on a public Function URL | None; the engine runs in the browser |
| Database | DynamoDB or Neon/Supabase | JSON files in Git |
| AWS prices | Price List API called from Lambda | Public bulk price files, no account |
| Cost | $0 only within AWS free-tier limits | $0 by design, using services that stop rather than bill |

Version 2 kept AWS and Neon with corrected free-tier limits. Version 3 removed them because staying within a limit is not a guarantee.

## 14. Sources

- [OpenAI pricing](https://developers.openai.com/api/docs/pricing) and [deprecations](https://developers.openai.com/api/docs/deprecations)
- [GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions)
- [Vercel Hobby plan](https://vercel.com/docs/plans/hobby)
- [GitHub Pages limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits)
- [Scheduled workflow rules](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)
- [AWS public price file index](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/index.json), downloaded successfully without credentials
- [Pyodide packages](https://pyodide.org/en/stable/usage/packages-in-pyodide.html)
- [Next.js static export](https://nextjs.org/docs/app/guides/static-exports)
- [Cost Explorer pricing](https://aws.amazon.com/aws-cost-management/aws-cost-explorer/pricing/)
- [Infracost usage files](https://infracost.io/usage-file)
