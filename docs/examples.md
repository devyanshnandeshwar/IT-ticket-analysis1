# Worked examples — synthetic v2

These records describe an earlier offline v2 run. Follow the [demo walkthrough](demo-walkthrough.md) for the current workspace and intake flow.

Actual outputs from the local memory-lexical v2 test run; no live model or operational remediation. Earlier PostgreSQL v1 examples are archived in [examples-v1.md](examples-v1.md).

## 1. routine — INC0100808

**Input:** Work portal never appears over remote access. Please take a look when you can. My connection is showing as up, but I cannot get beyond the loading screen for the internal portal. Observed during the check: the profile still lists the previous gateway. The displayed code is VPN-201. This affects Corporate Workspace in Prod. Several teams are affected. The task is time-critical now.

**Context:** Corporate Workspace, component version 5.1, Prod; intake 2026-06-16 16:28 UTC.

**Result:** Network / VPN, P1; disposition `review`; classification review required: True.

**Historical candidates:** INC0100401, INC0100105, INC0100296, INC0100481, INC0101191.

**Path:** Import the approved gateway profile

- Confirm that the profile still lists the previous gateway. — `KB0001-W1`, version `2025-12-18`; cited excerpt exactly matches this step.
- Import the approved gateway profile. — `KB0001-W1`, version `2025-12-18`; cited excerpt exactly matches this step.
- Repeat the original action and confirm the symptom has cleared. — `KB0001-W1`, version `2025-12-18`; cited excerpt exactly matches this step.

**Questions:**

- Can you confirm whether the portal names a previous phone?
- Confirm application version. KB0022-W1 supports only 5.2, 5.3.

This output does not establish a successful fix. Analyst feedback and verified completion remain separate events.

## 2. clarification needed — INC0100845

**Input:** Unable to start work after remote sign-in. Please take a look when you can. Remote access says I am connected, but the internal pages for my morning tasks do not come up. I have not checked the relevant configuration yet; please ask for the needed details. This affects Finance Workspace in Prod. One team is affected. The task is time-critical now.

**Context:** Finance Workspace, component version 5.2, Prod; intake 2026-06-15 15:10 UTC.

**Result:** Network / VPN, P2; disposition `clarify`; classification review required: True.

**Historical candidates:** INC0100000, INC0100829, INC0100083, INC0100851, INC0100064.

No resolution path was emitted.

**Questions:**

- Can you confirm whether the trigger shows paused after maintenance?
- Can you confirm whether only one recurring series is affected?
- Can you confirm whether the schedule displays a different time zone?
- Can you confirm whether device time differs from the portal clock?
- Provide the exact symptom, error code, and steps already attempted; route to the support owner if unresolved.

This output does not establish a successful fix. Analyst feedback and verified completion remain separate events.

## 3. unseen cause — INC0101067

**Input:** Connected status without usable internal access. Here is what I can reproduce on my side: The remote session reports success, although internal resources remain inaccessible from this device. The reporter has been unable to open the internal start page during this morning's remote session. This affects Finance Workspace in Prod. Only a few users are affected. The task can wait for the next scheduled support window.

**Context:** Finance Workspace, component version 5.2, Prod; intake 2026-06-18 18:01 UTC.

**Result:** Network / VPN, P4; disposition `clarify`; classification review required: True.

**Historical candidates:** INC0100370, INC0100662, INC0100531, INC0101068, INC0100298.

No resolution path was emitted.

**Questions:**

- Can you confirm whether the schedule displays a different time zone?
- Can you confirm whether device time differs from the portal clock?
- Can you confirm whether a private browser window works?
- Can you confirm whether approvals appear only when the app is open?
- Provide the exact symptom, error code, and steps already attempted; route to the support owner if unresolved.

This output does not establish a successful fix. Analyst feedback and verified completion remain separate events.
