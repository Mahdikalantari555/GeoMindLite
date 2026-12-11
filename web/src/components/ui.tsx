import clsx from "clsx";
import { twMerge } from "tailwind-merge";
import type { ReactNode } from "react";

export function cx(...classes: unknown[]) {
  return twMerge(clsx(classes));
}

export function Button(props: {
  children: ReactNode;
  onClick?: () => void;
  disabled?: boolean;
  variant?: "primary" | "ghost" | "danger";
  className?: string;
  title?: string;
}) {
  const variant = props.variant ?? "primary";
  return (
    <button
      title={props.title}
      onClick={props.onClick}
      disabled={props.disabled}
      className={cx(
        "rounded-md px-3 py-1.5 text-sm transition-colors disabled:opacity-40",
        variant === "primary" && "bg-emerald-600 hover:bg-emerald-500 text-white",
        variant === "ghost" && "bg-neutral-800 hover:bg-neutral-700 text-neutral-200",
        variant === "danger" && "bg-red-900/60 hover:bg-red-800 text-red-200",
        props.className,
      )}
    >
      {props.children}
    </button>
  );
}

export function Card(props: { children: ReactNode; className?: string }) {
  return (
    <div
      className={cx(
        "rounded-lg border border-neutral-800 bg-neutral-900/60 p-3",
        props.className,
      )}
    >
      {props.children}
    </div>
  );
}

export function Input(props: {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  type?: string;
  className?: string;
}) {
  return (
    <input
      value={props.value}
      type={props.type ?? "text"}
      placeholder={props.placeholder}
      onChange={(e) => props.onChange(e.target.value)}
      className={cx(
        "w-full rounded-md border border-neutral-700 bg-neutral-900 px-2.5 py-1.5 text-sm",
        "placeholder:text-neutral-600 focus:border-emerald-600 focus:outline-none",
        props.className,
      )}
    />
  );
}

export function Badge(props: {
  children: ReactNode;
  tone?: "ok" | "warn" | "bad" | "info";
  className?: string;
}) {
  const tone = props.tone ?? "info";
  return (
    <span
      className={cx(
        "inline-flex items-center rounded-full px-2 py-0.5 text-xs",
        tone === "ok" && "bg-emerald-900/60 text-emerald-300",
        tone === "warn" && "bg-amber-900/60 text-amber-300",
        tone === "bad" && "bg-red-900/60 text-red-300",
        tone === "info" && "bg-neutral-800 text-neutral-300",
        props.className,
      )}
    >
      {props.children}
    </span>
  );
}

export function Spinner(props: { className?: string }) {
  return (
    <span
      className={cx(
        "inline-block h-3.5 w-3.5 animate-spin rounded-full border-2 border-neutral-600 border-t-emerald-400",
        props.className,
      )}
    />
  );
}
