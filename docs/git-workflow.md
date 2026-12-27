# Git workflow

Use [the Relay fork](https://github.com/devyanshnandeshwar/IT-ticket-analysis1) for development. Its `main` branch is the deployment source for Cloudflare Pages and Render. [Hosting configuration](RELAY_HOSTING.md)

## Start a change

```bash
git clone https://github.com/devyanshnandeshwar/IT-ticket-analysis1.git
cd IT-ticket-analysis1
git switch -c codex/<feature>
```

Run the relevant [verification commands](DEPLOYMENT.md#verification-commands), push the feature branch, and open a pull request into the fork’s `main`.

## Bring in an upstream feature

Fetch [Akhil’s repository](https://github.com/akhilt2/IT-Ticket-Analysis) and inspect commits from the fork’s current `main`.

```bash
git fetch origin main
git fetch https://github.com/akhilt2/IT-Ticket-Analysis.git main
git log --left-right --oneline origin/main...FETCH_HEAD
```

Review each feature against the fork’s current behavior. Cherry-pick a self-contained change when it fits. Adapt the behavior and its tests when the two implementations have diverged. Include the upstream commit references in the pull request so reviewers can see what was carried over.
