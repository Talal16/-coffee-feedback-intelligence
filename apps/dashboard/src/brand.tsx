// Rafiq brand marks. Files live in public/brand (copies of docs/brand). Expression follows message type.
export type RafiqExpression = "default" | "thinking" | "happy" | "celebrate" | "alert" | "away" | "tip";

const FILES: Record<RafiqExpression, string> = {
  default: "mark.svg",
  thinking: "state-thinking.svg",
  happy: "state-happy.svg",
  celebrate: "state-celebrate.svg",
  alert: "state-alert.svg",
  away: "state-away.svg",
  tip: "state-tip.svg",
};

// Message type -> expression. Unknown types fall back to the default mark.
export type RafiqMessageType =
  | "analysis_running" | "good_news" | "verified_improvement" | "alert" | "approval_needed"
  | "outside_hours" | "paused" | "tip" | "reminder";

const BY_TYPE: Record<RafiqMessageType, RafiqExpression> = {
  analysis_running: "thinking",
  good_news: "happy",
  verified_improvement: "celebrate",
  alert: "alert",
  approval_needed: "alert",
  outside_hours: "away",
  paused: "away",
  tip: "tip",
  reminder: "tip",
};

export function expressionFor(type?: RafiqMessageType | null): RafiqExpression {
  return type ? BY_TYPE[type] ?? "default" : "default";
}

export function RafiqMark({ size = 32, expression = "default", label }: { size?: number; expression?: RafiqExpression; label?: string }) {
  return (
    <img
      src={`/brand/${FILES[expression]}`}
      width={size}
      height={size}
      alt={label ?? ""}
      aria-hidden={label ? undefined : true}
      className="rafiq-mark"
    />
  );
}
