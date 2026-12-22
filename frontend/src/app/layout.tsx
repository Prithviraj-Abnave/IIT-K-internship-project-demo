import type { Metadata } from "next";
import React from "react";
import { WorkspaceShell } from "@/components/layout/WorkspaceShell";
import { WorkspaceProvider } from "@/components/workspace/WorkspaceProvider";
import "@/styles/globals.css";

export const metadata: Metadata = {
  title: "Vaidh Legal Workspace",
  description: "Collaborative legal-team workspace prototype for firms, cases, and documents.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <WorkspaceProvider>
          <WorkspaceShell>{children}</WorkspaceShell>
        </WorkspaceProvider>
      </body>
    </html>
  );
}
