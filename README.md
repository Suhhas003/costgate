<p align="center"><img src="assets/logo.png" alt="CostGate" width="420"></p>

**See what a change will cost before you merge it.** CostGate prices your cloud infrastructure and LLM usage, simulates bad days, and blocks pull requests that go over your limit.

> Work in progress: the engine and CLI are ready. The pull request gate and website come next.

## Quick start

```bash
pip install git+https://github.com/Suhhas003/costgate
costgate init
costgate scan
```

Compare two versions of a project:

```bash
costgate diff old/ new/
```

The full design is in [the spec](costgate_project_spec.md).
