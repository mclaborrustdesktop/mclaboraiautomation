"use client";

import { AppShell, RequireFeature } from "@/components/AppShell";
import { ProjectDetail } from "@/components/records/ProjectDetail";

export default function ProjectDetailPage() {
  return (
    <AppShell>
      <RequireFeature feature="projects.view">
        <ProjectDetail />
      </RequireFeature>
    </AppShell>
  );
}
