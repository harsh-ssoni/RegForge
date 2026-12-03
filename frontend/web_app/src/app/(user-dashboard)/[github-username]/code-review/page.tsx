import { Suspense } from "react";

import { CodeReviewWorkspace } from "@/components/user-dashboard/code-review/code-review-workspace";

interface PageProps {
  params: Promise<{ "github-username": string }>;
}

export default async function CodeReviewPage({ params }: PageProps) {
  const { "github-username": username } = await params;
  return (
    <Suspense>
      <CodeReviewWorkspace username={username} />
    </Suspense>
  );
}
