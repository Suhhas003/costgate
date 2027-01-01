<p align="center"><img src="assets/logo.png" alt="CostGate" width="420"></p>

<p align="center">
  <b>See what a change will cost before you merge it.</b><br>
  CostGate prices your cloud infrastructure and LLM usage, simulates bad days,<br>and blocks pull requests that go over your limit.
</p>

<p align="center">
  <a href="https://github.com/Suhhas003/costgate/actions/workflows/tests.yml"><img src="https://github.com/Suhhas003/costgate/actions/workflows/tests.yml/badge.svg?branch=main" alt="Tests"></a>
  <a href="https://github.com/Suhhas003/costgate/actions/workflows/pages.yml"><img src="https://github.com/Suhhas003/costgate/actions/workflows/pages.yml/badge.svg?branch=main" alt="Website"></a>
</p>

<p align="center">
  <a href="https://suhhas003.github.io/costgate/"><b>Open the live site</b></a> ·
  <a href="https://costgate-eta.vercel.app/"><b>Vercel copy</b></a> ·
  <a href="docs/user-guide.md"><b>User guide</b></a> ·
  <a href="https://github.com/Suhhas003/costgate/pull/1">See a pull request it blocked</a>
</p>

![The CostGate dashboard](assets/dashboard.jpg)

## What it does

- **Prices a change.** Reads `costgate.yaml`, a Terraform plan and a Docker Compose file, then compares the monthly cost before and after.
- **Simulates three months.** A steady month, a launch spike (10x traffic), and a retry storm where every call is repeated and the caches are bypassed.
- **Guards the merge.** Comments on the pull request and fails the check when the increase passes both of your limits.
- **Writes the fix.** The comment includes the exact lines to change to get back under the limit, and says so when no fix is enough.
- **Finds savings.** Each suggestion is re-priced by the engine, so the saving shown is calculated, not guessed.
- **Stops runaway agents.** See what an AI agent stuck in a loop costs before anyone notices, and what a step or spending limit saves.
- **Works out cost per user.** See your profit, your lowest safe price, and how heavily people can use the app before you lose money.

### What a stuck AI agent costs

An agent sends its whole conversation again on every step, so a loop gets expensive fast. In this example one stuck run costs $58.29. Stopped at step 25, it costs $0.68.

[![The runaway agent simulator](assets/runaway-agent.jpg)](https://suhhas003.github.io/costgate/agents/)

### What the pull request comment suggests

```diff
# costgate.yaml, chat_answer
- response_cache_hit_ratio: 0.25
+ response_cache_hit_ratio: 0.4
```

These lines describe your app to CostGate, so make the same change in the app itself first. CostGate never suggests turning off database failover to pass the gate.

## The website

| Page | What it answers |
| :--- | :--- |
| [Dashboard](https://suhhas003.github.io/costgate/) | Is this change safe to merge? |
| [Simulator](https://suhhas003.github.io/costgate/simulator/) | What if traffic, tokens or the model change? |
| [Runaway agent](https://suhhas003.github.io/costgate/agents/) | What does a stuck AI agent cost? |
| [Cost per user](https://suhhas003.github.io/costgate/users/) | Does each user make or lose money? |
| [Ways to save](https://suhhas003.github.io/costgate/savings/) | What should I change first? |
| [Scan history](https://suhhas003.github.io/costgate/scans/) | What did past changes cost? |
| [Policy](https://suhhas003.github.io/costgate/policy/) | Which changes would my limits stop? |
| [Price book](https://suhhas003.github.io/costgate/prices/) | Which prices are used, and from where? |
| [Try it yourself](https://suhhas003.github.io/costgate/try/) | What would my own project cost? |

The sample projects and their usage are made up. The prices are real.

New here? The [user guide](docs/user-guide.md) walks through everything step by step.

## Run it on your machine

Needs Python 3.12 or newer.

```bash
pip install git+https://github.com/Suhhas003/costgate
costgate init              # writes a starter costgate.yaml
costgate scan              # what a month would cost
costgate diff old/ new/    # compare two versions, show a fix, exit with 1 when over the limit
```

`scan` and `diff` also take `--json`.

To price Terraform, export the plan and name it under `sources` in `costgate.yaml`:

```bash
terraform plan -out plan.tfplan
terraform show -json plan.tfplan > plan.json
```

> A plan can contain secrets. CostGate reads only the fields it prices and never prints the rest, but think twice before committing one.

## Add it to your pull requests

```yaml
# .github/workflows/costgate.yml
name: CostGate
on: pull_request
permissions:
  contents: read
  pull-requests: write
jobs:
  gate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0
      - uses: Suhhas003/costgate@main
        with:
          config: costgate.yaml
```

To stop a merge, and not just show a red cross, make the `gate` check required in your branch rules. Pull requests from forks get a read-only token, so their report goes to the job summary.

## Configuration

```yaml
version: 1
project: my-app
region: ap-south-1           # ap-south-1 or us-east-1

policy:
  threshold_pct: 15          # fail above this increase...
  min_delta_usd: 5           # ...but ignore changes up to this amount
  mode: fail                 # or warn

traffic:
  requests_per_day: 25000

llm_endpoints:
  - name: chat_answer
    provider: openai
    model: gpt-6-luna
    avg_input_tokens: 1200
    avg_output_tokens: 450
    response_cache_hit_ratio: 0.25

sources:
  terraform: plan.json
  compose: docker-compose.yml
```

See the [user guide](docs/user-guide.md#all-settings) for every setting, [`examples/`](examples) for complete projects and [the spec](costgate_project_spec.md) for every formula.

## How it works

One Python engine does all the maths. The command line and the GitHub Action run it directly, and the website runs the same code in your browser through Pyodide, so files you paste there are never uploaded.

| Folder | What is in it |
| :--- | :--- |
| `costgate/` | Engine, file parsers, command line, GitHub runner, price files |
| `web/` | Static Next.js site |
| `jobs/` | Price refresh and website data |
| `examples/` | Sample projects |
| `docs/` | User guide |

There is no server or database. Scan history is JSON on the [`costgate-data`](https://github.com/Suhhas003/costgate/tree/costgate-data) branch.

### Safe with untrusted pull requests

The gate runs code from the base branch and reads the pull request's files as plain data. It judges the change by the policy already on the base branch, so a pull request cannot loosen its own limit.

## Prices

Official list prices, kept in [`costgate/prices/`](costgate/prices). A monthly job rebuilds the AWS rates from AWS's public price files and proposes the change for review. LLM rates are updated by hand from each provider's pricing page. Anything without a price is listed as "not priced" and never counted as free.

Results are estimates. They leave out taxes, discounts, and services CostGate does not support yet. Supported today: EC2, EBS, RDS, NAT gateways, load balancers, internet traffic, and text models from OpenAI, Anthropic and Google.

## Work on it

```bash
pip install -e ".[dev]"
pytest
python jobs/build_site_data.py
cd web && npm install && npm run dev    # http://localhost:3000/costgate
```

MIT licensed.
