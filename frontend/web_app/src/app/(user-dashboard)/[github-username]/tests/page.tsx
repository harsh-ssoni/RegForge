import { Suspense } from "react";

import { TestGenerationWorkspace } from "@/components/user-dashboard/test-generation/test-generation-workspace";

interface PageProps {
  params: Promise<{ "github-username": string }>;
}

export default async function TestGenerationPage({ params }: PageProps) {
  const { "github-username": username } = await params;
  return (
    <Suspense>
      <TestGenerationWorkspace username={username} />
    </Suspense>
  );
}
