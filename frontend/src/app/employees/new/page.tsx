"use client";

import { AppShell, RequireFeature } from "@/components/AppShell";
import { NewEmployeeForm } from "@/components/records/NewEmployeeForm";

export default function NewEmployeePage() {
  return (
    <AppShell>
      <RequireFeature feature="employees.edit">
        <NewEmployeeForm />
      </RequireFeature>
    </AppShell>
  );
}
