"use client";

import { Check, ChevronDown, Search } from "lucide-react";
import { useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { createPortal } from "react-dom";

import { cn } from "@/lib/utils";

export interface SelectMenuOption<T extends string | number = string> {
  value: T;
  label: string;
  /** Second line under the label, e.g. a repository or commit author. */
  description?: string;
  /** Short text on the right, e.g. a SHA or a count. */
  meta?: string;
  icon?: ReactNode;
  disabled?: boolean;
  /** Shown as a tooltip when the option is disabled. */
  disabledReason?: string;
}

interface SelectMenuProps<T extends string | number> {
  value: T | null;
  options: SelectMenuOption<T>[];
  onChange: (value: T) => void;
  placeholder?: string;
  /** Accessible name when there is no visible label. */
  ariaLabel?: string;
  /** Adds a filter box; defaults to on for more than 8 options. */
  searchable?: boolean;
  searchPlaceholder?: string;
  size?: "sm" | "md";
  align?: "start" | "end";
  disabled?: boolean;
  icon?: ReactNode;
  className?: string;
  /** Extra classes for the floating panel, e.g. a min width. */
  panelClassName?: string;
}

/**
 * RegForge's dropdown: a button that opens a floating list. Matches the
 * header search field (rounded-xl, #EAE8F0 border, purple focus ring).
 * Keyboard: arrows/Home/End move, Enter selects, Escape closes, typing filters.
 */
export function SelectMenu<T extends string | number>({
  value,
  options,
  onChange,
  placeholder = "Select…",
  ariaLabel,
  searchable,
  searchPlaceholder = "Filter…",
  size = "md",
  align = "start",
  disabled = false,
  icon,
  className,
  panelClassName,
}: SelectMenuProps<T>) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const rootRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const searchRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLUListElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const [panelStyle, setPanelStyle] = useState<CSSProperties | null>(null);
  const listId = useId();

  const withSearch = searchable ?? options.length > 8;
  const selected = options.find((option) => option.value === value) ?? null;

  const visible = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return options;
    return options.filter((option) =>
      [option.label, option.description, option.meta].some((text) => text?.toLowerCase().includes(needle)),
    );
  }, [options, query]);

  // Close on outside click.
  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: PointerEvent) => {
      const target = event.target as Node;
      if (!rootRef.current?.contains(target) && !panelRef.current?.contains(target)) setOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [open]);

  // On open: start at the selected option and focus the filter or the list.
  useEffect(() => {
    if (!open) return;
    setQuery("");
    const index = options.findIndex((option) => option.value === value);
    setActive(index >= 0 ? index : firstEnabled(options));
    // preventScroll: focusing must not scroll the page or any container.
    requestAnimationFrame(() => (withSearch ? searchRef.current : listRef.current)?.focus({ preventScroll: true }));
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps

  // Keep the active option in view by scrolling the list only (scrollIntoView
  // would also scroll every scrollable ancestor, shifting the page layout).
  useEffect(() => {
    const list = listRef.current;
    const item = list?.querySelector<HTMLElement>(`[data-index="${active}"]`);
    if (!list || !item) return;
    if (item.offsetTop < list.scrollTop) list.scrollTop = item.offsetTop - 6;
    else if (item.offsetTop + item.offsetHeight > list.scrollTop + list.clientHeight)
      list.scrollTop = item.offsetTop + item.offsetHeight - list.clientHeight + 6;
  }, [active, open, panelStyle]);

  // The panel is portalled to <body> with fixed positioning, so no parent
  // overflow can clip it. It follows the trigger and opens upwards when
  // there is not enough room below.
  useLayoutEffect(() => {
    if (!open) {
      setPanelStyle(null);
      return;
    }
    const place = () => {
      const rect = triggerRef.current?.getBoundingClientRect();
      if (!rect) return;
      const gap = 8;
      const below = window.innerHeight - rect.bottom - gap;
      const above = rect.top - gap;
      const openUp = below < 260 && above > below;
      const style: CSSProperties = {
        position: "fixed",
        minWidth: rect.width,
        maxHeight: Math.max(160, Math.min(380, (openUp ? above : below) - 12)),
      };
      if (openUp) style.bottom = window.innerHeight - rect.top + gap;
      else style.top = rect.bottom + gap;
      if (align === "end") style.right = window.innerWidth - rect.right;
      else style.left = rect.left;
      setPanelStyle(style);
    };
    place();
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, true);
    return () => {
      window.removeEventListener("resize", place);
      window.removeEventListener("scroll", place, true);
    };
  }, [open, align]);

  function close(refocus = true) {
    setOpen(false);
    if (refocus) triggerRef.current?.focus();
  }

  function choose(option: SelectMenuOption<T> | undefined) {
    if (!option || option.disabled) return;
    onChange(option.value);
    close();
  }

  function move(step: 1 | -1) {
    if (!visible.length) return;
    let next = active;
    for (let i = 0; i < visible.length; i += 1) {
      next = (next + step + visible.length) % visible.length;
      if (!visible[next].disabled) break;
    }
    setActive(next);
  }

  function onListKeyDown(event: React.KeyboardEvent) {
    switch (event.key) {
      case "ArrowDown":
        event.preventDefault();
        move(1);
        break;
      case "ArrowUp":
        event.preventDefault();
        move(-1);
        break;
      case "Home":
        event.preventDefault();
        setActive(firstEnabled(visible));
        break;
      case "End":
        event.preventDefault();
        setActive(lastEnabled(visible));
        break;
      case "Enter":
        event.preventDefault();
        choose(visible[active]);
        break;
      case "Escape":
        event.preventDefault();
        close();
        break;
      case "Tab":
        close(false);
        break;
    }
  }

  const height = size === "sm" ? "h-8 text-xs" : "h-10 text-sm";

  return (
    <div ref={rootRef} className={cn("relative", className)}>
      <button
        ref={triggerRef}
        type="button"
        disabled={disabled}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={open ? listId : undefined}
        aria-label={ariaLabel}
        onClick={() => setOpen((value) => !value)}
        onKeyDown={(event) => {
          if (["ArrowDown", "ArrowUp", "Enter", " "].includes(event.key) && !open) {
            event.preventDefault();
            setOpen(true);
          }
        }}
        className={cn(
          "group flex w-full items-center gap-2 rounded-xl border px-3 text-left transition-all duration-200 outline-none",
          height,
          open
            ? "border-[#7547E8] bg-white shadow-[0_0_0_3px_rgba(117,71,232,0.08)]"
            : "border-[#EAE8F0] bg-[#FAF9FC] hover:border-[#D5C8F5] focus-visible:border-[#7547E8] focus-visible:shadow-[0_0_0_3px_rgba(117,71,232,0.08)]",
          disabled && "cursor-not-allowed opacity-60",
        )}
      >
        {(selected?.icon ?? icon) && <span className="shrink-0 text-[#7547E8]">{selected?.icon ?? icon}</span>}
        <span className="min-w-0 flex-1 truncate">
          {selected ? (
            <>
              <span className="font-medium text-[#191725]">{selected.label}</span>
              {selected.description && size === "md" && (
                <span className="ml-1.5 text-[#9A96A6]">{selected.description}</span>
              )}
            </>
          ) : (
            <span className="text-[#A5A1AE]">{placeholder}</span>
          )}
        </span>
        <ChevronDown
          className={cn(
            "h-4 w-4 shrink-0 text-[#9691A2] transition-transform duration-200",
            open && "rotate-180 text-[#7547E8]",
          )}
        />
      </button>

      {open && panelStyle && createPortal(
        <div
          ref={panelRef}
          style={panelStyle}
          className={cn(
            "z-[100] flex max-w-[min(480px,calc(100vw-24px))] flex-col overflow-hidden rounded-xl border border-[#EAE8F0] bg-white shadow-[0_18px_45px_rgba(35,25,65,0.14)]",
            "animate-[select-menu-in_140ms_ease-out]",
            panelClassName,
          )}
        >
          {withSearch && (
            <div className="shrink-0 border-b border-[#F1EFF8] p-2">
              <div className="flex h-8 items-center gap-2 rounded-lg bg-[#FAF9FC] px-2.5 ring-1 ring-[#EAE8F0] focus-within:ring-[#CDBDFF]">
                <Search className="h-3.5 w-3.5 shrink-0 text-[#9691A2]" />
                <input
                  ref={searchRef}
                  value={query}
                  onChange={(event) => {
                    setQuery(event.target.value);
                    setActive(0);
                  }}
                  onKeyDown={onListKeyDown}
                  placeholder={searchPlaceholder}
                  aria-label={searchPlaceholder}
                  aria-controls={listId}
                  className="h-full min-w-0 flex-1 bg-transparent text-xs text-[#29213F] outline-none placeholder:text-[#A5A1AE]"
                />
              </div>
            </div>
          )}
          <ul
            ref={listRef}
            id={listId}
            role="listbox"
            tabIndex={-1}
            aria-activedescendant={visible[active] ? `${listId}-${active}` : undefined}
            onKeyDown={onListKeyDown}
            className="min-h-0 flex-1 overflow-y-auto p-1.5 outline-none"
          >
            {visible.length === 0 && <li className="px-3 py-6 text-center text-xs text-[#9A96A6]">No matches</li>}
            {visible.map((option, index) => {
              const isSelected = option.value === value;
              const isActive = index === active;
              return (
                <li
                  key={String(option.value)}
                  id={`${listId}-${index}`}
                  data-index={index}
                  role="option"
                  aria-selected={isSelected}
                  aria-disabled={option.disabled || undefined}
                  title={option.disabled ? option.disabledReason : undefined}
                  onPointerMove={() => !option.disabled && setActive(index)}
                  onClick={() => choose(option)}
                  className={cn(
                    "flex cursor-pointer select-none items-center gap-2.5 rounded-lg px-2.5 py-2 transition-colors",
                    isActive && !option.disabled && "bg-[#F6F3FF]",
                    isSelected && "bg-[#F0EAFF]",
                    option.disabled && "cursor-not-allowed opacity-40",
                  )}
                >
                  {option.icon && <span className="shrink-0 text-[#7547E8]">{option.icon}</span>}
                  <span className="min-w-0 flex-1">
                    <span
                      className={cn(
                        "block truncate text-[13px] leading-5",
                        isSelected ? "font-semibold text-[#6335D1]" : "font-medium text-[#191725]",
                      )}
                    >
                      {option.label}
                    </span>
                    {option.description && (
                      <span className="block truncate text-[11px] leading-4 text-[#9A96A6]">{option.description}</span>
                    )}
                  </span>
                  {option.meta && <span className="shrink-0 font-mono text-[10px] text-[#9A96A6]">{option.meta}</span>}
                  <Check className={cn("h-3.5 w-3.5 shrink-0 text-[#7547E8]", isSelected ? "opacity-100" : "opacity-0")} />
                </li>
              );
            })}
          </ul>
        </div>,
        document.body,
      )}
    </div>
  );
}

function firstEnabled<T extends string | number>(options: SelectMenuOption<T>[]): number {
  const index = options.findIndex((option) => !option.disabled);
  return index < 0 ? 0 : index;
}

function lastEnabled<T extends string | number>(options: SelectMenuOption<T>[]): number {
  for (let i = options.length - 1; i >= 0; i -= 1) if (!options[i].disabled) return i;
  return 0;
}
