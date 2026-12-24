"use client";

import { AppShell, RequireFeature } from "@/components/AppShell";
import { CustomerDetail } from "@/components/records/CustomerDetail";

export default function CustomerDetailPage() {
  return (
    <AppShell>
      <RequireFeature feature="customers.view">
        <CustomerDetail />
      </RequireFeature>
    </AppShell>
  );
}
