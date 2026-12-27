# Walk through a VPN incident

Use [the demo](https://relay.devyansh.tech/) and choose **Open ticket dashboard**. The same steps work locally with a configured provider. To try the no-key setup, start with the manual route below.

## Create an assisted ticket

1. Choose **New ticket**. Enter `VPN private sites unreachable` as the title and `The VPN connects, but private sites are unreachable. VPN-201. The cause is not confirmed.` as the symptoms.
2. Open **Additional details (optional)**. Set the application to `Corporate Workspace`, the version to `5.2`, and the environment to **Production**. Use the assisted handling cohort.
3. Choose **Create ticket**, then **Analyze ticket**. Review the suggested classification, priority, and evidence. Provider output can vary. If Relay requests more detail, fill in the facts you can verify and repeat the analysis.
4. In the synthetic scenario, the VPN profile still lists the previous gateway. If Relay asks about that clue, confirm it as part of the demo and run **Analyze with answers**. Inspect the approved procedure, its source version, and the citation attached to each step.

The local browser test uses a deterministic provider, so it consistently reaches the approved gateway procedure with those answers. The live provider may request clarification or withhold a procedure.

## Search manually

Open **Knowledge search** and search for `private sites previous gateway`. Read the article's version and any warnings on similar tickets. If you want to log the work without assisted analysis, create a ticket in the manual cohort under **Additional details (optional)**.

## Record and review the outcome

1. For an assisted analysis, confirm or correct the classification and record feedback about the evidence. Export the audit if you need the original prediction, evidence, and review history.
2. To record a synthetic resolution, enter a verification note such as `Confirmed that the test VPN can reach the private service.` Keep the outcome marked as simulated and select **Mark verified resolution**.
3. Open **Resolution metrics** to review the simulated cohort. Reopening a ticket removes it from the resolved count until it has another verified outcome.

See [offline worked examples](examples.md) for recorded benchmark results. Those examples use the offline evaluation path.
