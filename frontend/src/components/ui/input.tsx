import type { InputHTMLAttributes } from "react";

import { cn } from "../../lib/utils";

export function Input(props: InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      {...props}
      className={cn(
        "h-10 w-full rounded-2xl border border-slate-200 bg-white px-4 text-sm text-slate-700 outline-none ring-0 transition placeholder:text-slate-400 focus:border-blue-300 focus:shadow-sm",
        props.className,
      )}
    />
  );
}
