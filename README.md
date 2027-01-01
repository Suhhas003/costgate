<p align="center"><img src="assets/logo.png" alt="CostGate" width="420"></p>

<p align="center">
  <b>See what a change will cost before you merge it.</b><br>
  CostGate prices your cloud infrastructure and LLM usage, simulates bad days,<br>and blocks pull requests that go over your limit.
</p>

<p align="center">
  <a href="https://suhhas003.github.io/costgate/"><b>Open the live site</b></a> ·
  <a href="https://github.com/Suhhas003/costgate/pull/1">See a pull request it blocked</a>
</p>

![The CostGate dashboard](assets/dashboard.jpg)

## What it does

- **Prices a change.** Reads `costgate.yaml`, a Terraform plan and a Docker Compose file, then compares the monthly cost before and after.
- **Simulates three months.** A steady month, a launch spike (10x traffic), and a retry storm where every call is repeated and the caches are bypassed.
- **Guards the merge.** Comments on the pull request and fails the check when the increase passes both of your limits.
- **Finds savings.** Each suggestion is re-priced by the engine, so the number shown is the number you get.

## Run it on your machine

Needs Python 3.12 or newer.

```bash
pip install git+https://github.com/Suhhas003/costgate
costgate init              # writes a starter costgate.yaml
costgate scan              # what a month would cost
costgate diff old/ new/    # compare two versions, exits with 1 when over the limit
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

See [`examples/`](examples) for complete projects and [the spec](costgate_project_spec.md) for every formula.

## How it works

One Python engine does all the maths. The command line and the GitHub Action run it directly, and the website runs the same code in your browser through Pyodide, so files you paste there are never uploaded.

| Folder | What is in it |
| :--- | :--- |
| `costgate/` | Engine, file parsers, command line, GitHub runner, price files |
| `web/` | Static Next.js site |
| `jobs/` | Price refresh and website data |
| `examples/` | Sample projects |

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
