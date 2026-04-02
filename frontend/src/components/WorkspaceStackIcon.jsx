import { useId } from "react";

/**
 * Workspace stacks — orange / amber (matches app chrome, distinct from Minion + flower).
 */
export default function WorkspaceStackIcon({ size = 26, className = "" }) {
  const uid = useId().replace(/:/g, "");
  const gid = `ws-stack-grad-${uid}`;

  return (
    <svg
      className={`block shrink-0 ${className}`}
      width={size}
      height={size}
      viewBox="0 0 40 40"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden
    >
      <defs>
        <linearGradient id={gid} x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#FF6B24" />
          <stop offset="55%" stopColor="#ea580c" />
          <stop offset="100%" stopColor="#c2410c" />
        </linearGradient>
      </defs>
      <path
        d="M6 22 L20 14 L34 22 L20 30 Z"
        fill="none"
        stroke="#fdba74"
        strokeWidth="1.3"
        opacity="0.95"
      />
      <path d="M6 18 L20 10 L34 18 L20 26 Z" fill={`url(#${gid})`} opacity="0.98" />
      <path
        d="M6 14 L20 6 L34 14 L20 22 Z"
        fill="#fed7aa"
        stroke="#ea580c"
        strokeWidth="1.3"
        opacity="0.98"
      />
      <ellipse cx="20" cy="6" rx="2.4" ry="1.2" fill="#fff7ed" opacity="0.95" />
    </svg>
  );
}
