"use client";

import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ArrowRight, Layers3 } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { HStack, VStack } from "@astryxdesign/core/Layout";
import { Heading, Text } from "@astryxdesign/core/Text";
import { api, SESSION_KEY } from "@/lib/api";

export default function Home() {
  const router = useRouter();
  const [hasSession, setHasSession] = useState<boolean | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setHasSession(Boolean(localStorage.getItem(SESSION_KEY)));
  }, []);

  async function start() {
    setError("");
    try {
      const result = await api<{ token: string }>("/api/v1/sessions", null, {});
      localStorage.setItem(SESSION_KEY, result.token);
      router.push("/workspace/");
    } catch (error) {
      setError(
        error instanceof Error
          ? error.message
          : "Could not open the dashboard. Try again.",
      );
    }
  }

  return (
    <main className="relay-landing" aria-labelledby="landing-title">
      <VStack as="section" gap={6} hAlign="start" className="landing-intro">
        <HStack vAlign="center" gap={2} className="landing-brand">
          <Icon icon={Layers3} />
          <Text type="large" weight="bold" color="inherit">
            Relay
          </Text>
        </HStack>
        <VStack gap={6} hAlign="start" className="landing-copy">
          <VStack gap={4}>
            <Heading
              id="landing-title"
              level={1}
              type="display-1"
              weight="semibold"
              textWrap="balance"
            >
              Investigate support tickets
            </Heading>
            <Text
              as="p"
              type="large"
              weight="normal"
              color="secondary"
              textWrap="pretty"
            >
              Create a ticket, review past incidents and cited guidance, and
              record what resolved the issue.
            </Text>
          </VStack>
          <VStack gap={2} hAlign="start">
            {hasSession ? (
              <Button
                as={Link}
                href="/workspace/"
                label="Continue to dashboard"
                size="lg"
                variant="primary"
                endContent={<Icon icon={ArrowRight} size="sm" />}
              />
            ) : (
              <Button
                label="Open ticket dashboard"
                size="lg"
                variant="primary"
                isDisabled={hasSession === null}
                clickAction={start}
                endContent={<Icon icon={ArrowRight} size="sm" />}
              />
            )}
            <Text as="p" color="secondary">
              Demo sessions last 24 hours. Use synthetic or deidentified data.
            </Text>
            {error && (
              <p className="landing-error" role="alert">
                {error}
              </p>
            )}
          </VStack>
        </VStack>
      </VStack>
      <figure className="landing-preview">
        <Image
          src="/relay-procedure.png"
          alt="An example VPN recommendation with three cited steps and instructions for verifying the fix."
          width={747}
          height={493}
          loading="eager"
        />
        <figcaption>
          <Text type="supporting" color="secondary">
            Example recommendation from Relay
          </Text>
        </figcaption>
      </figure>
    </main>
  );
}
