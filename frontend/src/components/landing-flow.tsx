"use client";

import { useRef, useState } from "react";
import {
  CircleCheck,
  ClipboardList,
  ScanLine,
  Search,
  ShieldCheck,
} from "lucide-react";
import { Heading, Text } from "@astryxdesign/core/Text";
import { VStack } from "@astryxdesign/core/Layout";
import { BoardButton } from "@/components/boardui/button";
import { BoardDivider } from "@/components/boardui/divider";

const steps = {
  intake: {
    label: "Log a ticket",
    icon: ClipboardList,
    title: "VPN connects, but private sites won’t load",
    description:
      "The analyst starts with a title and description. They can add who is affected, the VPN client version, and any workaround already tried.",
  },
  triage: {
    label: "Triage",
    icon: ScanLine,
    title: "Suggest a category and priority",
    description:
      "Relay suggests Network → VPN. It can ask for missing impact or urgency before suggesting a priority.",
  },
  evidence: {
    label: "Find evidence",
    icon: Search,
    title: "Find past incidents and approved guidance",
    description:
      "Relay brings up related tickets and a knowledge article about VPN profiles that still point to a previous gateway.",
  },
  review: {
    label: "Analyst review",
    icon: ShieldCheck,
    title: "Check the evidence before acting",
    description:
      "The analyst checks the cited steps against the affected client version. If the evidence is insufficient, Relay asks for clarification or suggests escalation.",
  },
  outcome: {
    label: "Record outcome",
    icon: CircleCheck,
    title: "Verify the fix and record it",
    description:
      "The analyst tests whether a private site loads, records what happened, and can reopen the ticket if the problem returns.",
  },
};
type Step = keyof typeof steps;

export function LandingFlow() {
  const [selected, setSelected] = useState<Step>("intake");
  const step = steps[selected];
  const detail = useRef<HTMLElement>(null);

  function node(id: Step) {
    return (
      <BoardButton
        className="flow-node"
        variant={selected === id ? "primary" : "secondary"}
        leadingIcon={steps[id].icon}
        aria-pressed={selected === id}
        aria-controls="flow-detail"
        onClick={(event) => {
          setSelected(id);
          if (event.detail && matchMedia("(max-width: 49.99rem)").matches) {
            requestAnimationFrame(() =>
              detail.current?.scrollIntoView({ block: "nearest" }),
            );
          }
        }}
      >
        {steps[id].label}
      </BoardButton>
    );
  }

  return (
    <section className="landing-flow" aria-labelledby="flow-title">
      <header>
        <Heading id="flow-title" level={2} weight="semibold">
          How Relay works
        </Heading>
        <Text as="p" color="secondary">
          Select a step to follow an example VPN ticket.
        </Text>
      </header>
      <section
        className="flow-graph"
        aria-label="Ticket workflow"
        data-step={selected}
      >
        {node("intake")}
        <i className="flow-branch" aria-hidden="true" />
        <section className="flow-actions" aria-label="Triage and evidence">
          {node("triage")}
          {node("evidence")}
        </section>
        <i className="flow-branch flow-merge" aria-hidden="true" />
        {node("review")}
        <i className="flow-stem" aria-hidden="true" />
        {node("outcome")}
      </section>
      <section
        ref={detail}
        id="flow-detail"
        aria-live="polite"
        aria-atomic="true"
        className="flow-detail"
      >
        <BoardDivider className="flow-divider" />
        <VStack className="flow-copy" gap={1}>
          <Heading level={3} weight="semibold">
            {step.title}
          </Heading>
          <Text as="p" color="secondary">
            {step.description}
          </Text>
        </VStack>
      </section>
    </section>
  );
}
