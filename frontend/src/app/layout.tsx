import type { Metadata } from "next";
import React from "react";
import { WorkspaceShell } from "@/components/layout/WorkspaceShell";
import { WorkspaceProvider } from "@/components/workspace/WorkspaceProvider";
import "@/styles/globals.css";

export const metadata: Metadata = {
  title: "Vaidh Legal Workspace",
  description: "Collaborative legal-team workspace prototype for firms, cases, and documents.",
};

const THEME_INIT_SCRIPT = `(function(){try{var p=localStorage.getItem('vaidh_theme');var r=p==='dark'||(p==='system'&&window.matchMedia('(prefers-color-scheme: dark)').matches)?'dark':'light';document.documentElement.dataset.theme=r;document.documentElement.style.colorScheme=r;}catch(e){}})();`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body>
        <WorkspaceProvider>
          <WorkspaceShell>{children}</WorkspaceShell>
        </WorkspaceProvider>
      </body>
    </html>
  );
}
