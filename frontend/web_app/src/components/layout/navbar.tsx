"use client";

import { Menu, X } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { HeroActions } from "@/components/landing/hero-actions";
import { brand, mainNavigation } from "@/config/navigation";
import { cn } from "@/lib/utils";

function BrandMark({ className }: { className?: string }) {
  // The RegForge logo (public/logo.svg, source: logo-transparent.svg).
  return (
    // White tile keeps the navy logo legible on the dark landing header.
    <span
      aria-hidden="true"
      className={cn(
        "flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-white shadow-sm ring-1 ring-white/40",
        className,
      )}
    >
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src="/logo.svg" alt="" className="h-7 w-7 object-contain" />
    </span>
  );
}

export function Navbar() {
  const [open, setOpen] = useState(false);

  return (
    <header className="relative z-50 mx-auto w-full max-w-5xl px-4 pt-6 sm:px-6 lg:px-8">
      <nav
        aria-label="Primary"
        className={cn(
          "glass-panel relative flex items-center justify-between gap-3 rounded-full px-4 py-2.5 sm:px-6",
          "shadow-[0_10px_35px_rgba(0,0,0,0.4)]",
        )}
      >
        {/* Brand */}
        <Link
          href="/"
          className="flex shrink-0 items-center gap-2.5 rounded-full py-1 pl-1 pr-2 transition-opacity hover:opacity-90"
        >
          <BrandMark />
          <span className="text-[15px] font-medium tracking-wide text-white sm:text-base">
            {brand.name}
          </span>
        </Link>

        {/* Desktop navigation */}
        <ul className="absolute left-1/2 hidden -translate-x-1/2 items-center gap-2 lg:flex">
          {mainNavigation.map((item) => (
            <li key={item.href}>
              <Link
                href={item.href}
                className="rounded-full px-3.5 py-1.5 text-[13px] font-normal tracking-wide text-[#d2c7e0] transition-colors hover:text-white"
              >
                {item.label}
              </Link>
            </li>
          ))}
        </ul>

        {/* Desktop GitHub CTA */}
        <div className="hidden shrink-0 sm:block">
          <HeroActions className="[&>a]:h-9 [&>a]:min-w-0 [&>a]:px-4 [&>a]:text-xs" />
        </div>

        {/* Mobile menu toggle */}
        <button
          type="button"
          aria-label={open ? "Close navigation menu" : "Open navigation menu"}
          aria-expanded={open}
          aria-controls="mobile-nav"
          onClick={() => setOpen(!open)}
          className="flex h-9 w-9 items-center justify-center rounded-full text-white transition-colors hover:bg-white/10 sm:hidden"
        >
          {open ? (
            <X className="h-5 w-5" />
          ) : (
            <Menu className="h-5 w-5" />
          )}
        </button>
      </nav>

      {/* Mobile navigation */}
      {open && (
        <div
          id="mobile-nav"
          className="glass-panel mt-3 overflow-hidden rounded-2xl sm:hidden"
        >
          <ul className="flex flex-col gap-1 p-3">
            {mainNavigation.map((item) => (
              <li key={item.href}>
                <Link
                  href={item.href}
                  className="block rounded-xl px-3 py-2.5 text-sm text-[#c9bdd8] transition hover:bg-white/5 hover:text-white"
                  onClick={() => setOpen(false)}
                >
                  {item.label}
                </Link>
              </li>
            ))}

            {/* Mobile GitHub CTA */}
            <li className="pt-2">
              <HeroActions />
            </li>
          </ul>
        </div>
      )}
    </header>
  );
}
