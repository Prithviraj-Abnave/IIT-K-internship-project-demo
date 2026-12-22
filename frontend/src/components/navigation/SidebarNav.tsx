"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import React from "react";
import { useWorkspace } from "@/components/workspace/WorkspaceProvider";

type NavItem = {
  href: string;
  label: string;
  section: "Workspace" | "Drafting & Review" | "System";
  icon: React.ReactNode;
};

function NavSvg({ children }: { children: React.ReactNode }) {
  return (
    <svg
      className="nav-icon"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.9}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {children}
    </svg>
  );
}

const NAV_ITEMS: NavItem[] = [
  {
    href: "/",
    label: "Workspace Home",
    section: "Workspace",
    icon: (
      <NavSvg>
        <rect x="3" y="3" width="7" height="9" rx="1.5" />
        <rect x="14" y="3" width="7" height="5" rx="1.5" />
        <rect x="14" y="12" width="7" height="9" rx="1.5" />
        <rect x="3" y="16" width="7" height="5" rx="1.5" />
      </NavSvg>
    ),
  },
  {
    href: "/firms",
    label: "Firms & Cases",
    section: "Workspace",
    icon: (
      <NavSvg>
        <path d="M3 21h18" />
        <path d="M5 21V7l8-4v18" />
        <path d="M19 21V11l-6-4" />
        <path d="M9 9h.01" />
        <path d="M9 13h.01" />
        <path d="M9 17h.01" />
      </NavSvg>
    ),
  },
  {
    href: "/documents",
    label: "Case Documents",
    section: "Workspace",
    icon: (
      <NavSvg>
        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
        <polyline points="14 2 14 8 20 8" />
        <line x1="8" y1="13" x2="16" y2="13" />
        <line x1="8" y1="17" x2="13" y2="17" />
      </NavSvg>
    ),
  },
  {
    href: "/editor",
    label: "Evidence Editor",
    section: "Drafting & Review",
    icon: (
      <NavSvg>
        <path d="M12 20h9" />
        <path d="M16.5 3.5a2.121 2.121 0 1 1 3 3L7 19l-4 1 1-4L16.5 3.5z" />
      </NavSvg>
    ),
  },
  {
    href: "/activity",
    label: "Collaboration & Recovery",
    section: "Drafting & Review",
    icon: (
      <NavSvg>
        <polyline points="22 12 18 12 15 21 9 3 6 12 2 12" />
      </NavSvg>
    ),
  },
  {
    href: "/revisions",
    label: "Revisions & Merge",
    section: "Drafting & Review",
    icon: (
      <NavSvg>
        <circle cx="18" cy="18" r="3" />
        <circle cx="6" cy="6" r="3" />
        <path d="M13 6h3a2 2 0 0 1 2 2v7" />
        <line x1="6" y1="9" x2="6" y2="21" />
      </NavSvg>
    ),
  },
  {
    href: "/reviews",
    label: "Review Requests",
    section: "Drafting & Review",
    icon: (
      <NavSvg>
        <path d="M9 11l3 3L22 4" />
        <path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11" />
      </NavSvg>
    ),
  },
  {
    href: "/ai",
    label: "AI Suggestions (Demo)",
    section: "System",
    icon: (
      <NavSvg>
        <path d="M12 3l1.9 4.5L18.5 9l-4.6 1.5L12 15l-1.9-4.5L5.5 9l4.6-1.5L12 3z" />
        <path d="M5 18l.8 1.8L7.6 20l-1.8.8L5 22l-.8-1.2L2.4 20l1.8-.2L5 18z" />
      </NavSvg>
    ),
  },
  {
    href: "/settings",
    label: "Settings & Boundaries",
    section: "System",
    icon: (
      <NavSvg>
        <circle cx="12" cy="12" r="3" />
        <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
      </NavSvg>
    ),
  },
];

const SECTIONS: Array<NavItem["section"]> = ["Workspace", "Drafting & Review", "System"];

function getInitials(name?: string): string {
  if (!name) return "?";
  const parts = name.trim().split(/\s+/);
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

export function SidebarNav({
  collapsed,
  onToggleCollapse,
}: {
  collapsed: boolean;
  onToggleCollapse: () => void;
}) {
  const pathname = usePathname();
  const { identity } = useWorkspace();

  return (
    <aside
      className={`sidebar${collapsed ? " is-collapsed" : ""}`}
      aria-label="Workspace navigation"
    >
      <div className="sidebar-top-row">
        <button
          type="button"
          className="sidebar-hamburger"
          onClick={onToggleCollapse}
          title={collapsed ? "Pin sidebar open" : "Unpin sidebar"}
          aria-label={collapsed ? "Pin sidebar open" : "Unpin sidebar"}
        >
          <span />
          <span />
          <span />
        </button>

        <div className="sidebar-brand-group">
          <div className="sidebar-brand-icon" aria-hidden="true">
            <svg
              width="17"
              height="17"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth={2}
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M12 3v18" />
              <path d="M5 7h14" />
              <path d="M3 14l2-7 2 7a2 2 0 0 1-4 0z" />
              <path d="M17 14l2-7 2 7a2 2 0 0 1-4 0z" />
              <path d="M8 21h8" />
            </svg>
          </div>
          <div>
            <p className="brand-title">Vaidh Legal</p>
            <p className="brand-subtitle">Legal Workspace</p>
          </div>
        </div>
      </div>

      <nav className="nav-list">
        {SECTIONS.map((section) => (
          <React.Fragment key={section}>
            <div className="sidebar-section-label">{section}</div>
            {NAV_ITEMS.filter((item) => item.section === section).map((item) => {
              const isActive =
                item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`nav-link${isActive ? " active" : ""}`}
                  title={item.label}
                >
                  {item.icon}
                  <span className="nav-label">{item.label}</span>
                </Link>
              );
            })}
          </React.Fragment>
        ))}
      </nav>

      <div className="sidebar-user">
        <div className="sidebar-user-avatar" aria-hidden="true">
          {getInitials(identity?.user.full_name)}
        </div>
        <div className="sidebar-user-info">
          <span className="sidebar-user-name">
            {identity?.user.full_name ?? "Loading user..."}
          </span>
          <span className="sidebar-user-domain">
            {identity
              ? `${identity.user.firm_name} · ${identity.user.firm_role}`
              : "Workspace Identity"}
          </span>
        </div>
      </div>
    </aside>
  );
}
