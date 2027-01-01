# CostGate user guide

CostGate tells you what your app will cost per month, and can stop a pull request that makes it too expensive.

It is free. It needs no account, no API key and no access to your cloud. It reads a small file that describes your app and calculates the cost from list prices.

**Pick how you want to use it:**

| I want to... | Go to | Time |
| :--- | :--- | :--- |
| Look around or price something quickly | [Use the website](#use-the-website) | 2 minutes |
| Price my project on my computer | [Use the command line](#use-the-command-line) | 10 minutes |
| Check every pull request automatically | [Add it to GitHub](#add-it-to-github) | 10 minutes |

Also here: [describe your app](#describe-your-app) · [add servers and databases](#add-servers-and-databases) · [read the results](#read-the-results) · [all settings](#all-settings) · [what it can price](#what-it-can-price) · [fix a problem](#fix-a-problem)

## Use the website

Open **https://costgate-eta.vercel.app**. There is nothing to install.

To price your own project:

1. Open [Try it yourself](https://costgate-eta.vercel.app/try/).
2. Paste or drop your `costgate.yaml`, Terraform plan or Docker Compose file. Any one of them is enough. If you have none, load an example and edit it.
3. Fill in anything the page asks for, such as requests per day.
4. Copy the `costgate.yaml` it writes for you. You can use that file in the next two sections.

Your files stay in your browser. They are not uploaded.

The other pages use sample projects, so you can try things safely:

| Page | Use it to |
| :--- | :--- |
| [Simulator](https://costgate-eta.vercel.app/simulator/) | Change traffic, tokens or the model and watch the cost move |
| [Runaway agent](https://costgate-eta.vercel.app/agents/) | See what an AI agent stuck in a loop costs, and what a limit saves |
| [Cost per user](https://costgate-eta.vercel.app/users/) | Check if your price covers your costs |
| [Ways to save](https://costgate-eta.vercel.app/savings/) | Compare savings and copy the lines to change |
| [Policy](https://costgate-eta.vercel.app/policy/) | See which changes a limit would stop |
| [Price book](https://costgate-eta.vercel.app/prices/) | Look up the prices CostGate uses |

## Use the command line

You need [Python 3.12 or newer](https://www.python.org/downloads/) and [Git](https://git-scm.com/downloads).

**1. Install it** in your project folder.

Windows (PowerShell):

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install git+https://github.com/Suhhas003/costgate
.venv\Scripts\Activate.ps1
```

Mac or Linux:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install git+https://github.com/Suhhas003/costgate
source .venv/bin/activate
```

If your project uses Git, add `.venv/` to your `.gitignore`.

**2. Create the settings file.**

```bash
costgate init
```

This writes `costgate.yaml` with example numbers. Change them to match your app. [Describe your app](#describe-your-app) explains each one.

**3. See the cost.**

```bash
costgate scan
```

**4. Compare two versions.** Keep a copy of the old file in another folder, then:

```bash
costgate diff old-folder new-folder
```

If the new version is over your limit, CostGate shows the lines to change:

```text
$203.77 -> $239.20 a month, +$35.44 (+17.4%)
  chat_answer                                              +$35.44
Gate failed, $4.87 over the limit

To fix it ($191.36 a month, passes):
# costgate.yaml, chat_answer
- response_cache_hit_ratio: 0.25
+ response_cache_hit_ratio: 0.4
```

**Useful options**

| Command | What it does |
| :--- | :--- |
| `costgate scan path/to/folder` | Prices a project in another folder |
| `costgate scan --json` | Prints JSON for your own scripts |
| `costgate diff old new --markdown` | Prints the pull request comment |

**Exit codes:** `0` is fine, `1` means over the limit, `2` means something is wrong with the input.

## Describe your app

CostGate cannot see inside your code. `costgate.yaml` tells it how your app uses AI models and servers.

```yaml
version: 1
project: my-app
region: us-east-1

policy:
  threshold_pct: 15
  min_delta_usd: 5
  mode: fail

traffic:
  requests_per_day: 10000

llm_endpoints:
  - name: chat_answer
    provider: openai
    model: gpt-6-luna
    avg_input_tokens: 1200
    avg_output_tokens: 400
    response_cache_hit_ratio: 0.2
```

Add one entry under `llm_endpoints` for each place your app calls a model.

**Where to find your numbers**

| Setting | Where to look |
| :--- | :--- |
| `requests_per_day` | Your analytics or server logs. For a new app, make a guess and try a few values |
| `avg_input_tokens`, `avg_output_tokens` | The `usage` part of the model's API responses, averaged over some real calls. Count all input tokens, including cached ones |
| `calls_per_request` | How many times one user request calls the model. Agents often call it many times |
| `response_cache_hit_ratio` | The share of requests you answer from your own saved answers, without calling the model. `0.2` means 20%. Use `0` if you don't do this |
| `prompt_cache_read_ratio` | The share of input tokens the provider bills at its cheaper cached price |

Your result is only as good as these numbers. **When you change your app, change this file in the same pull request.** For example, if you make a prompt longer, raise `avg_input_tokens`.

## Add servers and databases

Skip this if you only want to price AI usage.

### Terraform

```bash
terraform plan -out plan.tfplan
terraform show -json plan.tfplan > plan.json
```

In Windows PowerShell, use this for the second line, so the file is saved in a format CostGate can read:

```powershell
terraform show -json plan.tfplan | Out-File -Encoding utf8 plan.json
```

Then point to the file:

```yaml
sources:
  terraform: plan.json
```

> [!WARNING]
> A Terraform plan can contain passwords and other secrets. CostGate reads only the fields it prices, but anyone who can see your repo can open the file. Check it before you commit it, above all in a public repo.

### Docker Compose

A Compose file doesn't say what kind of server each service runs on, so add that:

```yaml
sources:
  compose: docker-compose.yml

compose_mapping:
  worker:
    aws_instance_type: t4g.small
```

`worker` is the service name in your Compose file. CostGate counts one server for each replica.

### Usage that files can't show

Internet traffic and similar costs depend on use. Add what you know:

```yaml
usage:
  internet:
    monthly_data_gb: 80
  aws_nat_gateway.main:
    monthly_data_gb: 120
```

Use the same resource names as your Terraform plan. Anything you leave out is listed under "Assumptions" in the result.

## Add it to GitHub

CostGate comments on each pull request with the cost, and fails the check if it goes over your limit.

**1. Add `costgate.yaml`** to the top folder of your repo. For now, set `mode: warn`:

```yaml
policy:
  threshold_pct: 15
  min_delta_usd: 5
  mode: warn
```

> [!IMPORTANT]
> Start with `warn`. In the pull request that first adds CostGate there is nothing to compare with, so your whole cost counts as an increase. With `mode: fail` it would be blocked.

**2. Create `.github/workflows/costgate.yml`:**

```yaml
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

**3. Merge both files** into your main branch.

**4. Turn on blocking.** Change `mode: warn` to `mode: fail` and merge that too. From then on, a change over the limit gets a red cross.

**5. Make it stop the merge.** A red cross alone doesn't prevent merging. In your repo, open **Settings → Rules → Rulesets**, create a branch ruleset for your main branch, turn on **Require status checks to pass**, and add `gate`.

**Good to know**

- CostGate reads only committed files. If you use Terraform, commit an updated `plan.json` with each infrastructure change.
- A pull request can't loosen its own limit. The policy already on your main branch is the one that counts.
- For several projects in one repo, use a pattern: `config: services/*/costgate.yaml`.
- Pull requests from forks can't receive a comment. Their report is on the check's summary page.
- GitHub Actions is free for public repos. Private repos have a monthly free allowance.

**Action options**

| Option | Default | What it does |
| :--- | :--- | :--- |
| `config` | `costgate.yaml` | Files or patterns to check, separated by spaces |
| `comment` | `true` | Comment on the pull request |
| `gate` | `true` | Fail the check when over the limit |
| `records` | empty | Folder to save JSON results in |

## Read the results

**Three kinds of month.** CostGate prices each of these:

| Month | What happens |
| :--- | :--- |
| Steady | Normal traffic, with 5% extra calls for retries |
| Launch spike | 3 days at 10 times your traffic, then 2.5 times for the rest of the month |
| Retry storm | For 24 hours every call is made 3.5 times and no cache helps |

The pull request check uses the **steady** month. The other two show how bad things could get.

**When a check fails.** An increase must pass **both** limits to fail. With `threshold_pct: 15` and `min_delta_usd: 5`:

| Change | Result | Why |
| :--- | :--- | :--- |
| $10 to $14 | Passes | 40% more, but only $4 |
| $200 to $220 | Passes | $20 more, but only 10% |
| $200 to $240 | Fails | $40 more, and 20% |

**The suggested fix.** These lines only change how your app is described. Make the same change in the app first, or the real bill won't move. If no fix is enough, CostGate says so.

**Notes under the result**

- **Not priced:** CostGate has no price for it, so it is **not** in the total.
- **Assumptions:** something was missing, and this is what CostGate did about it.
- **Warnings:** something needs attention, such as a model that is about to shut down.

Results are estimates from list prices. They leave out taxes, discounts and free credits. They are not a bill.

## All settings

Only `version` and `project` are required. A setting that CostGate doesn't know is an error, so typing mistakes don't go unnoticed.

| Setting | Default | Meaning |
| :--- | :--- | :--- |
| `version` | required | Always `1` |
| `project` | required | Your project's name |
| `region` | `us-east-1` | AWS region: `us-east-1` or `ap-south-1`. A region in the Terraform plan is used instead |
| `policy.threshold_pct` | `15` | Largest increase allowed, in percent |
| `policy.min_delta_usd` | `5` | Increases up to this many dollars always pass |
| `policy.mode` | `fail` | `fail` blocks, `warn` only reports |
| `traffic.requests_per_day` | `0` | Requests your app gets each day |
| `sources.terraform` | none | Terraform plan as JSON, in the same folder or below |
| `sources.compose` | none | Docker Compose file, in the same folder or below |
| `usage.<name>.monthly_data_gb` | none | Data per month, for a NAT gateway or `internet` |
| `usage.<name>.average_lcu` | none | Average capacity units, for a load balancer |
| `compose_mapping.<service>.aws_instance_type` | none | Server type for a Compose service |
| `compose_mapping.<service>.count` | replicas | Number of servers, if different from the Compose file |
| `scaling.<name>.min`, `.max` | none | Fewest and most servers when traffic changes |
| `apply_free_tier` | `false` | Take off AWS's 100 free GB of internet traffic |

**For each entry in `llm_endpoints`**

| Setting | Default | Meaning |
| :--- | :--- | :--- |
| `name` | required | Any name, used once |
| `provider`, `model` | required | See [what it can price](#what-it-can-price) |
| `avg_input_tokens`, `avg_output_tokens` | required | Average tokens for one call |
| `calls_per_request` | `1` | Model calls for one user request |
| `response_cache_hit_ratio` | `0` | Requests answered without the model, from 0 to 1 |
| `prompt_cache_read_ratio` | `0` | Input read from the provider's cache, from 0 to 1 |
| `prompt_cache_write_ratio` | `0` | Input written to the provider's cache, from 0 to 1 |

**To change the three months**

| Setting | Default |
| :--- | :--- |
| `scenarios.steady.retry_multiplier` | `1.05` |
| `scenarios.launch_spike.peak_multiplier` | `10` |
| `scenarios.launch_spike.peak_days` | `3` |
| `scenarios.launch_spike.sustained_multiplier` | `2.5` |
| `scenarios.retry_storm.duration_hours` | `24` |
| `scenarios.retry_storm.retry_multiplier` | `3.5` |

Complete projects to copy from: [AI only](../examples/acme-rag-api/costgate.yaml), [AI and Terraform](../examples/support-agent/costgate.yaml), [AI and Docker Compose](../examples/insight-worker/costgate.yaml).

## What it can price

**AI models**

| `provider` | `model` |
| :--- | :--- |
| `openai` | `gpt-6-luna`, `gpt-6.1-terra`, `gpt-6.2-sol`, `gpt-6.3-astra`, `gpt-4o`, `gpt-4o-mini` |
| `anthropic` | `claude-haiku-5-5`, `claude-sonnet-5-6`, `claude-opus-5-6`, `claude-fable-5-2` |
| `google` | `gemini-3.8-flash`, `gemini-3.5-flash-lite` |

**AWS**, in `us-east-1` and `ap-south-1`

- EC2 servers, as on-demand Linux, and their disks
- EBS volumes, except `io1` and `io2`
- RDS databases: PostgreSQL, MySQL and MariaDB
- NAT gateways
- Application and network load balancers
- Internet traffic

Other AWS services show up as "Not priced". Google Cloud and Azure servers aren't supported.

The [price book](https://costgate-eta.vercel.app/prices/) shows each price and the date it was checked.

## Fix a problem

| Problem | What to do |
| :--- | :--- |
| `costgate` is not recognized, or command not found | Turn on the environment again: `.venv\Scripts\Activate.ps1` on Windows, `source .venv/bin/activate` on Mac or Linux |
| PowerShell says running scripts is disabled | Skip the activate step and use the full path: `.venv\Scripts\costgate scan` |
| `costgate.yaml was not found` | Run the command in the folder that holds the file, or add the path: `costgate scan path/to/folder` |
| `is not a known setting` | Check the spelling and the indentation against [all settings](#all-settings) |
| `is not UTF-8 text` | In PowerShell, save the plan with `Out-File -Encoding utf8`, as shown [above](#terraform) |
| `The Terraform plan is not JSON` | Use the output of `terraform show -json`, not `plan.tfplan` itself |
| `no price for provider/model` | Use a name from [what it can price](#what-it-can-price) |
| The total is $0.00 | Set `requests_per_day`, and look for items under "Not priced" |
| The first pull request fails | Use `mode: warn` until CostGate is on your main branch |
| The check says no config matches | Check that the `config` path is right and the file is committed |
| No comment on the pull request | Check that the workflow has `pull-requests: write`. Pull requests from forks never get one |

Still stuck, or found a wrong price? [Open an issue](https://github.com/Suhhas003/costgate/issues). Leave out secrets and private files.

For the formulas behind the numbers, see [the spec](../costgate_project_spec.md).
