# Worked examples

These are actual outputs from the PostgreSQL lexical test run, using supplied intake fields and no live model. Source versions and snippets below come from stored run outputs. All tickets and outcomes are synthetic.

## 1. Routine — INC0100808

**Input:** VPN Client — tunnel connects but payroll times out. Could someone investigate? tunnel connects but payroll times out while preparing the daily handoff. The profile still lists the previous gateway.

**Context:** VPN Client 5.1, Prod; intake 2026-06-16 16:28 UTC.

**Actual result:** Network / VPN, P1; disposition `review`. Classification confidence: 0.9830508474576272 (validation-bin estimate (synthetic)); review required: False.

**Retrieved historical IDs:** INC0100000, INC0100962, INC0100555, INC0100105, INC0100185. These are candidates, not confirmed duplicates.

**Path:** Import the approved gateway profile

1. Confirm that the profile still lists the previous gateway. — `KB0001` version `2025-12-18`; the stored excerpt is exactly this step text.
2. Import the approved gateway profile. — `KB0001` version `2025-12-18`; the stored excerpt is exactly this step text.
3. Repeat the original action and confirm the symptom has cleared. — `KB0001` version `2025-12-18`; the stored excerpt is exactly this step text.

**Verification required:** Repeat the original action and confirm the symptom has cleared.

**Warnings returned:**

- INC0100000 records temporary relief, not a durable resolution.
- INC0100962 records temporary relief, not a durable resolution.

The run does not resolve the ticket. Feedback and a verified outcome are separate API events.

## 2. Clarification needed — INC0100648

**Input:** Campus Wi-Fi — office wireless disconnects. Following up from the desk: office wireless disconnects while preparing the daily handoff. I have no further diagnostic detail yet.

**Context:** Campus Wi-Fi 5.1, UAT; intake 2026-06-27 16:19 UTC.

**Actual result:** Network / Wireless, P3; disposition `clarify`. Classification confidence: 0.9830508474576272 (validation-bin estimate (synthetic)); review required: False.

**Retrieved historical IDs:** INC0100580, INC0101141, INC0100136, INC0100210, INC0100506. These are candidates, not confirmed duplicates.

**No resolution path was emitted.**

**Questions returned:**

- Can you confirm whether the issue follows one desk between meetings?
- Confirm application version. KB0004 supports only 5.2, 5.3.
- Provide the exact symptom, error code, and steps already attempted; route to the support owner if unresolved.

The run does not resolve the ticket. Feedback and a verified outcome are separate API events.

## 3. Unseen cause — INC0101067

**Input:** Tunnel connects but payroll times out. Following up from the desk: tunnel connects but payroll times out during a scheduled check. Only the dual-stack office segment is affected. The displayed code is VPN-201.

**Context:** VPN Client 5.2, Prod; intake 2026-06-18 18:01 UTC.

**Actual result:** Network / VPN, P4; disposition `escalate`. Classification confidence: 0.9830508474576272 (validation-bin estimate (synthetic)); review required: False.

**Retrieved historical IDs:** INC0100000, INC0100555, INC0100068, INC0100296, INC0100851. These are candidates, not confirmed duplicates.

**No resolution path was emitted.**

**Questions returned:**

- Provide the exact symptom, error code, and steps already attempted; route to the support owner if unresolved.

**Warnings returned:**

- INC0100000 records temporary relief, not a durable resolution.

The run does not resolve the ticket. Feedback and a verified outcome are separate API events.
